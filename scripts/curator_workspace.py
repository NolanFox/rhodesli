"""Private file custody and queue queries for the standalone curator desk."""

import fcntl
import hashlib
import json
import os
import re
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import normalize
from uuid import uuid4

from PIL import Image, ImageOps
from starlette.datastructures import UploadFile

from app.upload_staging import BATCH_LIMIT, FILE_LIMIT, IMAGE_FORMATS, ITEM_LIMIT
from scripts.curator_regions import marked_regions
from scripts.prepare_staged_upload import prepare_private_manifest
from scripts.record_photo_review import record_decision

CHECKOUT = Path(__file__).resolve().parents[1]
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
BATCH_ID = re.compile(r"[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")
SIDE_SUFFIX = re.compile(r"^(.*?)[ _-](front|back|recto|verso)$", re.I)
SIDE_ORDER = {"front": 0, "single": 1, "back": 2, "attachment": 3}
FIELDS = ("source", "custodian", "rights", "date", "album", "branch")


def label(value, name, *, required=False, limit=400, multiline=False):
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text.")
    result = value.strip()
    if required and not result:
        raise ValueError(f"{name} is required.")
    line_whitespace = "\r\n\t" if multiline else ""
    if len(result) > limit or any(ord(character) < 32 and character not in line_whitespace for character in result):
        raise ValueError(f"{name} is too long or contains unsupported characters.")
    return result


def filename(value):
    name = label(value, "Filename", required=True, limit=200)
    if name != value or name.startswith(".") or "/" in name or "\\" in name:
        raise ValueError("Select files with ordinary unique filenames and no folder paths.")
    if Path(name).suffix.lower() not in IMAGE_FORMATS:
        raise ValueError("Choose a JPEG, PNG, WebP, GIF, BMP or TIFF scan.")
    return name


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def media_path(bundle, relative, directories):
    """Resolve only regular, non-symlink files in known bundle namespaces."""
    parts = Path(relative).parts
    if len(parts) != 2 or parts[0] not in directories or parts[1] in {"", ".", ".."}:
        return None
    candidate = bundle.joinpath(*parts)
    if candidate.is_file() and not candidate.is_symlink() and not candidate.parent.is_symlink():
        return candidate
    return None


def inventory_dimensions(path, **_kwargs):
    with Image.open(path) as image:
        width, height = ImageOps.exif_transpose(image).size
        return [], width, height


def build_manifest(files, details):
    """Build an ordinary approved intake manifest from a curated set of scans."""
    collection = label(details["collection"], "Collection", required=True)
    ref = details.get("collection_ref", "")
    if not REF.fullmatch(ref):
        raise ValueError("Use an existing collection reference or create a new collection.")
    reviewer = label(details["review_approved_by"], "Reviewer", required=True)
    batch_ref = details.get("draft") or uuid4().hex
    approved_at = datetime.now(timezone.utc).isoformat()
    manifest = {
        "schema": "private-photo-intake/1",
        "collection_ref": ref,
        "batch_ref": batch_ref,
        "collection": collection,
        "review_approved_by": reviewer,
        "approved_at": approved_at,
        **{key: details.get(key, "") for key in FIELDS},
    }
    sides = {}
    if details.get("pair_sides"):
        for name in files:
            match = SIDE_SUFFIX.fullmatch(Path(name).stem)
            if match:
                stem, raw_side = match.groups()
                side = {"recto": "front", "verso": "back"}.get(raw_side.lower(), raw_side.lower())
                sides.setdefault(stem.casefold(), []).append((name, side))
    pairs = {}
    for stem, entries in sides.items():
        if sorted(side for _, side in entries) != ["back", "front"]:
            raise ValueError("Each named front/back pair needs one file for each side. Turn off pairing to import them separately.")
        group = hashlib.sha256(f"{batch_ref}\0pair\0{stem}".encode()).hexdigest()[:32]
        pairs.update({name: (side, group) for name, side in entries})
    manifest["assets"] = [
        {
            "asset_ref": hashlib.sha256(f"{batch_ref}\0asset\0{name}".encode()).hexdigest()[:32],
            "path": name,
            "sha256": digest,
            "side": pairs.get(name, ("single", ""))[0],
            "pair_ref": pairs.get(name, ("single", ""))[1],
        }
        for name, digest in sorted(files.items(), key=lambda entry: entry[0].casefold())
    ]
    return manifest


