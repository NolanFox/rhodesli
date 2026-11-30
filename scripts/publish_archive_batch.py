#!/usr/bin/env python3
"""Publish derivatives from one explicitly approved public archive batch."""

import argparse
import hashlib
import io
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from uuid import UUID

from PIL import Image

from app.upload_staging import BATCH_LIMIT, FILE_LIMIT, ITEM_LIMIT, stage_manifest_digest, validate_upload


@dataclass(frozen=True)
class ApprovedObject:
    key: str
    content: bytes
    sha256: str


@dataclass(frozen=True)
class Publication:
    job_id: str
    community_id: str
    community_slug: str
    destination: dict
    approval_sha256: str
    stage_manifest_sha256: str
    complete_batch: bool
    photos: tuple[dict, ...]
    objects: tuple[ApprovedObject, ...]
    prepared_to_published: tuple[tuple[str, str], ...]


def _read_verified(path: Path, expected_hash: str) -> bytes:
    with path.open("rb") as source:
        content = source.read(FILE_LIMIT + 1)
    if len(content) > FILE_LIMIT or hashlib.sha256(content).hexdigest() != expected_hash:
        raise ValueError("Media does not match its approved SHA-256 or size limit.")
    return content


def _approved_jpeg(root: Path, spec: dict, key: str) -> tuple[ApprovedObject, tuple[int, int]]:
    path = (root / spec["file"]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in {".jpg", ".jpeg"}:
        raise ValueError("Use an approved JPEG in the release derivatives directory.")
    content = _read_verified(path, spec["sha256"])
    validate_upload(content, ".jpg")
    with Image.open(io.BytesIO(content)) as image:
        image.load()
        if set(image.info) - {"jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi", "progressive", "progression"}:
            raise ValueError("Remove embedded metadata before approving a publication derivative.")
        return ApprovedObject(key, content, spec["sha256"]), image.size


def build_publication(bundle: Path, approval_path: Path) -> Publication:
    """Resolve reviewed derivatives and prove their relationship to one staged batch."""
    bundle = bundle.resolve(strict=True)
    approval_bytes = approval_path.read_bytes()
    approval = json.loads(approval_bytes)
    auth = approval["approval"]
    if (
        approval["schema"] != "rhodesli-publication/1"
        or auth.get("scope") != "public"
        or not auth.get("reviewed_by", "").strip()
        or not auth.get("authority_ref", "").strip()
    ):
        raise ValueError("An explicit public release approval is required.")
    receipt = json.loads((bundle / "receipt.json").read_text(encoding="utf-8"))
    job_id = approval["job_id"]
    community_id = str(UUID(approval["community_id"]))
    slug = approval["community_slug"]
    if (
        not re.fullmatch(r"[0-9a-f]{8}|[0-9a-f]{32}", job_id)
        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
        or receipt.get("job_id") != job_id
        or receipt.get("community_id") != community_id
        or any("asset_ref" in item for item in receipt["batch_manifest"])
    ):
        raise ValueError("The public release approval does not match a hosted staging batch.")

    index = json.loads((bundle / "data/photo_index.json").read_text(encoding="utf-8"))["photos"]
    prepared = {item["photo_id"]: item["sha256"] for item in receipt["input_outcomes"] if item["outcome"] == "prepared"}
    approved = approval["photos"]
    approved_ids = {item["prepared_photo_id"] for item in approved}
    if not 1 <= len(approved) <= ITEM_LIMIT or len(approved_ids) != len(approved) or approved_ids - prepared.keys():
        raise ValueError("Select a nonempty set of distinct prepared photos for release.")

    root = approval_path.resolve().parent / "derivatives"
    if root.is_symlink():
        raise ValueError("The release derivatives directory must be local to the approval.")
    destination = approval["destination"]
    if set(destination) != {"r2_endpoint", "r2_bucket", "supabase_url"} or not all(destination.values()):
        raise ValueError("Name the exact publication destination in the release approval.")
    photos = []
    objects = []
    allocations = []
    used_faces = set()
    total_size = 0
    for item in sorted(approved, key=lambda row: row["prepared_photo_id"]):
        prepared_id = item["prepared_photo_id"]
        row = index[prepared_id]
        original = (bundle / row["path"]).resolve()
        if not original.is_relative_to(bundle / "raw_photos") or item["prepared_sha256"] != prepared[prepared_id]:
            raise ValueError("The release approval does not pin the staged original.")
        _read_verified(original, prepared[prepared_id])
        opaque_id = hashlib.sha256(prepared_id.encode()).hexdigest()[:24]
        photo_id = f"inbox_{job_id}_{opaque_id}"
        key = f"raw_photos/archive-{job_id}-{opaque_id}.jpg"
        media, (width, height) = _approved_jpeg(root, item["derivative"], key)
        objects.append(media)
        total_size += len(media.content)
        faces = []
        for crop in item.get("crops", []):
            face_id = crop["face_id"]
            if (
                face_id not in row["face_ids"]
                or face_id in used_faces
                or not re.fullmatch(r"inbox_[0-9a-f]{12}", face_id)
            ):
                raise ValueError("An approved crop must refer to a distinct region on its prepared photo.")
            used_faces.add(face_id)
            media, _ = _approved_jpeg(root, crop, f"crops/{face_id}.jpg")
            objects.append(media)
            total_size += len(media.content)
            if total_size > BATCH_LIMIT:
                raise ValueError("Publication derivatives exceed the batch size limit.")
            box = crop.get("bbox")
            if box is not None and (
                len(box) != 4
                or any(type(value) is not int for value in box)
                or not 0 <= box[0] < box[2] <= width
                or not 0 <= box[1] < box[3] <= height
            ):
                raise ValueError("The approved box must fit the published derivative.")
            faces.append({"face_id": face_id, "bbox": box})
        if total_size > BATCH_LIMIT:
            raise ValueError("Publication derivatives exceed the batch size limit.")
        source = item["public_source"].strip()
        collection = item["public_collection"].strip()
        if not source or not collection:
            raise ValueError("A public source and collection are required for each published photo.")
        source_url = item.get("public_source_url") or None
        if source_url:
            url = urlsplit(source_url)
            if url.scheme not in {"http", "https"} or not url.hostname or url.username is not None:
                raise ValueError("Provide a public HTTP or HTTPS source URL without credentials.")
        photos.append(
            {
                "photo_id": photo_id,
                "path": key,
                "source": source,
                "collection": collection,
                "source_url": source_url,
                "width": width,
                "height": height,
                "faces": faces,
            }
        )
        allocations.append((prepared_id, photo_id))
    return Publication(
        job_id,
        community_id,
        slug,
        destination,
        hashlib.sha256(approval_bytes).hexdigest(),
        stage_manifest_digest(receipt["batch_manifest"]),
        approved_ids == prepared.keys(),
        tuple(photos),
        tuple(objects),
        tuple(allocations),
    )


def publish(publication: Publication, store, catalog) -> dict:
    """Read back approved objects, commit the catalog, then verify the committed rows."""
    catalog.check_community(publication)
    for item in publication.objects:
        store.put_once(item)
        content = store.read(item)
        if hashlib.sha256(content).hexdigest() != item.sha256:
            raise ValueError(f"Stored bytes differ for {item.key}.")
        with Image.open(io.BytesIO(content)) as image:
            image.load()
    catalog.apply(publication, verify_only=False)
    catalog.apply(publication, verify_only=True)
    return {
        "schema": "rhodesli-publication-receipt/1",
        "job_id": publication.job_id,
        "community_id": publication.community_id,
        "community_slug": publication.community_slug,
        "approval_sha256": publication.approval_sha256,
        "stage_manifest_sha256": publication.stage_manifest_sha256,
        "complete_batch": publication.complete_batch,
        "photo_ids": [row["photo_id"] for row in publication.photos],
        "catalog_photos": list(publication.photos),
        "prepared_to_published": dict(publication.prepared_to_published),
        "objects": [{"key": item.key, "sha256": item.sha256} for item in publication.objects],
        "verified_at": datetime.now(timezone.utc).isoformat(),
    }


class R2PublicationStore:
    def __init__(self, client, bucket: str):
        self.client = client
        self.bucket = bucket

    def put_once(self, item: ApprovedObject) -> None:
        from botocore.exceptions import ClientError

        try:
            self.client.put_object(
                Bucket=self.bucket, Key=item.key, Body=item.content, ContentType="image/jpeg", IfNoneMatch="*"
            )
        except ClientError as exc:
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 412:
                raise

    def read(self, item: ApprovedObject) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=item.key)
        with response["Body"] as stream:
            if response["ContentType"] != "image/jpeg":
                raise ValueError(f"Stored content type differs for {item.key}.")
            return stream.read(FILE_LIMIT + 1)


