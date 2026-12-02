"""Versioned human-marked regions on checksum-verified local scans."""

import hashlib
import io
import re
from datetime import UTC, datetime

from PIL import Image, ImageOps

from scripts.curator_evidence import local_database


_REGION = re.compile(r"manual-[0-9a-f]{32}")
_COORDINATE = re.compile(r"[0-9]{1,8}")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS region (
    photo_id TEXT NOT NULL, id TEXT NOT NULL, source_asset TEXT NOT NULL,
    source_sha256 TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
    x1 INTEGER NOT NULL, y1 INTEGER NOT NULL, x2 INTEGER NOT NULL, y2 INTEGER NOT NULL,
    crop BLOB NOT NULL,
    PRIMARY KEY (photo_id, id)
);
CREATE TABLE IF NOT EXISTS region_event (
    revision INTEGER PRIMARY KEY, photo_id TEXT NOT NULL, region_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('proposed', 'withdrawn', 'restored')),
    operator TEXT NOT NULL, at TEXT NOT NULL, related_region TEXT,
    FOREIGN KEY (photo_id, region_id) REFERENCES region (photo_id, id)
);
CREATE INDEX IF NOT EXISTS region_latest ON region_event (photo_id, region_id, revision);
"""
_HEADS = """
SELECT r.id, r.source_asset, r.source_sha256, r.width, r.height, r.x1, r.y1, r.x2, r.y2,
       e.revision, e.action, e.related_region
  FROM region r JOIN region_event e ON e.revision = (
       SELECT max(revision) FROM region_event
        WHERE photo_id = r.photo_id AND region_id = r.id)
 WHERE r.photo_id = ? ORDER BY r.rowid
