#!/usr/bin/env python3
"""Prepare one authorized archive batch offline in a workspace outside Git."""

import argparse
import hashlib
import json
import re
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
from uuid import UUID
from zipfile import ZipFile

from PIL import Image, ImageOps

from app.upload_staging import BATCH_LIMIT, FILE_LIMIT, IMAGE_FORMATS, ITEM_LIMIT, validate_upload
from core.ingest_inbox import extract_faces, process_directory
from core.photo_registry import PhotoRegistry


def prepare_batch(batch_dir: Path, destination: Path, *, detector=None) -> dict:
    """Verify originals, run local ingest, and create a portable review bundle."""
    metadata = json.loads((batch_dir / "_metadata.json").read_text(encoding="utf-8"))
    job_id = metadata["job_id"]
    if not re.fullmatch(r"[0-9a-f]{8}|[0-9a-f]{32}", job_id) or batch_dir.name != job_id:
        raise ValueError("Batch ID and folder do not match.")
    if destination.exists():
        raise FileExistsError(f"Choose a new destination: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix=".prepare-", dir=destination.parent) as temp:
        workspace = Path(temp)
        inputs = workspace / "inputs"
        inputs.mkdir()
        provenance = {}
        input_digests = {}
        total_images = expanded_bytes = 0
        for item in metadata["manifest"]:
            name = item["filename"]
            if Path(name).name != name or not name.startswith(f"{job_id}-"):
                raise ValueError("Invalid path in staged manifest.")
            if not 0 < item["bytes"] <= FILE_LIMIT or (batch_dir / name).stat().st_size != item["bytes"]:
                raise ValueError("Staged file size does not match the manifest.")
            content = (batch_dir / name).read_bytes()
            if len(content) != item["bytes"] or hashlib.sha256(content).hexdigest() != item["sha256"]:
                raise ValueError(f"Original does not match manifest: {name}")
            suffix = Path(name).suffix.lower()
            count, expanded_size = validate_upload(content, suffix)
            total_images += count
            expanded_bytes += expanded_size
            if total_images > ITEM_LIMIT or expanded_bytes > BATCH_LIMIT:
                raise ValueError("Staged batch exceeds the expanded image count or size limit.")
            if suffix == ".zip":
                with ZipFile(batch_dir / name) as archive:
                    members = [
                        member for member in archive.infolist()
                        if not member.is_dir()
                        and not any(part.startswith((".", "__MACOSX")) for part in Path(member.filename).parts)
                        and Path(member.filename).suffix.lower() in IMAGE_FORMATS
                    ]
                    for index, member in enumerate(members):
                        member_name = f"{Path(name).stem}-member-{index + 1}{Path(member.filename).suffix.lower()}"
                        member_bytes = archive.read(member)
                        (inputs / member_name).write_bytes(member_bytes)
                        input_digests[member_name] = hashlib.sha256(member_bytes).hexdigest()
                        provenance[member_name] = item["original_filename"] + ":" + member.filename
            else:
                (inputs / name).write_bytes(content)
                input_digests[name] = item["sha256"]
                provenance[name] = item["original_filename"]

        data_dir = workspace / "data"
        data_dir.mkdir()
        result = process_directory(
            inputs,
            job_id,
            data_dir=data_dir,
            crops_dir=workspace / "crops",
            source=metadata["source"],
            collection=metadata["collection"],
            uploaded_by=metadata["uploader_email"],
            upload_date=metadata["uploaded_at"],
            detector=detector if detector is not None else extract_faces,
            sync_identity_history=False,
        )
        if result["status"] != "success" or not result["photo_ids"]:
            raise ValueError("Ingest did not produce a complete batch. Originals remain staged.")

        registry_path = data_dir / "photo_index.json"
        registry = PhotoRegistry.load(registry_path)
        previews = {}
        prepared = {}
        for photo_id in result["photo_ids"]:
            path = registry.get_photo_path(photo_id)
            name = Path(path).name
            prepared[input_digests[name]] = (photo_id, name)
            prepared_original = workspace / path
            with prepared_original.open("rb") as original_file:
                if hashlib.file_digest(original_file, "sha256").hexdigest() != input_digests[name]:
                    raise ValueError("Prepared original failed its checksum.")
            with Image.open(prepared_original) as image:
                image.load()
                if image.format == "TIFF":
                    preview = Path("previews") / f"{Path(path).stem}.jpg"
                    (workspace / preview).parent.mkdir(exist_ok=True)
                    ImageOps.exif_transpose(image).convert("RGB").save(workspace / preview, quality=95)
                    previews[photo_id] = preview.as_posix()
            registry.set_source_url(photo_id, metadata["source_url"])
        registry.save(registry_path)

        figures = []
        for photo_id in result["photo_ids"]:
            path = registry.get_photo_path(photo_id)
            original = provenance[Path(path).name]
            crop_items = []
            for face_id in registry.get_faces_in_photo(photo_id):
                crop_path = workspace / "crops" / f"{face_id}.jpg"
                with Image.open(crop_path) as crop:
                    crop.load()
                crop_items.append(
                    f'<li><img width="96" src="crops/{quote(crop_path.name)}" alt="Region crop"> '
                    f'<code>{escape(face_id)}</code></li>'
                )
            figures.append(
                f'<figure><img src="{quote(previews.get(photo_id, path))}" alt="Archive photograph">'
                f'<figcaption>{escape(original)} <code>{escape(photo_id)}</code></figcaption>'
                f'<ul>{"".join(crop_items)}</ul></figure>'
            )
        (workspace / "review.html").write_text(
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Staged archive review</title><style>body{font:1rem system-ui;margin:2rem}img{max-width:100%;max-height:36rem}</style>'
            f'<h1>{escape(metadata["collection"] or "Staged archive review")}</h1>'
            f'<p>{escape(metadata["source"])}</p>' + "".join(figures) + "</html>",
            encoding="utf-8",
        )
        if set(input_digests.values()) != prepared.keys():
            raise ValueError("Ingest did not account for each distinct original.")
        input_outcomes = []
        for name, digest in input_digests.items():
            photo_id, canonical_name = prepared[digest]
            input_outcomes.append({
                "filename": name, "sha256": digest, "photo_id": photo_id,
                "outcome": "prepared" if name == canonical_name else "exact_duplicate",
            })
        receipt = {
            **result,
            "job_id": job_id,
            "community_id": metadata["community_id"],
            "batch_manifest": metadata["manifest"],
            "original_names": provenance,
            "input_outcomes": input_outcomes,
        }
        if "legacy_intake" in metadata:
            receipt["legacy_intake"] = metadata["legacy_intake"]
        (workspace / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        workspace.rename(destination)
    return result


def prepare_private_manifest(manifest_path: Path, destination: Path, *, detector=None, temp_parent=None) -> dict:
    """Prepare explicitly approved originals without submitting them to the shared site."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "private-photo-intake/1" or not manifest.get("review_approved_by"):
        raise ValueError("A versioned, reviewer-approved intake manifest is required.")
    items = manifest["assets"]
    asset_refs = {item["asset_ref"] for item in items}
    if not 1 <= len(items) <= ITEM_LIMIT or len(items) != len(asset_refs) or "" in asset_refs:
        raise ValueError("Supply a unique, nonempty reference for each approved photo.")
    collection_ref = manifest["collection_ref"]
    batch_ref = manifest["batch_ref"]
    if not collection_ref or not batch_ref:
        raise ValueError("Collection and batch references are required.")
    job_id = hashlib.sha256(f"{collection_ref}\0{batch_ref}".encode()).hexdigest()[:32]
    metadata = {
        "job_id": job_id,
        "source": manifest["source"],
        "collection": manifest["collection"],
        "source_url": manifest.get("source_url", ""),
        "community_id": collection_ref,
        "uploader_email": manifest["review_approved_by"],
        "uploaded_at": manifest["approved_at"],
        "manifest": [],
    }
    with TemporaryDirectory(prefix="rhodesli-intake-", dir=temp_parent) as temp:
        batch = Path(temp) / job_id
        batch.mkdir(mode=0o700)
        for index, item in enumerate(sorted(items, key=lambda row: row["asset_ref"])):
            original = manifest_path.parent / item["path"]
            suffix = original.suffix.lower()
            if suffix not in IMAGE_FORMATS or original.stat().st_size > FILE_LIMIT:
                raise ValueError("Each private asset must be one supported image within the size limit.")
            with original.open("rb") as file:
                content = file.read(FILE_LIMIT + 1)
            digest = hashlib.sha256(content).hexdigest()
            if len(content) > FILE_LIMIT or digest != item["sha256"]:
                raise ValueError("An approved original failed the manifest checksum.")
            name = f"{job_id}-{index + 1}{suffix}"
            (batch / name).write_bytes(content)
            metadata["manifest"].append({
                "filename": name,
                "original_filename": original.name,
                "asset_ref": item["asset_ref"],
                "bytes": len(content),
                "sha256": digest,
            })
        (batch / "_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        return prepare_batch(batch, destination, detector=detector)


def prepare_legacy_manifest(approval_path: Path, destination: Path) -> dict:
    """Recover one approved pre-manifest batch without modifying its staged files."""
    approval = json.loads(approval_path.read_text(encoding="utf-8"))
    if (
        approval.get("schema") != "rhodesli-legacy-intake/1"
        or approval.get("scope") != "public-archive-review"
        or not approval.get("reviewed_by", "").strip()
        or not approval.get("authority_ref", "").strip()
    ):
        raise ValueError("A public archive custody review is required for a legacy batch.")
    source = (approval_path.parent / approval["batch_dir"]).resolve(strict=True)
    job_id = approval["job_id"]
    if source.name != job_id or not re.fullmatch(r"[0-9a-f]{8}|[0-9a-f]{32}", job_id):
        raise ValueError("Legacy staging folder and approved job ID must match.")
    sidecar_path = source / "_metadata.json"
    if sidecar_path.is_symlink() or not sidecar_path.is_file():
        raise ValueError("Legacy metadata must be a regular file in the selected batch.")
    sidecar = sidecar_path.read_bytes()
    sidecar_hash = hashlib.sha256(sidecar).hexdigest()
    if sidecar_hash != approval["sidecar_sha256"]:
        raise ValueError("Legacy metadata differs from the approved sidecar.")
    legacy = json.loads(sidecar)
    files = approval["files"]
    approved_names = {item["filename"] for item in files}
    if (
        legacy.get("job_id") != job_id or "manifest" in legacy
        or not 1 <= len(files) <= ITEM_LIMIT or len(approved_names) != len(files)
        or set(legacy["files"]) != approved_names
        or {entry.name for entry in source.iterdir()} != approved_names | {"_metadata.json"}
    ):
        raise ValueError("Approve exactly the complete pre-manifest batch.")
    community = str(UUID(approval["community_id"]))
    if destination.exists():
        raise FileExistsError(f"Choose a new destination: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "job_id": job_id,
        "source": legacy.get("source", ""),
        "collection": legacy.get("collection", ""),
        "source_url": legacy.get("source_url", ""),
        "community_id": community,
        "uploader_email": legacy.get("uploader_email", ""),
        "uploaded_at": legacy["uploaded_at"],
        "manifest": [],
        "legacy_intake": {
            "sidecar_sha256": sidecar_hash,
            "authority_ref": approval["authority_ref"],
            "reviewed_by": approval["reviewed_by"],
        },
    }
    total_bytes = 0
    with TemporaryDirectory(prefix=".legacy-intake-", dir=destination.parent) as working:
        batch = Path(working) / job_id
        batch.mkdir(mode=0o700)
        for index, item in enumerate(sorted(files, key=lambda row: row["filename"])):
            name = item["filename"]
            origin = source / name
            if Path(name).name != name or name.startswith(".") or origin.is_symlink() or not origin.is_file():
                raise ValueError("Legacy entries must be regular files in the selected batch.")
            with origin.open("rb") as file:
                content = file.read(FILE_LIMIT + 1)
            digest = hashlib.sha256(content).hexdigest()
            total_bytes += len(content)
            if len(content) > FILE_LIMIT or total_bytes > BATCH_LIMIT or digest != item["sha256"]:
                raise ValueError("Legacy original differs from the approved digest or exceeds the size limit.")
            prepared_name = f"{job_id}-legacy-{index + 1}{origin.suffix.lower()}"
            (batch / prepared_name).write_bytes(content)
            metadata["manifest"].append({
                "filename": prepared_name,
                "original_filename": name,
                "bytes": len(content),
                "sha256": digest,
            })
        (batch / "_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        return prepare_batch(batch, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_dir", type=Path, help="Staged job directory or an approved local manifest.")
    parser.add_argument("destination", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--approved-local", action="store_true", help="Read one approved private manifest.")
    mode.add_argument("--approved-legacy", action="store_true", help="Read one approved legacy staging manifest.")
    parser.add_argument("--execute", action="store_true", help="Run local detection and write the review bundle.")
    args = parser.parse_args()
    destination = args.destination.resolve()
    if Path(__file__).resolve().parents[1] in destination.parents:
        parser.error("The review bundle must be outside the application checkout.")
    if not args.execute:
        print("Dry run. Use --execute to prepare the specified batch offline.")
        return
    prepare = prepare_batch
    if args.approved_local:
        prepare = prepare_private_manifest
    elif args.approved_legacy:
        prepare = prepare_legacy_manifest
    result = prepare(args.batch_dir, destination)
    print(f"Prepared {len(result['photo_ids'])} photo(s) for review in {destination}.")


if __name__ == "__main__":
    main()
