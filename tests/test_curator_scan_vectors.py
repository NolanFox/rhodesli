from urllib.parse import urlencode

import numpy as np
import pytest

from scripts import curator_scan_vectors as jobs
from scripts.curator_face_comparisons import _vectors, comparison, index_count
from tests.test_curator_face_comparisons import seed
from tests.test_private_curator import HEADERS, session  # noqa: F401


@pytest.fixture
def sample(session, monkeypatch):
    client, desk, csrf = session
    scans = seed(desk, model="")
    item = scans["unknown"]
    launches = []
    monkeypatch.setattr(jobs, "installed", lambda: True)
    monkeypatch.setattr(jobs, "launch_worker", lambda desk, key, args: not launches.append(args))
    form = dict(
        b=item.batch_id,
        p=item.photo_id,
        region=item.regions[1],
        snapshot=jobs.snapshot(item)[0],
        csrf=csrf,
        action="prepare",
        consent="yes",
    )
    return client, desk, scans, launches, form


def run_job(desk, item, scorer):
    rec = jobs.receipt(item)
    jobs.prepare(desk, item.batch_id, item.photo_id, rec["snapshot"], rec["token"], scorer=scorer)


def unit():
    value = np.zeros(512, dtype=np.float32)
    value[0] = 1
    return value


def test_named_scan_requires_permission_current_crops_and_session(sample):
    client, desk, scans, launches, form = sample
    probe = scans["unknown"]
    url = "/face-comparisons?" + urlencode({k: form[k] for k in ("b", "p", "region")})
    assert "Prepare this scan for comparison" in client.get(url).text
    assert not launches and not jobs.receipt(probe)
    post = "/prepare-face-comparisons"
    assert client.post(post, data=form).status_code == 403
    for change in ({"consent": ""}, {"p": scans["other"].photo_id}, {"snapshot": "wrong"}):
        assert client.post(post, data={**form, **change}, headers=HEADERS).status_code == 400
    assert not launches
    assert client.post(post, data=form, headers=HEADERS, follow_redirects=False).status_code == 303
    assert len(launches) == 1 and launches[0][2] == "scripts.curator_scan_vectors"
    assert index_count(probe.bundle) == 0
    run_job(desk, probe, lambda: ("fixture-profile", lambda data: unit()))
    assert jobs.receipt(probe)["state"] == "done"
    assert index_count(probe.bundle) == 1
    assert jobs.coverage(probe, jobs.snapshot(probe)[1]) == jobs.snapshot(probe)[1]
    assert not comparison(desk, probe, probe.regions[1])[1]
    assert client.post(post, data=form, headers=HEADERS, follow_redirects=False).status_code == 303
    assert len(launches) == 1
    assert not jobs.receipt(scans["other"])


@pytest.mark.parametrize("profile", ["different", None])
def test_incompatible_or_unfingerprinted_existing_vectors_are_preserved(sample, profile):
    client, desk, scans, _, form = sample
    item = scans["unknown"]
    with _vectors(item.bundle, write=True) as db:
        if profile:
            db.execute("INSERT INTO profile VALUES (?)", (profile,))
        db.execute("INSERT INTO vector VALUES (?,?,?)", (scans["other"].regions[1], "old", unit().tobytes()))
    client.post("/prepare-face-comparisons", data=form, headers=HEADERS)
    run_job(desk, item, lambda: ("current", lambda _: pytest.fail("must not score")))
    assert jobs.receipt(item)["state"] == "incompatible"
    with _vectors(item.bundle) as db:
        assert [(r[0], r[1]) for r in db.execute("SELECT region,crop_sha256 FROM vector")] == [
            (scans["other"].regions[1], "old")
        ]


def test_cancel_during_scoring_discards_new_vectors_and_preserves_history(sample):
    client, desk, scans, _, form = sample
    item = scans["unknown"]
    post = "/prepare-face-comparisons"
    client.post(post, data=form, headers=HEADERS)

    def stop(_):
        cancel = {**form, "action": "cancel", "request": jobs.receipt(item)["token"]}
        assert client.post(post, data={**cancel, "request": "previous-request"}, headers=HEADERS).status_code == 400
        assert client.post(post, data=cancel, headers=HEADERS, follow_redirects=False).status_code == 303
        return unit()

    run_job(desk, item, lambda: ("fixture", stop))
    assert jobs.receipt(item)["state"] == "cancelled"
    assert index_count(item.bundle) == 0
    assert desk.find(item.batch_id, item.photo_id).head(item.regions[1]) is None


def test_ambiguous_face_and_changed_crop_keep_manual_fallback(sample):
    client, desk, scans, _, form = sample
    item = scans["unknown"]
    post = "/prepare-face-comparisons"
    client.post(post, data=form, headers=HEADERS)
    run_job(desk, item, lambda: ("fixture", lambda _: None))
    assert jobs.receipt(item)["state"] == "done" and index_count(item.bundle) == 0
    url = "/face-comparisons?" + urlencode({k: form[k] for k in ("b", "p", "region")})
    assert "No single face could be isolated" in client.get(url).text
    crop = item.crop(item.regions[1])
    crop.write_bytes(crop.read_bytes() + b"changed")
    assert client.post(post, data=form, headers=HEADERS).status_code == 400
    client.post(post, data={**form, "snapshot": jobs.snapshot(item)[0]}, headers=HEADERS)

    def change(_):
        crop.write_bytes(crop.read_bytes() + b"changed again")
        return unit()

    run_job(desk, item, lambda: ("fixture", change))
    assert jobs.receipt(item)["state"] == "changed" and index_count(item.bundle) == 0


def test_multiple_detections_abstain_before_recognition(monkeypatch):
    from types import SimpleNamespace
    from core import ingest_inbox
    from scripts import curator_face_comparisons
    from tests.test_private_curator import scan

    monkeypatch.setenv("NO_ALBUMENTATIONS_UPDATE", "1")
    pytest.importorskip("insightface.app.common")
    detector = SimpleNamespace(detect=lambda *a, **kw: (np.zeros((2, 5)), np.zeros((2, 5, 2))))
    recognizer = SimpleNamespace(get=lambda *a: pytest.fail("multiple detected sitters must not be embedded"))
    analyzer = SimpleNamespace(det_model=detector, models={"recognition": recognizer})
    monkeypatch.setattr(ingest_inbox, "get_face_analyzer", lambda: analyzer)
    monkeypatch.setattr(curator_face_comparisons, "local_model_profile", lambda: "fixture")
    _, score = jobs._local_scorer()
    assert score(scan("blue")) is None
