"""Undo uses the recorded merge and preserves later review decisions."""

from copy import deepcopy

import pytest

from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState


def make_merge(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "logs").mkdir()
    people = IdentityRegistry(sync_history=False)
    candidate = {"face_id": "shared", "provenance": "model", "score": 0.93}
    target = people.create_identity(
        ["target"], "review", name="First name", candidate_ids=["left", candidate, "right"], state=IdentityState.INBOX
    )
    source = people.create_identity(
        ["shared", "source"], "review", name="Other name", candidate_ids=["candidate"], state=IdentityState.CONFIRMED
    )
    photos = PhotoRegistry()
    for face in ("shared", "target", "source", "candidate", "left", "right"):
        photos.register_face("photo-" + face, face + ".jpg", face)
    # Shared face was already a candidate for the target; a curator can override co-occurrence.
    merged = people.merge_identities(
        source, target, "review", photos, allow_co_occurrence=True, resolved_name="Other name"
    )
    assert merged["success"]
    return people, target, source, candidate, merged["merge_event_id"]


def test_restart_keeps_prior_candidate_details_name_and_trust(tmp_path, monkeypatch):
    people, target, source, candidate, token = make_merge(tmp_path, monkeypatch)
    assert people.get_identity(target)["state"] == "CONFIRMED"
    assert people.get_candidate_face_ids(target) == ["left", "right", "candidate"]
    path = tmp_path / "identities.json"
    people.save(path)
    people = IdentityRegistry.load(path, sync_history=False)
    assert people.undo_merge(target, "review", token)["success"]
    assert people.get_identity(target)["name"] == "First name"
    assert people.get_identity(target)["state"] == "INBOX"
    assert people.get_identity(target)["candidate_ids"] == ["left", candidate, "right"]
    assert people.get_anchor_face_ids(target) == ["target"]
    assert people.get_anchor_face_ids(source) == ["shared", "source"]
    assert people.get_candidate_face_ids(source) == ["candidate"]
    assert people.undo_merge(target, "review", token)["reason"] == "no_merge_history"


def test_rename_and_state_review_after_merge_survive_undo(tmp_path, monkeypatch):
    people, target, source, candidate, token = make_merge(tmp_path, monkeypatch)
    people.rename_identity(target, "Reviewed name", "review")
    people.contest_identity(target, "review")
    people.add_candidate_face(target, "another-crop", "review")
    assert people.undo_merge(target, "review", token)["success"]
    restored = people.get_identity(target)
    assert (restored["name"], restored["state"]) == ("Reviewed name", "CONTESTED")
    assert restored["candidate_ids"] == ["left", candidate, "right", "another-crop"]
    assert not people.get_identity(source).get("merged_into")


def test_later_explicit_return_to_merge_name_and_state_survives(tmp_path, monkeypatch):
    people, target, _, _, token = make_merge(tmp_path, monkeypatch)
    people.rename_identity(target, "New name", "review")
    people.rename_identity(target, "Other name", "review")
    people.force_state(target, "CONTESTED", "review")
    people.force_state(target, "CONFIRMED", "review")
    assert people.undo_merge(target, "review", token)["success"]
    assert people.get_identity(target)["name"] == "Other name"
    assert people.get_identity(target)["state"] == "CONFIRMED"


def test_undo_cannot_resurrect_a_face_detached_to_a_third_person(tmp_path, monkeypatch):
    people, target, source, _, token = make_merge(tmp_path, monkeypatch)
    third = people.detach_face(target, "shared", "review")["to_identity_id"]
    before = deepcopy(people._identities)
    assert people.undo_merge(target, "review", token)["reason"] == "face_review_after_merge"
    assert people._identities == before
    assert people.get_identity(source)["merged_into"] == target
    assert people.get_anchor_face_ids(third) == ["shared"]


def test_old_toast_cannot_reverse_more_recent_merge(tmp_path, monkeypatch):
    people, target, source, _, first = make_merge(tmp_path, monkeypatch)
    other = people.create_identity(["latter"], "review")
    second = people.merge_identities(other, target, "review", PhotoRegistry())["merge_event_id"]
    before = deepcopy(people._identities)
    assert people.undo_merge(target, "review", first)["reason"] == "different_merge"
    assert people._identities == before
    assert people.undo_merge(target, "review", second)["success"]
    assert people.get_identity(source)["merged_into"] == target
    assert people.undo_merge(target, "review", first)["success"]


def test_legacy_receipt_only_reverses_recorded_face_additions(tmp_path, monkeypatch):
    people, target, source, _, token = make_merge(tmp_path, monkeypatch)
    receipt = people._identities[target]["merge_history"][-1]
    del receipt["target_snapshot_after"], receipt["promoted_candidates"]
    receipt["target_snapshot_before"].update(name="Historical post-merge value", state="CONFIRMED")
    assert people.undo_merge(target, "review", token)["success"]
    assert people.get_identity(target)["name"] == "Other name"
    assert people.get_identity(target)["state"] == "CONFIRMED"
    assert people.get_candidate_face_ids(target) == ["left", "right"]
    assert people.get_anchor_face_ids(target) == ["target"]
    assert not people.get_identity(source).get("merged_into")


@pytest.mark.parametrize("kind", ["backfill_stub", "missing_deltas", "source_reassigned"])
def test_incomplete_or_obsolete_history_cannot_reassign_faces(tmp_path, monkeypatch, kind):
    people, target, source, _, token = make_merge(tmp_path, monkeypatch)
    receipt = people._identities[target]["merge_history"][-1]
    if kind == "backfill_stub":
        receipt.update(merged_by="backfill_script", faces_added={"anchors": [], "candidates": [], "negatives": []})
    elif kind == "missing_deltas":
        del receipt["faces_added"]
    else:
        people._identities[source]["merged_into"] = "another-target"
    before = deepcopy(people._identities)
    assert not people.undo_merge(target, "review", token)["success"]
    assert people._identities == before


def test_rejection_reaffirmed_after_merge_is_preserved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "logs").mkdir()
    people = IdentityRegistry(sync_history=False)
    target = people.create_identity(["a"], "test", name="Practice Anchor", state=IdentityState.CONFIRMED)
    source = people.create_identity(["b"], "test")
    other = people.create_identity(["c"], "test")
    people.reject_identity_pair(source, other, "review")
    first = people.merge_identities(source, target, "review", PhotoRegistry())
    people.unreject_identity_pair(target, other, "review")
    people.reject_identity_pair(target, other, "review")
    assert people.undo_merge(target, "review", first["merge_event_id"])["success"]
    assert "identity:" + other in people.get_identity(target)["negative_ids"]
    assert "identity:" + target in people.get_identity(other)["negative_ids"]
