"""Original-landmark comparison for one explicitly selected local region."""

from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path

from scripts.curator_face_comparisons import _profile, _unit_vector, _vectors
from scripts.rehearsals.archive_album.compare_regions import iou

_TABLE = """CREATE TABLE IF NOT EXISTS original_alignment (
 region TEXT PRIMARY KEY, method TEXT NOT NULL, source TEXT NOT NULL, crop TEXT NOT NULL,
 model TEXT NOT NULL, bounds TEXT NOT NULL, detected TEXT NOT NULL, active_sha TEXT NOT NULL,
 prior BLOB, approval TEXT NOT NULL
)"""
METHOD = "upright-original-five-landmarks/1"


def active_alignment(item, region):
    with _vectors(item.bundle) as db:
        if db and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='original_alignment'").fetchone():
            row = db.execute(
                "SELECT approval, prior IS NOT NULL AS restorable, crop, source FROM original_alignment WHERE region=?",
                (region,),
            ).fetchone()
            return dict(row) if row else None
    return None


def selected_geometry(desk, item, region, expected_crop):
    import cv2
    import numpy as np
    from PIL import Image, ImageOps
    from core.crop_faces import add_padding
    from core.embeddings_io import load_embeddings
    from scripts.curator_regions import _make_crop

    path = desk.original(item, item.primary["asset_ref"])
    if path is None:
        return None
    data = path.read_bytes()
    source = item.primary["sha256"]
    if sha256(data).hexdigest() != source:
        return None
    with Image.open(BytesIO(data)) as original:
        if getattr(original, "n_frames", 1) != 1:
            return None
        upright = ImageOps.exif_transpose(original).convert("RGB")
    width, height = upright.size
    image = cv2.cvtColor(np.asarray(upright), cv2.COLOR_RGB2BGR)
    if region in item.manual_region_ids:
        row = item.manual_regions[region]
        if (
            row["source_sha256"] != source
            or row["source_asset"] != item.primary["asset_ref"]
            or (row["width"], row["height"]) != upright.size
        ):
            return None
        bounds = [row[k] for k in ("x1", "y1", "x2", "y2")]
        _, crop = _make_crop(item, source, [str(k) for k in bounds], upright.size)
    elif region in item.photo.get("face_ids", ()):
        if (item.photo.get("width"), item.photo.get("height")) != upright.size:
            return None
        entries = [
            entry
            for entry in load_embeddings(item.bundle / "data" / "embeddings.npy")
            if entry.get("face_id") == region
        ]
        if len(entries) != 1 or entries[0].get("filename") != Path(item.photo["path"]).name:
            return None
        bounds = entries[0].get("bbox")
        if bounds is None or len(bounds) != 4 or not all(math.isfinite(float(v)) for v in bounds):
            return None
        bounds = list(map(float, bounds))
        if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            return None
        left, top, right, bottom = add_padding(bounds, image.shape)
        if left >= right or top >= bottom:
            return None
        success, buffer = cv2.imencode(".jpg", image[top:bottom, left:right], [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not success:
            return None
        crop = buffer.tobytes()
    else:
        return None
    if sha256(crop).hexdigest() != expected_crop:
        return None
    return image, bounds


def matched_detection(boxes, mark):
    """Require one IoU >= 0.50 and no other detection touching the mark's interior."""
    overlaps = [(idx, iou(list(box[:4]), mark)) for idx, box in enumerate(boxes)]
    hits = [idx for idx, overlap in overlaps if overlap >= 0.5]
    if len(hits) == 1 and all(idx == hits[0] or overlap == 0 for idx, overlap in overlaps):
        return hits[0]
    return None


def score_selected(analyzer, image, mark, still_approved):
    from insightface.app.common import Face

    boxes, landmarks = analyzer.det_model.detect(image, max_num=0, metric="default")
    if not len(boxes):
        if not still_approved():
            return None
        import cv2

        height, width = image.shape[:2]
        dx, dy = int(width * 0.4), int(height * 0.4)
        image = cv2.copyMakeBorder(image, dy, dy, dx, dx, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        boxes, landmarks = analyzer.det_model.detect(image, max_num=0, metric="default")
        if len(boxes):
            # Match and record original coordinates. Recognition consumes the padded image and its landmarks.
            boxes = boxes.copy()
            boxes[:, [0, 2]] -= dx
            boxes[:, [1, 3]] -= dy
    idx = matched_detection(boxes, mark)
    if idx is None or landmarks is None or not still_approved():
        return None
    face = Face(kps=landmarks[idx])
    analyzer.models["recognition"].get(image, face)
    return _unit_vector(face.normed_embedding).tobytes(), list(map(float, boxes[idx, :4]))


def activate(item, region, crop, model, bounds, found, vector, token):
    with _vectors(item.bundle, write=True) as db:
        _profile(db, model)
        db.execute(_TABLE)
        if db.execute("SELECT 1 FROM original_alignment WHERE region=?", (region,)).fetchone():
            return False
        old = db.execute("SELECT crop_sha256,value FROM vector WHERE region=?", (region,)).fetchone()
        if old and old[0] != crop:
            return False
        db.execute(
            "INSERT INTO original_alignment VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                region,
                METHOD,
                item.primary["sha256"],
                crop,
                model,
                json.dumps(bounds),
                json.dumps(found),
                sha256(vector).hexdigest(),
                old[1] if old else None,
                token,
            ),
        )
        db.execute(
            "INSERT INTO vector VALUES (?,?,?) ON CONFLICT(region) DO UPDATE SET value=excluded.value",
            (region, crop, vector),
        )
    return True


def restore(item, region, crop, expected):
    info = active_alignment(item, region)
    if (
        not info
        or not expected
        or info["approval"] != expected
        or info["crop"] != crop
        or info["source"] != item.primary["sha256"]
    ):
        raise ValueError("The source alignment changed. Reopen this region.")
    with _vectors(item.bundle, write=True) as db:
        row = db.execute(
            """SELECT a.prior,a.active_sha,v.value FROM original_alignment a JOIN vector v ON v.region=a.region
            JOIN profile p ON p.model=a.model WHERE a.region=? AND a.approval=? AND a.crop=v.crop_sha256""",
            (region, expected),
        ).fetchone()
        if not row or sha256(row[2]).hexdigest() != row[1]:
            raise ValueError("The saved vector changed. Reopen the scan before undoing.")
        if row[0] is None:
            db.execute("DELETE FROM vector WHERE region=?", (region,))
        else:
            db.execute("UPDATE vector SET value=? WHERE region=?", (row[0], region))
        db.execute("DELETE FROM original_alignment WHERE region=?", (region,))


def prepare_original(desk, item, snap, token, region):
    from core.ingest_inbox import get_face_analyzer
    from scripts.curator_face_comparisons import local_model_profile
    from scripts.curator_scan_vectors import _approved, _compatible, _save, snapshot

    _, crops = snapshot(item)
    crop = crops.get(region)
    geometry = selected_geometry(desk, item, region, crop) if crop else None
    state = "unbound"
    result = None
    if geometry:
        image, bounds = geometry
        model = local_model_profile()
        with _vectors(item.bundle) as db:
            compatible = _compatible(db, model)

        def approved():
            with desk.locked():
                current = desk.find(item.batch_id, item.photo_id)
                return current is not None and snapshot(current)[0] == snap and _approved(current, snap, token)

        if compatible and approved():
            result = score_selected(get_face_analyzer(), image, bounds, approved)
            state = "ambiguous"
        elif not compatible:
            state = "incompatible"
    with desk.locked():
        current = desk.find(item.batch_id, item.photo_id)
        if current is None or not _approved(current, snap, token):
            return
        if snapshot(current)[0] != snap or desk.original(current, current.primary["asset_ref"]) is None:
            state = "changed"
        elif result:
            vector, found = result
            verified = selected_geometry(desk, current, region, crop)
            if verified is None or verified[1] != bounds:
                state = "changed"
            else:
                state = (
                    "original_ready"
                    if activate(current, region, crop, model, bounds, found, vector, token)
                    else "changed"
                )
        _save(current, snap, token, state)