def checked_manifest(value, files):
    if not isinstance(value, dict) or value.get("schema") != "private-photo-intake/1":
        raise ValueError("Choose a private-photo-intake/1 manifest.")
    result = {"schema": value["schema"]}
    for key in ("collection_ref", "batch_ref"):
        ref = label(value.get(key, ""), key, required=True)
        if not REF.fullmatch(ref):
            raise ValueError("Collection and batch references must be stable identifiers.")
        result[key] = ref
    for key in ("collection", "review_approved_by", "approved_at", *FIELDS):
        result[key] = label(value.get(key, ""), key, required=key in {"collection", "review_approved_by", "approved_at"})
    if value.get("source_url"):
        result["source_url"] = label(value["source_url"], "Source reference", limit=2000)
    try:
        approved = datetime.fromisoformat(result["approved_at"])
        if approved.tzinfo is None:
            raise ValueError
    except ValueError:
        raise ValueError("The approval timestamp must include its time zone.") from None

    assets = value.get("assets")
    if not isinstance(assets, list) or not 1 <= len(assets) <= ITEM_LIMIT or any(not isinstance(row, dict) for row in assets):
        raise ValueError("The manifest must list between 1 and 200 assets.")
    result["assets"] = []
    refs, names = set(), set()
    pairs = {}
    for row in assets:
        name = filename(row.get("path", ""))
        ref = label(row.get("asset_ref", ""), "Asset reference", required=True)
        digest = row.get("sha256", "")
        side = row.get("side", "single")
        pair = label(row.get("pair_ref", ""), "Pair reference")
        if (
            not REF.fullmatch(ref)
            or ref in refs
            or name in names
            or not isinstance(digest, str)
            or not SHA256.fullmatch(digest)
            or files.get(name) != digest
        ):
            raise ValueError("Asset references or filenames repeat, or files do not match the approved checksums.")
        if side not in ("single", "front", "back", "attachment") or (bool(pair) != (side != "single")):
            raise ValueError("Each paired side or attachment needs a pair reference.")
        if pair:
            if not REF.fullmatch(pair):
                raise ValueError("Use a stable pair reference.")
            pairs.setdefault(pair, []).append(side)
        refs.add(ref)
        names.add(name)
        source_title = label(row.get("source_title", ""), "Source title")
        result["assets"].append({
            "asset_ref": ref, "path": name, "sha256": digest, "side": side, "pair_ref": pair,
            **({"source_title": source_title} if source_title else {}),
            **{
                key: label(row.get(key, result[key]), key, required=key in {"source", "custodian", "rights"})
                for key in FIELDS
            },
        })
    if names != files.keys():
        raise ValueError("Select exactly the original files named in the manifest.")
    if any(sides.count("front") != 1 or sides.count("back") > 1 for sides in pairs.values()):
        raise ValueError("Each group needs one front scan and can include one back scan and attachments.")
    return result


def asset_source_title(asset):
    title = asset.get("source_title", "")
    if title:
        return title
    # The original museum adapter stored structured catalog fields in Source.
    # Recover those already-approved titles without rewriting existing intakes.
    ref = re.fullmatch(r"CMA:([1-9][0-9]*)", asset.get("asset_ref", ""))
    if not ref or asset.get("custodian") != "The Cleveland Museum of Art":
        return ""
    object_id = ref[1]
    if asset.get("path") != f"cma-{object_id}.jpg":
        return ""
    accession, _, fields = asset.get("source", "").partition(f" · {object_id} · ")
    if not accession.startswith("CMA ") or not fields:
        return ""
    for host in ("clevelandart.org", "www.clevelandart.org"):
        title, separator, credit = fields.rpartition(f" · https://{host}/art/{accession[4:]} · ")
        if separator and title and credit:
            return title
    return ""


