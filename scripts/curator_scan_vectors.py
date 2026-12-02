"""Prepare local comparison data for the current crops of one explicitly approved scan."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import sys
from uuid import uuid4

from scripts.curator_evidence import local_database
from scripts.curator_face_comparisons import _crop, _profile, _unit_vector, _vectors
from scripts.curator_hint_jobs import detector_installed, launch_worker, worker_status

_SCHEMA = """CREATE TABLE IF NOT EXISTS request (
    photo TEXT PRIMARY KEY, snapshot TEXT NOT NULL, token TEXT NOT NULL, state TEXT NOT NULL
);"""


def installed():
    return detector_installed() and (Path.home() / ".insightface/models/buffalo_l/w600k_r50.onnx").is_file()


def snapshot(item):
    if item.is_companion:
        raise ValueError("Choose the front of a scan with a current person region.")
    crops = {}
    for region in item.regions[1:]:
        content = _crop(item, region)
        crops[region] = sha256(content).hexdigest() if content else None
    scope = [item.key, item.collection_ref, item.primary["sha256"], sorted(crops.items())]
    if item.manual_region_ids:
        scope.append([(region, item.manual_regions[region]["revision"]) for region in sorted(item.manual_region_ids)])
    return sha256(json.dumps(scope).encode()).hexdigest(), crops


def coverage(item, crops):
    saved = {}
    with _vectors(item.bundle) as db:
        if db is not None:
            for region in crops:
                row = db.execute("SELECT crop_sha256 FROM vector WHERE region=?", (region,)).fetchone()
                if row:
                    saved[region] = row[0]
    return saved


def _db(item, write=False):
    return local_database(item.bundle, "scan-comparison-requests.sqlite3", _SCHEMA, {}, write=write, version=1)


def receipt(item):
    with _db(item) as db:
        row = db.execute("SELECT * FROM request WHERE photo=?", (item.photo_id,)).fetchone() if db else None
        return dict(row) if row else {}


def _save(item, snap, token, state):
    with _db(item, write=True) as db:
        db.execute("INSERT OR REPLACE INTO request VALUES (?, ?, ?, ?)", (item.photo_id, snap, token, state))


def _key(item):
    return sha256(("face-comparison\0" + item.key + "\0" + item.primary["sha256"]).encode()).hexdigest().encode()


def scan_state(item):
    snap, crops = snapshot(item)
    saved = coverage(item, crops)
    ready = sum(digest is not None and saved.get(r) == digest for r, digest in crops.items())
    pending = sum(digest is not None and r not in saved for r, digest in crops.items())
    rec = receipt(item)
    state = rec.get("state") if rec.get("snapshot") == snap else None
    slot = worker_status(item.bundle.parents[2], _key(item))
    if state == "running" and slot != "running":
        state = "interrupted"
    return dict(
        snapshot=snap, ready=ready, total=len(crops), pending=pending, state=state, slot=slot, token=rec.get("token")
    )


def request_locked(desk, item, expected, *, consent=False, cancel=None, original_region=None):
    snap, crops = snapshot(item)
    if snap != expected:
        raise ValueError("The source or its marked crops changed. Reopen this scan before approving comparison.")
    rec = receipt(item)
    if cancel is not None:
        if not cancel or rec.get("token") != cancel or rec.get("state") != "running" or rec.get("snapshot") != snap:
            raise ValueError("The preparation has already changed. Reopen this scan.")
        _save(item, snap, cancel, "cancelled")
        return
    if not consent or not installed():
        raise ValueError(
            "Local preparation needs explicit permission for this scan and the installed comparison models."
        )
    saved = coverage(item, crops)
    token = uuid4().hex
    if original_region is not None:
        from scripts.curator_source_alignment import active_alignment

        if not crops.get(original_region) or (
            original_region in saved and saved[original_region] != crops[original_region]
        ):
            raise ValueError("The selected mark or its saved crop changed. Reopen this region.")
        if active_alignment(item, original_region):
            return
        # The persisted approval fixes one mark. Region IDs cannot contain a slash.
        token = f"original/{original_region}/{token}"
    elif (rec.get("snapshot") == snap and rec.get("state") == "done") or not any(
        digest and r not in saved for r, digest in crops.items()
    ):
        return
    args = [
        sys.executable,
        "-m",
        "scripts.curator_scan_vectors",
        "--workspace",
        str(desk.workspace),
        "--batch",
        item.batch_id,
        "--photo",
        item.photo_id,
        "--snapshot",
        snap,
        "--request",
        token,
        "--execute",
    ]
    if launch_worker(desk, _key(item), args):
        # The detached child takes the desk lock before reading this approval.
        _save(item, snap, token, "running")


def _approved(item, snap, token):
    return receipt(item) == {"photo": item.photo_id, "snapshot": snap, "token": token, "state": "running"}


def _local_scorer():
    """Use only the same installed detector, alignment and recognizer as the intake."""
    import cv2
    import numpy as np
    from insightface.app.common import Face
    from core.ingest_inbox import get_face_analyzer
    from scripts.curator_face_comparisons import local_model_profile

    analyzer = get_face_analyzer()

    def vector(data):
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return None
        boxes, landmarks = analyzer.det_model.detect(image, max_num=0, metric="default")
        if not len(boxes):
            h, w = image.shape[:2]
            dx, dy = int(w * 0.4), int(h * 0.4)
            image = cv2.copyMakeBorder(image, dy, dy, dx, dx, cv2.BORDER_CONSTANT, value=(128, 128, 128))
            boxes, landmarks = analyzer.det_model.detect(image, max_num=0, metric="default")
        if len(boxes) != 1 or landmarks is None:
            return None
        face = Face(kps=landmarks[0])
        analyzer.models["recognition"].get(image, face)
        return face.normed_embedding

    return local_model_profile(), vector


def _compatible(db, model):
    if db is None:
        return True
    profile = db.execute("SELECT model FROM profile").fetchone()
    if profile:
        return profile[0] == model
    # A legacy row without a fingerprint must never inherit today's model.
    return db.execute("SELECT 1 FROM vector LIMIT 1").fetchone() is None


def prepare(desk, batch, photo, snap, token, scorer=_local_scorer):
    with desk.locked():
        item = desk.find(batch, photo)
        if item is None or not _approved(item, snap, token):
            return
        current, crops = snapshot(item)
        if current != snap or desk.original(item, item.primary["asset_ref"]) is None:
            _save(item, snap, token, "changed")
            return
        saved = coverage(item, crops)
    if token.startswith("original/"):
        from scripts.curator_source_alignment import prepare_original

        prepare_original(desk, item, snap, token, token.split("/")[1])
        return
    model, score = scorer()
    with _vectors(item.bundle) as db:
        incompatible = not _compatible(db, model)
    additions = {}
    if not incompatible:
        for region, digest in crops.items():
            if not digest or region in saved:
                continue
            if not _approved(item, snap, token):
                return
            data = _crop(item, region)
            if data and sha256(data).hexdigest() == digest and (vector := score(data)) is not None:
                additions[region] = (digest, _unit_vector(vector).tobytes())
    with desk.locked():
        item = desk.find(batch, photo)
        if item is None or not _approved(item, snap, token):
            return
        if snapshot(item)[0] != snap or desk.original(item, item.primary["asset_ref"]) is None:
            _save(item, snap, token, "changed")
            return
        if incompatible:
            _save(item, snap, token, "incompatible")
            return
        if additions:
            with _vectors(item.bundle, write=True) as db:
                if not _compatible(db, model):
                    _save(item, snap, token, "incompatible")
                    return
                _profile(db, model)
                db.executemany(
                    "INSERT INTO vector VALUES (?, ?, ?) ON CONFLICT(region) DO NOTHING",
                    [(r, digest, value) for r, (digest, value) in additions.items()],
                )
        _save(item, snap, token, "done")


def main():
    from scripts.curator_workspace import CuratorWorkspace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    for field in ("batch", "photo", "snapshot", "request"):
        parser.add_argument("--" + field, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        return

    # Third-party import/version checks and model download paths must stay offline.
    def local_only(event, _args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise PermissionError("The local comparison worker has no network access.")

    sys.addaudithook(local_only)
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    signal.alarm(300)
    desk = CuratorWorkspace(args.workspace)
    if not installed():
        return
    prepare(desk, args.batch, args.photo, args.snapshot, args.request)


if __name__ == "__main__":
    main()
