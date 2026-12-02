"""Prepare optional face rectangles for one approved scan. Only the offline CLI runs inference."""

import argparse
import hashlib
import math
from pathlib import Path

from scripts.curator_evidence import local_database


_SCHEMA = """
CREATE TABLE IF NOT EXISTS run (
    photo TEXT NOT NULL, digest TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
    model_sha256 TEXT NOT NULL, PRIMARY KEY (photo, digest)
);
CREATE TABLE IF NOT EXISTS hint (
    photo TEXT NOT NULL, digest TEXT NOT NULL, id TEXT NOT NULL, method TEXT NOT NULL,
    x1 INTEGER NOT NULL, y1 INTEGER NOT NULL, x2 INTEGER NOT NULL, y2 INTEGER NOT NULL,
    PRIMARY KEY (photo, digest, id), FOREIGN KEY (photo, digest) REFERENCES run(photo, digest)
);
CREATE TABLE IF NOT EXISTS hint_review (
    revision INTEGER PRIMARY KEY, photo TEXT NOT NULL, digest TEXT NOT NULL, id TEXT NOT NULL,
    hidden INTEGER NOT NULL, reviewer TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (photo, digest, id) REFERENCES hint(photo, digest, id)
);
"""
_FIELDS = ("x1", "y1", "x2", "y2")


def _db(item, write=False):
    return local_database(item.bundle, "region-hints.sqlite3", _SCHEMA, {}, write=write, version=1)


def completed_size(item, asset):
    with _db(item) as db:
        row = (
            db.execute(
                "SELECT width, height FROM run WHERE photo=? AND digest=?", (item.photo_id, asset["sha256"])
            ).fetchone()
            if db is not None
            else None
        )
        return tuple(row) if row else None


def bounds_id(digest, coords):
    return hashlib.sha256("|".join((digest, *map(str, coords))).encode()).hexdigest()[:24]


def prepared(item, asset, size):
    """Return None until prepared; exclude existing human geometry, including withdrawn marks."""
    key = item.photo_id, asset["sha256"]
    with _db(item) as db:
        if (
            db is None
            or not db.execute(
                "SELECT 1 FROM run WHERE photo=? AND digest=? AND width=? AND height=?", (*key, *size)
            ).fetchone()
        ):
            return None
        used = {tuple(r[k] for k in _FIELDS) for r in item.manual_regions.values() if r["source_sha256"] == key[1]}
        from scripts.curator_regions import used_hints

        from scripts.rehearsals.archive_album.compare_regions import OVERLAP, iou

        handled = used_hints(item.bundle, item.photo_id)
        rows = db.execute(
            """
            SELECT h.*, COALESCE((SELECT hidden FROM hint_review r WHERE r.photo=h.photo AND r.digest=h.digest
                   AND r.id=h.id ORDER BY revision DESC LIMIT 1),0) AS hidden,
                   COALESCE((SELECT MAX(revision) FROM hint_review r WHERE r.photo=h.photo AND r.digest=h.digest AND r.id=h.id),0) AS revision
              FROM hint h WHERE photo=? AND digest=? ORDER BY y1,x1,id
        """,
            key,
        )
        return [
            dict(r)
            for r in rows
            if r["id"] not in handled
            and all(iou(tuple(r[k] for k in _FIELDS), previous) < OVERLAP for previous in used)
        ]


def set_visibility(item, asset, size, hint, *, hide, reviewer, revision):
    from scripts.curator_workspace import label

    reviewer = label(reviewer, "Curator", required=True, limit=150)
    row = next((h for h in prepared(item, asset, size) or [] if h["id"] == hint), None)
    if row is None or str(row["revision"]) != revision or bool(row["hidden"]) == hide:
        raise ValueError("This suggestion has changed. Reload the scan before reviewing.")
    with _db(item, write=True) as db:
        db.execute(
            "INSERT INTO hint_review(photo,digest,id,hidden,reviewer) VALUES (?,?,?,?,?)",
            (item.photo_id, asset["sha256"], hint, int(hide), reviewer),
        )