@dataclass
class Item:
    bundle: Path
    batch_id: str
    photo_id: str
    title: str
    assets: list[dict]
    photo: dict
    collection: str
    collection_ref: str
    reviewer: str
    history: dict[str, list[dict]]
    filing_revision: int = 0
    manual_regions: dict[str, dict] = field(default_factory=dict)

    @property
    def key(self):
        return f"{self.batch_id}:{self.photo_id}"

    @property
    def primary(self):
        return self.assets[0]

    @property
    def display_title(self):
        return asset_source_title(self.primary) or self.title

    @property
    def is_companion(self):
        return not any(asset["side"] in {"single", "front"} for asset in self.assets)

    @property
    def regions(self):
        return ["photo", *self.photo.get("face_ids", []), *self.manual_region_ids]

    @property
    def manual_region_ids(self):
        return [key for key, row in self.manual_regions.items() if row["action"] != "withdrawn"]

    @property
    def state(self):
        whole = self.head("photo")
        if whole and whole["state"] in {"unresolved", "human_confirmed"}:
            return "confirmed" if whole["state"] == "human_confirmed" else "unresolved"
        region_states = self.region_states
        if not region_states:
            return "unknown"
        if all(region_states):
            return "unresolved" if "unresolved" in region_states else "confirmed"
        return "partial" if any(region_states) else "proposed"

    @property
    def region_states(self):
        return [head["state"] if (head := self.head(region)) and head["state"] != "retracted" else ""
                for region in self.regions[1:]]

    @property
    def is_reviewed(self):
        return self.state in {"confirmed", "unresolved"}

    def head(self, region):
        return self.history.get(region, [None])[-1]

    def image(self):
        relative = Path(self.photo["path"])
        if relative.suffix.lower() in {".tif", ".tiff"}:
            return media_path(self.bundle, f"previews/{relative.stem}.jpg", {"previews"})
        return media_path(self.bundle, str(relative), {"raw_photos"})

    def crop(self, region):
        if region not in self.regions[1:] or not REF.fullmatch(region):
            return None
        return media_path(self.bundle, f"crops/{region}.jpg", {"crops"})


def load_items(bundle, batch_id):
    manifest = read_json(bundle / "intake.json")
    receipt = read_json(bundle / "receipt.json")
    by_filename = {asset["filename"]: asset for asset in receipt["batch_manifest"]}
    by_ref = {asset["asset_ref"]: asset for asset in manifest["assets"]}
    reviews = {}
    for ledger in (bundle / "reviews").glob("*"):
        if not ledger.is_dir() or ledger.is_symlink():
            continue
        decisions = [read_json(path) for path in ledger.glob("*.json")]
        if not decisions:
            continue
        by_prior = {row["supersedes"]: row for row in decisions}
        prior = None
        ordered = []
        while prior in by_prior and len(ordered) < len(decisions):
            row = by_prior[prior]
            ordered.append(row)
            prior = row["revision"]
        if len(ordered) != len(decisions):
            raise ValueError("The review ledger contains conflicting or incomplete history.")
        first = ordered[0]
        reviews.setdefault(first["photo_id"], {})[first["region"]] = ordered

    assets = {}
    for row in receipt["input_outcomes"]:
        receipt_asset = by_filename[row["filename"]]
        asset = by_ref[receipt_asset["asset_ref"]]
        if asset["sha256"] != row["sha256"]:
            raise ValueError("Intake and preparation checksums disagree.")
        assets.setdefault(row["photo_id"], []).append({**asset, "outcome": row["outcome"]})
    photos = read_json(bundle / "data" / "photo_index.json")["photos"]
    return [
        Item(bundle, batch_id, photo_id, aliases[0]["path"], aliases, photos[photo_id],
             manifest["collection"], manifest["collection_ref"], manifest["review_approved_by"],
             reviews.get(photo_id, {}), manual_regions=marked_regions(bundle, photo_id))
        for photo_id, rows in assets.items()
        if (aliases := sorted(rows, key=lambda asset: (SIDE_ORDER[asset["side"]], asset["path"])))
    ]


