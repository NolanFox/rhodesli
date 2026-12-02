from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image
from starlette.datastructures import UploadFile

from scripts import curator_scan_vectors as jobs
from scripts import curator_source_alignment as alignment
from scripts.curator_face_comparisons import _vectors
from scripts.curator_regions import update_regions
from tests.test_curator_face_comparisons import seed
from tests.test_private_curator import HEADERS, session  # noqa: F401


def test_one_original_detection_and_only_selected_unambiguous_face(monkeypatch):
    monkeypatch.setenv("NO_ALBUMENTATIONS_UPDATE", "1")
    pytest.importorskip("insightface.app.common")
    calls = []
    distant = [70, 70, 90, 90, 0.8]
    selected = [10, 10, 30, 30, 0.9]
    boxes = [distant, selected]

    def detect(img, **kwargs):
        calls.append("detect")
        return np.asarray(boxes), np.array([np.full((5, 2), i, dtype=float) for i in range(len(boxes))])

    def get(img, face):
        calls.append(("recognize", int(face.kps[0, 0])))
        face.embedding = np.ones(512, dtype=np.float32)

    analyzer = SimpleNamespace(
        det_model=SimpleNamespace(detect=detect), models={"recognition": SimpleNamespace(get=get)}
    )
    image = np.zeros((100, 100, 3), dtype=np.uint8)
    mark = selected[:4]
    vector, detected = alignment.score_selected(analyzer, image, mark, lambda: True)
    assert calls == ["detect", ("recognize", 1)] and len(vector) == 2048 and detected == mark
    # Includes a small second face whose centre overlaps but whose IoU alone
    # would not have qualified. A true group rectangle also abstains.
    for candidates, box, approve in (
        ([selected, [24, 20, 28, 26, 0.8]], mark, True),
        ([selected, selected], mark, True),
        ([selected, distant], [0, 0, 100, 100], True),
        ([distant], mark, True),
        ([selected], mark, False),
    ):
        calls.clear()
        boxes[:] = candidates
        assert alignment.score_selected(analyzer, image, box, lambda: approve) is None
        assert calls == ["detect"]


def test_verified_manual_geometry_uses_display_orientation_and_rejects_changed_source(session):
    _, desk, _ = session
    original = Image.new("RGB", (40, 70), "orange")
    exif = Image.Exif()
    exif[274] = 6
    stream = BytesIO()
    original.save(stream, format="JPEG", exif=exif)
    data = stream.getvalue()
    title = "upright.jpg"
    manifest = {
        "schema": "private-photo-intake/1",
        "batch_ref": "rotated",
        "collection_ref": "practice",
        "collection": "Practice",
        "source": "Generated fixture",
        "custodian": "Fixture",
        "rights": "Generated",
        "review_approved_by": "Fixture",
        "approved_at": "2026-12-02T00:00:00Z",
        "assets": [{"asset_ref": "one", "path": title, "sha256": sha256(data).hexdigest()}],
    }
    desk.import_batch([UploadFile(BytesIO(data), filename=title)], {}, manifest)
    (item,) = desk.items()
    region = update_regions(
        item,
        asset_ref="one",
        digest=item.primary["sha256"],
        revision="0",
        action="propose",
        operator="fixture",
        bounds=["45", "2", "63", "25"],
        size=(70, 40),
    )
    item = desk.find(item.batch_id, item.photo_id)
    crop = jobs.snapshot(item)[1][region]
    image, box = alignment.selected_geometry(desk, item, region, crop)
    assert image.shape[:2] == (40, 70) and box == [45, 2, 63, 25]
    assert alignment.selected_geometry(desk, item, region, "unrelated crop") is None
    path = desk.original(item, "one")
    path.write_bytes(data + b"changed")
    assert alignment.selected_geometry(desk, item, region, crop) is None