"""


def _db(bundle, *, write=False):
    return local_database(bundle, "manual-regions.sqlite3", _SCHEMA, {}, write=write, version=1)


def marked_regions(bundle, photo_id):
    with _db(bundle) as db:
        return _heads(db, photo_id) if db is not None else {}


def _heads(db, photo_id):
    return {row["id"]: dict(row) for row in db.execute(_HEADS, (photo_id,))}


def used_hints(bundle, photo_id):
    with _db(bundle) as db:
        if db is None:
            return set()
        rows = db.execute(
            "SELECT related_region FROM region_event WHERE photo_id=? AND action='proposed' "
            "AND related_region LIKE 'hint-%'",
            (photo_id,),
        )
        return {row[0].removeprefix("hint-") for row in rows}


def is_active_region(bundle, photo_id, region_id):
    if not _REGION.fullmatch(region_id):
        return False
    region = marked_regions(bundle, photo_id).get(region_id)
    return region is not None and region["action"] != "withdrawn"


def active_crop(bundle, photo_id, region_id):
    if not _REGION.fullmatch(region_id):
        return None
    with _db(bundle) as db:
        if db is None:
            return None
        row = db.execute("""
            SELECT r.crop, (SELECT action FROM region_event WHERE photo_id = r.photo_id
                           AND region_id = r.id ORDER BY revision DESC LIMIT 1) AS action
              FROM region r WHERE r.photo_id = ? AND r.id = ?
        """, (photo_id, region_id)).fetchone()
        return row["crop"] if row and row["action"] != "withdrawn" else None


def latest_revision(regions):
    return max((row["revision"] for row in regions.values()), default=0)


def source_asset(item, asset_ref):
    for asset in item.assets:
        if asset["asset_ref"] == asset_ref and asset["side"] in {"single", "front"}:
            return asset
    raise ValueError("Choose the front or single scan to mark a person region.")


def _source_path(item):
    from scripts.curator_workspace import media_path

    path = media_path(item.bundle, item.photo["path"], {"raw_photos"})
    if path is None:
        raise ValueError("The original scan is unavailable in this bundle.")
    return path


def _display_image(image):
    if getattr(image, "n_frames", 1) != 1:
        raise ValueError("Choose a scan with one image frame to mark a person region.")
    return ImageOps.exif_transpose(image)


def displayed_size(item):
    with Image.open(_source_path(item)) as image:
        return _display_image(image).size


def _box(raw, size):
    if len(raw) != 4 or not all(isinstance(value, str) and _COORDINATE.fullmatch(value) for value in raw):
        raise ValueError("Supply four whole-number pixel bounds.")
    x1, y1, x2, y2 = map(int, raw)
    width, height = size
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError("Choose a rectangle inside the displayed scan. Right and bottom must exceed left and top.")
    return x1, y1, x2, y2


def _make_crop(item, digest, bounds, expected_size):
    with _source_path(item).open("rb") as scan:
        if hashlib.file_digest(scan, "sha256").hexdigest() != digest:
            raise ValueError("The displayed scan no longer matches its intake checksum.")
        scan.seek(0)
        with Image.open(scan) as original:
            displayed = _display_image(original)
            if expected_size != displayed.size:
                raise ValueError("The scan dimensions changed. Reload it before marking a region.")
            box = _box(bounds, displayed.size)
            crop = displayed.crop(box).convert("RGB")
            crop.thumbnail((640, 640))
    clean = Image.new("RGB", crop.size)
    clean.paste(crop)
    with io.BytesIO() as output:
        clean.save(output, format="JPEG", quality=90)
        return box, output.getvalue()


def update_regions(item, *, asset_ref, digest, revision, action, operator, region_id="", bounds=(), size=(), hint=""):
    """Append one geometry event. The desk holds its normal workspace mutation lock."""
    from scripts.curator_workspace import label

    asset = source_asset(item, asset_ref)
    if digest != asset["sha256"]:
        raise ValueError("The source checksum changed. Reload this scan before editing its regions.")
    operator = label(operator, "Curator", required=True, limit=150)
    if action not in {"propose", "replace", "withdraw", "restore"}:
        raise ValueError("Choose an available region action.")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9]{1,18}", revision):
        raise ValueError("Reload the scan before editing its regions.")

    with _db(item.bundle, write=True) as db:
        regions = _heads(db, item.photo_id)
        if int(revision) != latest_revision(regions):
            raise ValueError("The regions changed in another tab. Reload this scan before editing.")
        region = regions.get(region_id) if action != "propose" else None
        if action != "propose" and (not region or digest != region["source_sha256"]):
            raise ValueError("Choose a mark on the current scan.")
        if action in {"replace", "withdraw"}:
            if region["action"] == "withdrawn":
                raise ValueError("This mark has already been withdrawn.")
            current = item.head(region_id)
            if current and current["state"] != "retracted":
                raise ValueError("Undo the current human review before changing this mark.")

        related = "hint-" + hint if action == "propose" and hint else None
        if action in {"propose", "replace"}:
            box, crop = _make_crop(item, digest, bounds, size)
            fingerprint = "\0".join(("manual-region/1", digest, *(str(value) for value in box)))
            new_id = "manual-" + hashlib.sha256(fingerprint.encode("ascii")).hexdigest()[:32]
            if new_id in regions:
                raise ValueError("These exact bounds already exist. Restore the original mark if it was withdrawn.")
            db.execute("INSERT INTO region VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (item.photo_id, new_id, asset_ref, digest, *size, *box, crop))
            if action == "replace":
                related = region_id
                _event(db, item.photo_id, region_id, "withdrawn", operator, related=new_id)
            region_id, event = new_id, "proposed"
        elif action == "withdraw":
            event = "withdrawn"
        else:
            if region["action"] != "withdrawn":
                raise ValueError("Only a withdrawn mark can be restored.")
            event = "restored"
        _event(db, item.photo_id, region_id, event, operator, related=related)
    return region_id


def _event(db, photo_id, region_id, action, operator, *, related=None):
    db.execute("INSERT INTO region_event (photo_id, region_id, action, operator, at, related_region) VALUES (?, ?, ?, ?, ?, ?)",
               (photo_id, region_id, action, operator, datetime.now(UTC).isoformat(), related))