class CuratorWorkspace:
    def __init__(self, directory):
        self.workspace = directory.resolve()
        ancestors = (self.workspace, *self.workspace.parents)
        if self.workspace in CHECKOUT.parents or CHECKOUT in ancestors or any((path / ".git").exists() for path in ancestors):
            raise ValueError("Use a dedicated private workspace outside every Git checkout.")
        self.workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.workspace.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("The workspace must be owned by the operator with mode 0700.")
        self.batches = self.workspace / "batches"
        self.batches.mkdir(mode=0o700, exist_ok=True)
        if self.batches.is_symlink():
            raise ValueError("The batch directory must be inside the private workspace.")

    @contextmanager
    def locked(self):
        descriptor = os.open(self.workspace / ".desk.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def items(self):
        results = []
        for batch in sorted(self.batches.iterdir()):
            if BATCH_ID.fullmatch(batch.name) and batch.is_dir() and not batch.is_symlink():
                bundle = batch / "bundle"
                if bundle.is_dir() and not bundle.is_symlink():
                    results.extend(load_items(bundle, batch.name))
        from scripts.curator_organization import decorate, order_key
        return sorted(decorate(self.workspace, results), key=order_key)

    def find(self, batch_id, photo_id):
        if not BATCH_ID.fullmatch(batch_id) or not REF.fullmatch(photo_id):
            return None
        batch = self.batches / batch_id
        bundle = batch / "bundle"
        if not bundle.is_dir() or batch.is_symlink() or bundle.is_symlink():
            return None
        from scripts.curator_organization import decorate
        return next((item for item in decorate(self.workspace, load_items(bundle, batch_id)) if item.photo_id == photo_id), None)

    def import_batch(self, uploads, details, supplied=None, *, detector=inventory_dimensions, comparison_model=""):
        if not 1 <= len(uploads) <= ITEM_LIMIT:
            raise ValueError("Choose between 1 and 200 original images.")
        with TemporaryDirectory(prefix=".import-", dir=self.workspace) as working:
            draft = Path(working)
            originals = draft / "originals"
            originals.mkdir(mode=0o700)
            files = {}
            names = set()
            total = 0
            for upload in uploads:
                name = filename(upload.filename)
                normalized_name = normalize("NFD", name).casefold()
                if normalized_name in names:
                    raise ValueError("Select one original for each distinct filename.")
                names.add(normalized_name)
                digest = hashlib.sha256()
                size = 0
                with (originals / name).open("xb") as output:
                    while content := upload.file.read(1024 * 1024):
                        size += len(content)
                        total += len(content)
                        if size > FILE_LIMIT or total > BATCH_LIMIT:
                            raise ValueError("The upload exceeds the file or batch limit.")
                        output.write(content)
                        digest.update(content)
                files[name] = digest.hexdigest()

            if supplied is None:
                known = {item.collection_ref: item.collection for item in self.items()}
                if details.get("collection_ref"):
                    if details["collection_ref"] not in known:
                        raise ValueError("Choose a collection from this workspace.")
                    details["collection"] = known[details["collection_ref"]]
                else:
                    draft_ref = details.get("draft") or uuid4().hex
                    details["collection_ref"] = hashlib.sha256(f"collection\0{draft_ref}".encode()).hexdigest()[:32]
                    if any(ref != details["collection_ref"] and name.casefold() == details["collection"].strip().casefold()
                           for ref, name in known.items()):
                        raise ValueError("This collection name exists. Choose it from the list to add another batch.")
            manifest = checked_manifest(supplied if supplied is not None else build_manifest(files, details), files)
            batch_id = hashlib.sha256(f'{manifest["collection_ref"]}\0{manifest["batch_ref"]}'.encode()).hexdigest()[:32]
            source = originals / "manifest.json"
            source.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            destination = self.batches / batch_id
            if destination.exists():
                if destination.is_symlink() or (destination / "bundle").is_symlink():
                    raise ValueError("A batch folder could not be opened safely.")
                existing = read_json(destination / "bundle" / "intake.json")
                if supplied is None:
                    manifest["approved_at"] = existing["approved_at"]
                if existing != manifest:
                    raise ValueError("This batch reference is already in use with different metadata.")
                if comparison_model:
                    from scripts.curator_face_comparisons import index_existing_regions

                    index_existing_regions(destination / "bundle", batch_id, comparison_model, detector)
                return batch_id, False
            collection_items = [item for item in self.items() if item.collection_ref == manifest["collection_ref"]]
            if any(item.collection != manifest["collection"] for item in collection_items):
                raise ValueError("Use the existing name for this collection reference.")
            previous = {asset["asset_ref"]: asset["sha256"] for item in collection_items for asset in item.assets}
            if any(previous.get(asset["asset_ref"], asset["sha256"]) != asset["sha256"] for asset in manifest["assets"]):
                raise ValueError("A stable asset reference already points to different image bytes.")
            bundle = draft / "bundle"
            prepare_private_manifest(source, bundle, detector=detector, temp_parent=draft)
            source.replace(bundle / "intake.json")
            if comparison_model:
                from scripts.curator_face_comparisons import index_fresh_intake

                index_fresh_intake(bundle, batch_id, comparison_model)
            draft.rename(destination)
        return batch_id, True

    def import_manifest(self, path, *, detector=inventory_dimensions, comparison_model=""):
        """Read an explicit local manifest and same-folder originals for an offline intake."""
        manifest = read_json(path)
        if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
            raise ValueError("Choose a private-photo-intake/1 manifest with an asset list.")
        if not 1 <= len(manifest["assets"]) <= ITEM_LIMIT:
            raise ValueError("The manifest must list between 1 and 200 assets.")
        with ExitStack() as stack, self.locked():
            uploads = []
            for asset in manifest["assets"]:
                if not isinstance(asset, dict):
                    raise ValueError("The manifest contains an invalid asset.")
                name = filename(asset.get("path", ""))
                original = path.parent / name
                if original.is_symlink() or not original.is_file():
                    raise ValueError("Every original must be a regular file beside its manifest.")
                uploads.append(UploadFile(stack.enter_context(original.open("rb")), filename=name))
            return self.import_batch(uploads, {}, manifest, detector=detector, comparison_model=comparison_model)

    @staticmethod
    def original(item, asset_ref):
        entry = next((asset for asset in item.assets if asset["asset_ref"] == asset_ref), None)
        if entry is None:
            return None
        path = media_path(item.bundle.parent, f'originals/{entry["path"]}', {"originals"})
        if path:
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"]:
                    return path
        return None

    def review(self, item, region, expected, state, reviewer, evidence, person_ref=None):
        from scripts.curator_genealogy import verify_review_reference

        if region not in item.regions:
            raise ValueError("Choose a region from this photo.")
        reviewer = label(reviewer, "Reviewer", required=True)
        evidence = label(evidence, "Evidence", required=True, limit=2000, multiline=True)
        person_ref = label(person_ref or "", "Person reference", limit=128)
        if person_ref and not REF.fullmatch(person_ref):
            raise ValueError("Use a stable person record reference.")
        head = item.head(region)
        revision = head["revision"] if head else ""
        if expected != revision:
            raise ValueError("The review changed in another tab. Reload this photo before saving.")
        if state not in {"unresolved", "human_confirmed", "undo"}:
            raise ValueError("Choose an available review action.")
        if state == "undo" and (not head or head["state"] == "retracted"):
            raise ValueError("There is no active decision to undo.")
        annotation = hashlib.sha256(f"{item.photo_id}\0{region}".encode()).hexdigest()[:32]
        reviews = item.bundle / "reviews"
        ledger = reviews / annotation
        if any(path.is_symlink() for path in (reviews, ledger, ledger / ".revision.lock")):
            raise ValueError("The review ledger must be stored inside this bundle.")
        return record_decision(item.bundle, item.photo_id, region=region, reviewer=reviewer, state=state,
                               evidence=evidence, person_ref=person_ref or None, supersedes=revision or None,
                               allow_manual_region=True,
                               validate_person_ref=lambda ref: verify_review_reference(self.workspace, item.collection_ref, ref))