def prepare(desk, item, asset, weights):
    from io import BytesIO
    import cv2
    import numpy as np
    from PIL import Image, ImageOps
    from scripts.rehearsals.archive_album.compare_scrfd import load_detector, scan
    from scripts.curator_regions import source_asset

    source_asset(item, asset["asset_ref"])
    path = desk.original(item, asset["asset_ref"])
    if path is None:
        raise ValueError("The original does not match the approved intake checksum.")
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != asset["sha256"]:
        raise ValueError("The selected original changed.")
    with Image.open(BytesIO(data)) as image:
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Choose a single-frame original for region suggestions.")
        displayed = ImageOps.exif_transpose(image).convert("RGB")
    width, height = displayed.size
    weight_sha = hashlib.sha256(weights.read_bytes()).hexdigest()
    detector = load_detector(weights)
    result = scan(detector, cv2.cvtColor(np.asarray(displayed), cv2.COLOR_RGB2BGR))
    # Imported detector regions already have a review lane. Keep only supplemental
    # tile boxes in that case. Inventory-only imports need the whole-image boxes too.
    sources = [("Tile", result["tile_additions"])]
    if not item.photo.get("face_ids"):
        sources.insert(0, ("Whole scan", result["baseline"]))
    key = item.photo_id, digest
    rows = {}
    for method, proposals in sources:
        for proposal in proposals:
            x1, y1, x2, y2 = proposal["bounds"]
            coords = (
                max(0, math.floor(x1)),
                max(0, math.floor(y1)),
                min(width, math.ceil(x2)),
                min(height, math.ceil(y2)),
            )
            if coords[0] < coords[2] and coords[1] < coords[3]:
                ident = bounds_id(digest, coords)
                rows.setdefault(ident, (*key, ident, method, *coords))
    with desk.locked(), _db(item, write=True) as db:
        prior = db.execute("SELECT model_sha256,width,height FROM run WHERE photo=? AND digest=?", key).fetchone()
        if prior is not None and tuple(prior) != (weight_sha, width, height):
            raise ValueError("This scan already has a pass with different weights or geometry.")
        db.execute("INSERT OR IGNORE INTO run VALUES (?,?,?,?,?)", (*key, width, height, weight_sha))
        db.executemany("INSERT OR IGNORE INTO hint VALUES (?,?,?,?,?,?,?,?)", rows.values())
    return len(rows)


def main():
    from scripts.curator_workspace import CuratorWorkspace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--photo", required=True)
    parser.add_argument("--asset", required=True)
    parser.add_argument("--expected-sha256", help="Require this original digest before starting the pass.")
    parser.add_argument(
        "--timeout",
        type=int,
        default=0,
        help="Stop the offline process after this many seconds (0 leaves it unlimited).",
    )
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.timeout <= 86400:
        parser.error("Choose a timeout between 0 and 86400 seconds.")
    if args.execute and args.timeout:
        import signal

        signal.alarm(args.timeout)
    if not args.workspace.is_dir():
        parser.error("Choose an existing private desk.")
    desk = CuratorWorkspace(args.workspace)
    item = desk.find(args.batch, args.photo)
    if item is None:
        parser.error("This scan is unavailable.")
    from scripts.curator_regions import source_asset

    try:
        asset = source_asset(item, args.asset)
        if args.expected_sha256 is not None and args.expected_sha256 != asset["sha256"]:
            parser.error("The requested original no longer matches its intake digest.")
        if args.execute:
            weights = Path.home() / ".insightface/models/buffalo_l/det_10g.onnx"
            count = prepare(desk, item, asset, weights)
            print(f"Prepared {count} rectangles. Reopen Mark a person to review them.")
        else:
            print("One scan selected. Add --execute to prepare local face rectangles.")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