def test_original_opt_in_and_undo_guard_preserve_existing_vector_and_human_history(session, monkeypatch):
    client, desk, csrf = session
    item = seed(desk)["anchor"]
    region = item.regions[1]
    snap, crops = jobs.snapshot(item)
    monkeypatch.setattr(jobs, "installed", lambda: True)
    monkeypatch.setattr(jobs, "launch_worker", lambda *args: True)
    history = desk.find(item.batch_id, item.photo_id).history
    form = {
        "csrf": csrf,
        "b": item.batch_id,
        "p": item.photo_id,
        "region": region,
        "snapshot": snap,
        "action": "original",
        "consent": "yes",
    }
    endpoint = "/prepare-face-comparisons"
    assert client.post(endpoint, data=form, headers=HEADERS).status_code == 400
    assert not jobs.receipt(item)
    assert (
        client.post(
            endpoint, data={**form, "original_consent": "yes"}, headers=HEADERS, follow_redirects=False
        ).status_code
        == 303
    )
    approval = jobs.receipt(item)["token"]
    assert approval.split("/")[:2] == ["original", region]
    with _vectors(item.bundle) as db:
        before = dict(db.execute("SELECT region,value FROM vector"))
    original = np.zeros(512, dtype="<f4")
    original[3] = 1
    assert alignment.activate(
        item, region, crops[region], "test-model", [4, 4, 26, 22], [5, 5, 26, 23], original.tobytes(), approval
    )
    undo = {**form, "action": "undo_original", "approval": approval}
    assert client.post(endpoint, data={**undo, "approval": "previous"}, headers=HEADERS).status_code == 400
    assert client.post(endpoint, data=undo, headers=HEADERS, follow_redirects=False).status_code == 303
    assert not alignment.active_alignment(item, region)
    assert jobs.receipt(item)["state"] == "restored"
    with _vectors(item.bundle) as db:
        assert dict(db.execute("SELECT region,value FROM vector")) == before
    assert desk.find(item.batch_id, item.photo_id).history == history


def test_original_changes_during_worker_preserves_prior_comparison(session, monkeypatch):
    from scripts import curator_face_comparisons
    from core import ingest_inbox

    _, desk, _ = session
    item = seed(desk)["anchor"]
    region = item.regions[1]
    crop = jobs.snapshot(item)[1][region]
    path = desk.original(item, item.primary["asset_ref"])
    token = f"original/{region}/fixture"
    snap = jobs.snapshot(item)[0]
    jobs._save(item, snap, token, "running")
    monkeypatch.setattr(curator_face_comparisons, "local_model_profile", lambda: "test-model")
    monkeypatch.setattr(ingest_inbox, "get_face_analyzer", lambda: object())

    def changed_during_scoring(analyzer, image, mark, approved):
        assert approved()
        path.write_bytes(path.read_bytes() + b"changed after detection")
        return bytes(2048), mark

    monkeypatch.setattr(alignment, "score_selected", changed_during_scoring)
    with _vectors(item.bundle) as db:
        before = dict(db.execute("SELECT region,value FROM vector"))
    assert alignment.selected_geometry(desk, item, region, crop) is not None
    alignment.prepare_original(desk, item, snap, token, region)
    assert jobs.receipt(item)["state"] == "changed"
    assert not alignment.active_alignment(item, region)
    with _vectors(item.bundle) as db:
        assert dict(db.execute("SELECT region,value FROM vector")) == before


@pytest.mark.parametrize("approval,expected", [
    ([True, True], "ready"),
    ([False], "stopped_before_retry"),
    ([True, False], "stopped_before_recognition"),
])
def test_empty_original_retries_in_padded_coordinates_only_while_approved(approval, expected, monkeypatch):
    monkeypatch.setenv("NO_ALBUMENTATIONS_UPDATE", "1")
    pytest.importorskip("insightface.app.common")
    raw = np.zeros((80, 50, 3), dtype=np.uint8)
    mark = [2, 4, 23, 43]
    padded_box = np.asarray([[22, 36, 43, 75, .98]], dtype=np.float32)
    padded_landmarks = np.asarray([[[27, 48], [37, 48], [33, 55], [29, 64], [37, 65]]], dtype=np.float32)
    calls = []

    def detect(image, **_):
        calls.append(("detect", image.shape[:2]))
        if image is raw:
            return np.empty((0, 5), np.float32), None
        assert np.all(image[:32] == 128) and np.array_equal(image[32:112, 20:70], raw)
        return padded_box.copy(), padded_landmarks.copy()

    def get(image, face):
        calls.append(("recognize", image.shape[:2]))
        assert np.array_equal(face.kps, padded_landmarks[0])
        face.embedding = np.ones(512, dtype=np.float32)

    analyzer = SimpleNamespace(det_model=SimpleNamespace(detect=detect), models={"recognition": SimpleNamespace(get=get)})
    choices = iter(approval)
    result = alignment.score_selected(analyzer, raw, mark, lambda: next(choices))
    if expected == "ready":
        vector, detected = result
        assert detected == mark and len(vector) == 2048
        assert calls == [("detect", (80, 50)), ("detect", (144, 90)), ("recognize", (144, 90))]
    else:
        assert result is None
        assert calls == ([("detect", (80, 50))] if expected == "stopped_before_retry"
                         else [("detect", (80, 50)), ("detect", (144, 90))])