class SupabasePublicationCatalog:
    def __init__(self, client):
        self.client = client

    def check_community(self, publication: Publication) -> None:
        self.apply(publication, verify_only=True, check_only=True)

    def apply(self, publication: Publication, *, verify_only: bool, check_only: bool = False) -> None:
        result = self.client.rpc(
            "publish_archive_batch",
            {
                "p_community_id": publication.community_id,
                "p_community_slug": publication.community_slug,
                "p_job_id": publication.job_id,
                "p_photos": [] if check_only else list(publication.photos),
                "p_verify_only": verify_only,
            },
        ).execute()
        if result.data != (0 if check_only else len(publication.photos)):
            raise RuntimeError("The catalog did not confirm the publication batch.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("approval", type=Path)
    parser.add_argument("--receipt", type=Path, help="New receipt outside Git, after storage and catalog verification.")
    parser.add_argument("--execute", action="store_true", help="Write only to the destination named in the approval.")
    args = parser.parse_args()
    try:
        publication = build_publication(args.bundle, args.approval)
        if not args.execute:
            print(f"Validated {len(publication.photos)} approved photos and {len(publication.objects)} objects.")
            return
        if (
            not args.receipt
            or args.receipt.exists()
            or Path(__file__).resolve().parents[1] in args.receipt.resolve().parents
        ):
            raise ValueError("Choose a new receipt path outside the application checkout.")
        from boto3 import client as s3_client
        from supabase import create_client

        endpoint = os.environ["RHODESLI_PUBLICATION_R2_ENDPOINT"]
        bucket = os.environ["RHODESLI_PUBLICATION_R2_BUCKET"]
        url = os.environ["RHODESLI_PUBLICATION_SUPABASE_URL"]
        if publication.destination != {"r2_endpoint": endpoint, "r2_bucket": bucket, "supabase_url": url}:
            raise ValueError("The configured destination does not match the release approval.")
        store = R2PublicationStore(
            s3_client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=os.environ["RHODESLI_PUBLICATION_R2_KEY_ID"],
                aws_secret_access_key=os.environ["RHODESLI_PUBLICATION_R2_SECRET"],
            ),
            bucket,
        )
        catalog = SupabasePublicationCatalog(create_client(url, os.environ["RHODESLI_PUBLICATION_SERVICE_KEY"]))
        receipt = publish(publication, store, catalog)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.receipt.parent) as draft:
            json.dump(receipt, draft, indent=2)
            draft.write("\n")
            draft.flush()
            os.link(draft.name, args.receipt)
        print(
            f"Verified {len(publication.photos)} published photos. Check the normal archive routes before marking the batch processed."
        )
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
