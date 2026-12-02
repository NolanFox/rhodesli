"""Exercise consent, corrections, packet validation and withdrawal for linked source dossiers."""

from copy import deepcopy
from io import BytesIO
import json
from zipfile import ZipFile

import pytest
import yaml

from scripts import curator_exchange as exchange
from scripts.curator_handoff import receive
from scripts.curator_handoff_preview import prepare
from scripts.curator_handoff_scans import validated_rows
from tests.test_curator_evidence_exchange import _HEADERS, _approval, _values, archive  # noqa: F401


def test_private_scan_links_require_both_approvals_and_retire_on_correction(archive, tmp_path):
    app, operator, items = archive
    first, second = items["station.jpg"], items["postcard-front.jpg"]
    desk = app.state.desk
    ids = [_approval(app, item, purpose="private_handoff") for item in (first, second)]
    dest = "Private genealogy staging"

    def decide(action, revision):
        fields = _values(
            app,
            first,
            target_batch=second.batch_id,
            target_photo=second.photo_id,
            manual="1",
            action=action,
            revision=revision,
            reviewer="Test reviewer",
            note="PRIVATE-COMPARISON-NOTE",
        )
        assert operator.post("/scan-comparisons", data=fields, headers=_HEADERS).status_code == 303

    def export(name, selected, use_context=False, withdraw=False):
        form = _values(app, first, destination=dest, selected=selected)
        if use_context:
            form["include_scan_reviews"] = "yes"
        route = "withdrawals" if withdraw else "export"
        response = operator.post("/curator-evidence/" + route, data=form, headers=_HEADERS)
        assert response.status_code == 200, response.text
        packet = tmp_path / (name + ".zip")
        packet.write_bytes(response.content)
        with ZipFile(packet) as zipped:
            receipt = json.loads(zipped.read("receipt.json"))
        assert "PRIVATE-COMPARISON-NOTE" not in json.dumps(receipt)
        return packet, receipt

    receiver = tmp_path / "receiver"

    def deliver(packet):
        return receive(packet, receiver, dest, execute=True)

    def snapshot(name):
        path = tmp_path / name
        version = prepare(receiver, path, "photo-sources", execute=True)["version"]
        notes = list((path / "sources").glob("*.md"))
        rows = [yaml.safe_load(note.read_text().split("---", 2)[1]) for note in notes]
        assert all("PRIVATE-COMPARISON-NOTE" not in note.read_text() for note in notes)
        site = path / "export_staging/photo-sources/approved/photo-sources.mdx"
        assert "same photograph" not in site.read_text()
        assert all(sha not in site.read_text() for sha in (first.primary["sha256"], second.primary["sha256"]))
        return version, {row["source_id"]: row for row in rows}

    assert "scan_reviews" not in export("unreviewed", ids, True)[1]
    decide("distinct", "")
    assert "scan_reviews" not in export("distinct", ids, True)[1]
    decide("same_scan", 1)
    packet, receipt = export("single", ids[:1], True)
    assert "scan_reviews" not in receipt and ids[1] not in json.dumps(receipt)
    deliver(packet)
    packet, receipt = export("without-context", ids)
    assert "scan_reviews" not in receipt
    deliver(packet)
    before, rows = snapshot("before")
    assert len(rows) == 2 and all(not r.get("same_scan_sources") for r in rows.values())

    packet, receipt = export("both", ids[::-1], True)
    assert [r["decision"] for r in receipt["scan_reviews"]] == ["same_scan"]
    # An older receipt for the same approved photograph stays compatible and idempotent.
    first_delivery, replay = deliver(packet), deliver(packet)
    assert first_delivery["new_approvals"] == replay["new_approvals"] == 0
    assert first_delivery["updated_scan_reviews"] == 1 and replay["updated_scan_reviews"] == 0
    linked, rows = snapshot("linked")
    assert linked != before and len(rows) == 2
    for source_id, row in rows.items():
        (other,) = row["same_scan_sources"]
        peer = rows[other["source_id"]]
        assert other["original_sha256"] == peer["original_sha256"]
        assert other["source_id"] != source_id and other["review_revision"] == 2
        assert set(other) == {"source_id", "original_sha256", "review_revision", "source_credit"}
        assert row["genealogy_association"] is None

    decide("undo", 2)
    corrected, review = export("corrected", ids, True)
    assert review["scan_reviews"][0]["decision"] == "withdrawn"
    assert deliver(corrected)["updated_scan_reviews"] == 1
    assert deliver(packet)["updated_scan_reviews"] == 0
    assert snapshot("corrected-snapshot")[0] == before
    decide("same_scan", 3)
    newest, _ = export("renewed", ids, True)
    deliver(newest)
    assert all(r.get("same_scan_sources") for r in snapshot("renewed-snapshot")[1].values())

    exchange.revoke(desk.workspace, first.collection_ref, ids[1], invite=False)
    notice, _ = export("retired", [], withdraw=True)
    deliver(notice)
    assert deliver(newest)["new_approvals"] == 0
    survivors = snapshot("retired-snapshot")[1]
    assert len(survivors) == 1 and "same_scan_sources" not in next(iter(survivors.values()))


def test_comparison_receiver_rejects_unselected_cropped_or_augmented_members():
    a, b = "a" * 32, "b" * 32
    pair = [{"approval_ref": a, "original_sha256": "1" * 64}, {"approval_ref": b, "original_sha256": "2" * 64}]
    review = {"members": pair, "decision": "same_scan", "revision": 2}
    assets = [{"approval_ref": n, "asset_ref": n, "derivative_type": "full_photo"} for n in (a, b)]
    assert len(validated_rows([review], assets)) == 1
    malformed = [
        ([review], assets[:1]),
        ([review], [assets[0], {**assets[1], "derivative_type": "region_crop"}]),
        ([{**review, "note": "private"}], assets),
        ([{**review, "members": [*pair[:1], {**pair[1], "person_ref": "private"}]}], assets),
        ([{**review, "decision": "suggested"}], assets),
        ([review, review], assets),
        ([review], [assets[0], {**assets[1], "source_context": {"original_sha256": "3" * 64}}]),
    ]
    for entries, selected in malformed:
        with pytest.raises(ValueError):
            validated_rows(entries, selected)


def test_receiver_records_a_correction_before_original_and_refuses_conflicting_revisions():
    import sqlite3
    from scripts.curator_handoff_scans import active_reviews, apply_reviews

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE withdrawals(id TEXT PRIMARY KEY)")
    a, b, c = ("a" * 32, "b" * 32, "c" * 32)
    first = (a, b, "1" * 64, "2" * 64)
    apply_reviews(db, [(*first, 2, "withdrawn")], set(), execute=True)
    apply_reviews(db, [(*first, 1, "same_scan")], set(), execute=True)
    assert active_reviews(db) == []
    with pytest.raises(ValueError, match="conflicts"):
        apply_reviews(db, [(*first, 2, "same_scan")], set(), execute=True)
    with pytest.raises(ValueError, match="inconsistent"):
        apply_reviews(db, [(a, c, "3" * 64, "4" * 64, 3, "same_scan")], set(), execute=True)
    apply_reviews(db, [(*first, 3, "same_scan")], set(), execute=False)
    assert active_reviews(db) == []
    apply_reviews(db, [(*first, 3, "same_scan")], set(), execute=True)
    assert len(active_reviews(db)) == 1
    db.close()
