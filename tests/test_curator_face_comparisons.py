"""The local desk compares one unknown region with live human-reviewed anchors."""

from io import BytesIO
from urllib.parse import urlencode

import numpy as np
import pytest
from PIL import Image
from starlette.datastructures import UploadFile

from scripts.curator_workspace import CuratorWorkspace
from tests.test_private_curator import HEADERS, scan, session  # noqa: F401


def seed(desk, ref="album-A", *, model="test-model", names=("anchor", "other", "unknown")):
    from hashlib import sha256

    images = [(name + ".png", scan(color)) for name, color in zip(names, ("red", "green", "blue"))]
    vectors = {"anchor": [1, 0], "other": [.8, .6], "unknown": [.98, .2]}
    by_color = dict(zip(("red", "green", "blue"), names))

    def detector(path, **kwargs):
        with Image.open(path) as image:
            color = image.getpixel((0, 0))
        key = by_color[max(zip(color, ("red", "green", "blue")))[1]]
        vector = np.zeros(512, dtype=np.float32)
        vector[:2] = vectors.get(key, [1, 0])
        vector /= np.linalg.norm(vector)
        return [{"filename": path.name, "filepath": str(path), "mu": vector, "sigma_sq": np.ones(512),
                 "det_score": .95, "quality": 20, "bbox": [4, 3, 25, 21]}], 32, 24

    manifest = {"schema": "private-photo-intake/1", "batch_ref": "fixture", "collection_ref": ref,
                "collection": ref, "source": "Fixture album", "custodian": "Fixture", "rights": "Fixture",
                "review_approved_by": "Curator", "approved_at": "2026-12-02T00:00:00+00:00",
                "assets": [{"asset_ref": name[:-4], "path": name, "sha256": sha256(data).hexdigest()}
                           for name, data in images]}
    uploads = [UploadFile(BytesIO(data), filename=name) for name, data in images]
    desk.import_batch(uploads, {}, manifest, detector=detector, comparison_model=model)
    by_name = {i.title[:-4]: i for i in desk.items() if i.collection_ref == ref}
    for key in names[:2]:
        item = by_name[key]
        face, = item.regions[1:]
        desk.review(item, face, "", "human_confirmed", "Test reviewer", "Signed caption on " + key, "fixture:" + key)
    return by_name


def test_compare_rank_dismiss_restore_confirm_and_restart(session):
    from scripts.curator_face_comparisons import comparison

    client, desk, csrf = session
    scans = seed(desk)
    query = scans["unknown"]
    face, = query.regions[1:]
    path = "/face-comparisons?" + urlencode({"b": query.batch_id, "p": query.photo_id, "region": face})
    assert "Compare with confirmed faces" in client.get("/?" + urlencode({"b": query.batch_id, "p": query.photo_id})).text
    cards, scored = comparison(desk, query, face)
    assert scored and [c.reference for c in cards] == ["fixture:anchor", "fixture:other"]
    anchor = cards[0]
    assert 0 < anchor.distance < cards[1].distance
    assert "Signed caption on anchor" in client.get(path).text
    fields = {"csrf": csrf, "b": query.batch_id, "p": query.photo_id, "region": face,
              "reference": anchor.reference, "anchor_b": anchor.item.batch_id, "anchor_p": anchor.item.photo_id,
              "anchor_region": anchor.region, "anchor_revision": anchor.head["revision"], "revision": "",
              "decision_revision": "", "reviewer": "Curator"}
    assert client.post("/face-comparisons", data={**fields, "action": "dismiss"}, headers=HEADERS).status_code == 200
    restarted = CuratorWorkspace(desk.workspace)
    cards, _ = comparison(restarted, query, face)
    assert cards[0].dismissed and not restarted.find(query.batch_id, query.photo_id).head(face)
    assert client.post("/face-comparisons", data={**fields, "action": "confirm", "evidence": "Inscription."}, headers=HEADERS).status_code == 400
    restored = client.post("/face-comparisons", data={**fields, "decision_revision": str(cards[0].decision_revision),
                          "action": "restore"}, headers=HEADERS)
    assert restored.status_code == 200
    fields["decision_revision"] = str(comparison(desk, query, face)[0][0].decision_revision)
    assert client.post("/face-comparisons", data={**fields, "action": "confirm", "evidence": " "}, headers=HEADERS).status_code == 400
    assert client.post("/face-comparisons", data={**fields, "action": "confirm", "evidence": "Independent verso."}, headers=HEADERS).status_code == 200
    reviewed = desk.find(query.batch_id, query.photo_id)
    assert reviewed.head(face)["vault_person_ref"] == anchor.reference
    assert reviewed.head(face)["evidence"] == "Independent verso."
    assert client.post("/face-comparisons", data={**fields, "revision": reviewed.head(face)["revision"],
                          "action": "dismiss"}, headers=HEADERS).status_code == 400
    assert client.post("/face-comparisons", data={**fields, "action": "confirm", "evidence": "Stale."}, headers=HEADERS).status_code == 400
    desk.review(reviewed, face, reviewed.head(face)["revision"], "undo", "Curator", "Mistake")
    assert desk.find(query.batch_id, query.photo_id).head(face)["state"] == "retracted"


def test_other_collections_retracted_anchors_and_manual_only_stay_distinct(session):
    from scripts.curator_face_comparisons import comparison

    client, desk, csrf = session
    scans = seed(desk, model="")
    seed(desk, ref="album-B", names=("outsider", "friend", "unknown"))
    query = scans["unknown"]
    face, = query.regions[1:]
    cards, scored = comparison(desk, query, face)
    assert not scored and {c.reference for c in cards} == {"fixture:anchor", "fixture:other"}
    anchor = next(c for c in cards if c.reference == "fixture:anchor")
    desk.review(anchor.item, anchor.region, anchor.head["revision"], "undo", "Curator", "Caption corrected")
    fields = {"csrf": csrf, "b": query.batch_id, "p": query.photo_id, "region": face,
              "reference": anchor.reference, "anchor_b": anchor.item.batch_id, "anchor_p": anchor.item.photo_id,
              "anchor_region": anchor.region, "anchor_revision": anchor.head["revision"], "reviewer": "Curator",
              "action": "confirm", "evidence": "Old tab."}
    assert client.post("/face-comparisons", data=fields, headers=HEADERS).status_code == 400
    assert [c.reference for c in comparison(desk, query, face)[0]] == ["fixture:other"]


def test_reprints_through_exact_duplicate_hide_connected_anchors_until_undo(session, monkeypatch):
    from dataclasses import replace
    from hashlib import sha256
    from scripts.curator_face_comparisons import comparison
    from scripts.curator_regions import update_regions
    from scripts.curator_similar import record, reviews

    _, desk, _ = session
    scans = seed(desk)
    probe, anchor, other = (scans[name] for name in ("unknown", "anchor", "other"))
    region, = probe.regions[1:]
    # A second intake reproduces the probe's exact bytes plus a differently encoded print.
    images = {"duplicate.png": scan("blue"), "bridge.png": scan("orange")}
    manifest = {"schema": "private-photo-intake/1", "batch_ref": "reprints", "collection_ref": probe.collection_ref,
                "collection": probe.collection, "source": "Fixture copies", "custodian": "Fixture", "rights": "Fixture",
                "review_approved_by": "Curator", "approved_at": "2026-12-02T00:00:00+00:00",
                "assets": [{"asset_ref": name, "path": name, "sha256": sha256(data).hexdigest()}
                           for name, data in images.items()]}
    desk.import_batch([UploadFile(BytesIO(data), filename=name) for name, data in images.items()], {}, manifest)
    items = {i.title: i for i in desk.items()}
    duplicate, bridge = (items[name] for name in images)
    assert duplicate.key != probe.key and duplicate.primary["sha256"] == probe.primary["sha256"]
    marked = update_regions(duplicate, asset_ref=duplicate.primary["asset_ref"], digest=duplicate.primary["sha256"],
                            revision="0", action="propose", operator="Curator", bounds=["3", "4", "21", "18"], size=(32, 24))
    duplicate = desk.find(duplicate.batch_id, duplicate.photo_id)
    # The same sitter also has an independent confirmed source. This copy supplies
    # no independent anchor, but it must not rule out that person on the probe.
    desk.review(duplicate, marked, "", "human_confirmed", "Curator", "Caption on the exact copy.", "fixture:other")

    def refs():
        reopened = CuratorWorkspace(desk.workspace)
        current = reopened.find(probe.batch_id, probe.photo_id)
        return {c.reference for c in comparison(reopened, current, region)[0]}

    def review_pair(a, b, action):
        head = reviews(desk, a, [b]).get(b.key)
        return record(desk, a, b, action=action, expected=head["revision"] if head else None,
                      reviewer="Reprint reviewer", manually_selected=True)

    # An identical pair of hashes reviewed in another collection cannot join this collection's captures.
    foreign = seed(desk, ref="foreign")
    review_pair(foreign["unknown"], foreign["other"], "same_scan")
    assert refs() == {"fixture:anchor", "fixture:other"}
    review_pair(duplicate, bridge, "same_scan")
    review_pair(bridge, anchor, "same_scan")
    assert refs() == {"fixture:other"}
    # The old decision is bound to the original source reference as well as the item key and bytes.
    current_items = desk.items()
    changed = replace(bridge, assets=[{**bridge.primary, "asset_ref": "different-source"}])
    with monkeypatch.context() as edit:
        edit.setattr(CuratorWorkspace, "items", lambda self: [changed if i.key == bridge.key else i for i in current_items])
        assert refs() == {"fixture:anchor", "fixture:other"}
    review_pair(bridge, anchor, "distinct")
    assert refs() == {"fixture:anchor", "fixture:other"}
    review_pair(bridge, anchor, "undo")
    assert refs() == {"fixture:other"}
    review_pair(duplicate, bridge, "undo")
    assert refs() == {"fixture:anchor", "fixture:other"}
    assert desk.find(other.batch_id, other.photo_id).head(other.regions[1])["state"] == "human_confirmed"


def test_replay_indexes_existing_regions_without_overwriting_reviews(session, tmp_path):
    from scripts.curator_face_comparisons import comparison, index_count
    from scripts.curator_regions import update_regions

    _, desk, _ = session
    scans = seed(desk, model="")
    probe = scans["unknown"]
    marked = update_regions(probe, asset_ref=probe.primary["asset_ref"], digest=probe.primary["sha256"],
                            revision="0", action="propose", operator="Curator", bounds=["3", "4", "21", "18"], size=(32, 24))
    # Preserve the real previously confirmed region history and frozen original index.
    anchor = desk.find(scans["anchor"].batch_id, scans["anchor"].photo_id)
    baseline = anchor.head(anchor.regions[1])
    frozen = (probe.bundle / "data" / "embeddings.npy").read_bytes()
    source = tmp_path / "approved-fixture"
    source.mkdir()
    manifest = source / "intake.json"
    manifest.write_bytes((probe.bundle / "intake.json").read_bytes())
    for entry in scans.values():
        (source / entry.title).write_bytes(desk.original(entry, entry.primary["asset_ref"]).read_bytes())
    calls = []

    def detector(path, **kwargs):
        calls.append(path.name)
        unit = np.zeros(512, dtype=np.float32)
        unit[0] = 1.
        # Explicitly return no face on the manual probe crop on the first replay.
        with Image.open(path) as image:
            abstain = image.size == (18, 14) and len(calls) <= 4
        return [] if abstain else [{"mu": unit}], 32, 24

    _, created = desk.import_manifest(manifest, detector=detector, comparison_model="test-model")
    assert not created and len(calls) == 4 and index_count(probe.bundle) == 3
    probe = desk.find(probe.batch_id, probe.photo_id)
    assert not comparison(desk, probe, marked)[1]
    desk.import_manifest(manifest, detector=detector, comparison_model="test-model")
    assert len(calls) == 5 and index_count(probe.bundle) == 4
    assert comparison(desk, probe, marked)[1]
    desk.import_manifest(manifest, detector=detector, comparison_model="test-model")
    assert len(calls) == 5
    assert desk.find(anchor.batch_id, anchor.photo_id).head(anchor.regions[1]) == baseline
    assert (probe.bundle / "data" / "embeddings.npy").read_bytes() == frozen
    with pytest.raises(ValueError, match="different local model"):
        desk.import_manifest(manifest, detector=detector, comparison_model="other-model")
    # A replacement crop at the same path cannot masquerade as its old embedding.
    probe.crop(probe.regions[1]).write_bytes(scan("orange", "JPEG"))
    assert not comparison(desk, probe, probe.regions[1])[1]
    with pytest.raises(ValueError, match="crop changed"):
        desk.import_manifest(manifest, detector=detector, comparison_model="test-model")


def test_other_reference_photos_follow_current_evidence_and_copy_groups(session):
    from bs4 import BeautifulSoup
    from scripts.curator_face_comparisons import comparison
    from scripts.curator_similar import record

    client, desk, _ = session
    scans = seed(desk)
    anchor, other, query = (scans[name] for name in ("anchor", "other", "unknown"))
    other = desk.find(other.batch_id, other.photo_id)
    first = "fixture:anchor"
    region = other.regions[1]
    desk.review(other, region, other.head(region)["revision"], "human_confirmed", "Album reader",
                "A second signed photograph.", first)
    query_region = query.regions[1]
    path = "/face-comparisons?" + urlencode({"b": query.batch_id, "p": query.photo_id, "region": query_region})
    (card,), _ = comparison(desk, query, query_region)
    assert card.reference == first and card.item.key == anchor.key and card.count == 2
    assert [c.item.key for c in card.other_photos] == [other.key]
    doc = BeautifulSoup(client.get(path).text, "html.parser")
    details = doc.select_one(".face-candidate details")
    assert "A second signed photograph." in details.get_text()
    assert "Only one person has a scored reference for this region." in doc.get_text()
    form = {n["name"]: n["value"] for n in doc.select(".face-candidate input[name]")}
    assert form["other_sources"] == card.other_sources_token
    record(desk, anchor, other, action="same_scan", expected=None, reviewer="Print curator", manually_selected=True)
    assert client.post("/face-comparisons", data={**form, "action": "confirm", "evidence": "Earlier note."},
                       headers=HEADERS).status_code == 400
    card, = comparison(CuratorWorkspace(desk.workspace), query, query_region)[0]
    assert card.item.key == anchor.key and not card.other_photos and card.count == 2
    folded = BeautifulSoup(client.get(path).text, "html.parser")
    assert "2 confirmed regions · 1 source group after grouping known copies" in folded.get_text()
    copy_record = folded.select_one(".face-candidate details")
    assert "1 more source record" in copy_record.get_text()
    assert "A second signed photograph." in copy_record.get_text()
    assert not desk.find(query.batch_id, query.photo_id).head(query_region)


def test_vectors_without_a_model_remain_manual_and_cannot_be_rebranded(session):
    from scripts.curator_face_comparisons import _profile, _vectors, comparison

    _, desk, _ = session
    scans = seed(desk)
    item = scans["unknown"]
    with _vectors(item.bundle, write=True) as db:
        db.execute("DELETE FROM profile")
    cards, scored = comparison(desk, item, item.regions[1])
    assert len(cards) == 2 and not scored
    with _vectors(item.bundle, write=True) as db:
        with pytest.raises(ValueError, match="without a model profile"):
            _profile(db, "replacement")
        assert db.execute("SELECT count(*) FROM vector").fetchone()[0] == 3


def test_previous_dismissal_migrates_with_its_history_and_new_source_note(session):
    import sqlite3
    from bs4 import BeautifulSoup
    from scripts.curator_face_comparisons import comparison

    client, desk, _ = session
    items = seed(desk)
    query = items["unknown"]
    region = query.regions[1]
    path = "/face-comparisons?" + urlencode({"b": query.batch_id, "p": query.photo_id, "region": region})
    with sqlite3.connect(query.bundle / "face-comparisons.sqlite3") as db:
        db.execute("CREATE TABLE comparison_event (revision INTEGER PRIMARY KEY, photo TEXT, region TEXT, "
                   "reference TEXT, dismissed INTEGER, reviewer TEXT, at TEXT)")
        db.execute("PRAGMA user_version=1")
        db.execute("INSERT INTO comparison_event VALUES (1,?,?,?,1,'First reader','2026-12-01')",
                   (query.photo_id, region, "fixture:anchor"))

    def post(mode, action, note=""):
        doc = BeautifulSoup(client.get(path + "&mode=" + mode).text, "html.parser")
        card = next(c for c in doc.select(".face-candidate") if c.h2.get_text() == "fixture:anchor")
        fields = {n["name"]: n["value"] for n in card.select("form input[name]")}
        return client.post("/face-comparisons", data={**fields, "action": action, "evidence": note}, headers=HEADERS)

    assert "Ruled out by First reader" in client.get(path + "&mode=dismissed").text
    assert post("dismissed", "restore").is_success
    note = "The catalog identifies the two portraits as different siblings."
    assert post("all", "dismiss", note).is_success
    assert note in client.get(path + "&mode=dismissed").text
    assert post("dismissed", "restore").is_success
    reopened = CuratorWorkspace(desk.workspace)
    card = next(c for c in comparison(reopened, query, region)[0] if c.reference == "fixture:anchor")
    assert not card.dismissed
    assert [(e["dismissed"], e["note"]) for e in card.review_history] == [(1, ""), (0, ""), (1, note), (0, "")]
    assert note in client.get(path + "&mode=all").text
    assert not reopened.find(query.batch_id, query.photo_id).head(region)
