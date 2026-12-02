"""A curator's rejection survives offline rebuild, online rediscovery and the next run."""

from types import SimpleNamespace

import pytest

from core.auto_cluster import run_backfill
from core.cross_batch_matching import find_cross_batch_matches
from core.identity_scoring import find_candidate_matches


def identity(state, *faces):
    return {"state": state, "anchor_ids": list(faces), "negative_ids": [], "candidate_ids": []}


@pytest.mark.parametrize(
    ("side", "reference"),
    [
        ("new", "identity:closest"),
        ("closest", "identity:new"),
        ("new", "anchor"),
        ("closest", "query"),
    ],
)
def test_all_three_paths_skip_rejected_pair_and_find_next_eligible_target(tmp_path, side, reference):
    people = {
        "new": identity("INBOX", "query"),
        "closest": identity("CONFIRMED", "anchor"),
        "next": identity("CONFIRMED", "other"),
    }
    people[side]["negative_ids"].append(reference)
    data = {"identities": people}
    vectors = {
        fid: {"mu": vec} for fid, vec in (("query", [1.0, 0.0]), ("anchor", [1.0, 0.0]), ("other", [0.99, 0.01]))
    }

    cross = find_cross_batch_matches(["query"], data, vectors, None)
    scored = find_candidate_matches(data, vectors, 1.3)
    rebuilt = run_backfill(data, vectors, tmp_path / "history.json", dry_run=False)
    for results in (cross, scored, rebuilt["tier_1_results"]):
        assert [row["target_identity_id"] for row in results] == ["next"]
    assert people["closest"]["candidate_ids"] == []
    assert people["next"]["candidate_ids"] == ["query"]


def test_repeating_backfill_never_uses_its_candidate_as_evidence_for_merge(tmp_path):
    people = {"new": identity("INBOX", "q"), "closest": identity("CONFIRMED", "a")}
    data = {"identities": people}
    vectors = {"q": {"mu": [1, 0]}, "a": {"mu": [1, 0]}}
    first = run_backfill(data, vectors, tmp_path / "history.json", dry_run=False)
    repeated = run_backfill(data, vectors, tmp_path / "history.json", dry_run=False)
    assert len(first["tier_1_results"]) == 1
    assert repeated["dedup_results"]["partial_duplicates"][0]["action"] == "review_needed"
    assert repeated["tier_1_results"] == []
    assert people["closest"]["candidate_ids"] == ["q"]
    assert people["new"]["anchor_ids"] == ["q"]
    assert not people["new"].get("merged_into")


def test_shared_anchor_with_a_rejection_does_not_silently_merge(tmp_path):
    people = {"new": identity("INBOX", "q"), "closest": identity("CONFIRMED", "q")}
    people["new"]["negative_ids"] = ["identity:closest"]
    data = {"identities": people}
    result = run_backfill(data, {"q": {"mu": [1, 0]}}, tmp_path / "history.json", dry_run=False)
    assert result["dedup_results"]["partial_duplicates"][0]["action"] == "review_needed"
    assert people["new"]["anchor_ids"] == ["q"]
    assert not people["new"].get("merged_into")


def test_overlap_on_unscored_region_of_same_scan_excludes_candidate_for_all_paths(tmp_path):
    people = {
        "new": identity("INBOX", "query"),
        "closest": identity("CONFIRMED", "anchor", "tiny-face"),
        "elsewhere": identity("CONFIRMED", "different-print"),
    }
    data = {"identities": people}
    vectors = {name: {"mu": [1, 0]} for name in ("query", "anchor", "different-print")}
    photos = {"query": "scan", "tiny-face": "scan", "anchor": "album-portrait", "different-print": "second-capture"}
    cross = find_cross_batch_matches(["query"], data, vectors, SimpleNamespace(face_to_photo=photos))
    scored = find_candidate_matches(data, vectors, 1.3, face_to_photo=photos)
    rebuilt = run_backfill(data, vectors, tmp_path / "history.json", dry_run=False, face_to_photo=photos)
    for results in (cross, scored, rebuilt["tier_1_results"]):
        assert [row["target_identity_id"] for row in results] == ["elsewhere"]


@pytest.mark.parametrize("dry_run", [True, False])
def test_two_faces_in_same_group_photo_cannot_both_auto_attach_in_one_run(tmp_path, dry_run):
    people = {
        "first": identity("INBOX", "group:face1"),
        "second": identity("INBOX", "group:face2"),
        "target": identity("CONFIRMED", "other:face1"),
    }
    vectors = {fid: {"mu": [1, 0]} for fid in ("group:face1", "group:face2", "other:face1")}
    result = run_backfill({"identities": people}, vectors, tmp_path / "history.json", dry_run=dry_run)
    assert [row["face_id"] for row in result["tier_1_results"]] == ["group:face1"]
    assert result["no_match_count"] == 1


def test_operator_scoring_uses_the_selected_photo_index(tmp_path):
    from core.photo_registry import PhotoRegistry
    from scripts.cluster_new_faces import find_matches

    people = {"probe": identity("INBOX", "opaque-one"), "target": identity("CONFIRMED", "opaque-two")}
    vectors = {fid: {"mu": [1, 0]} for fid in ("opaque-one", "opaque-two")}
    photos = PhotoRegistry()
    for fid in vectors:
        photos.register_face("one-scan", "raw_photos/test.jpg", fid, collection="Practice")
    path = tmp_path / "photo_index.json"
    photos.save(path)
    assert find_matches({"identities": people}, vectors, 1.3, photo_index_path=path) == []


def test_uncertain_duplicate_owner_preserves_structured_membership(tmp_path):
    people = {"new": identity("INBOX", "q"), "a": identity("CONFIRMED", "q"), "b": identity("CONFIRMED")}
    people["b"]["candidate_ids"] = [{"face_id": "q", "provenance": "model"}]
    result = run_backfill({"identities": people}, {"q": {"mu": [1, 0]}}, tmp_path / "history.json", dry_run=False)
    assert result["dedup_results"]["full_duplicates"] == []
    assert set(result["dedup_results"]["partial_duplicates"][0]["confirmed_targets"]) == {"a", "b"}
    assert result["tier_1_results"] == [] and not people["new"].get("merged_into")
    assert people["b"]["candidate_ids"] == [{"face_id": "q", "provenance": "model"}]


def test_explicitly_model_attributed_anchor_cannot_merge_repeated_observation(tmp_path):
    people = {"new": identity("INBOX", "q"), "target": identity("CONFIRMED", {"face_id": "q", "provenance": "model"})}
    result = run_backfill({"identities": people}, {"q": {"mu": [1, 0]}}, tmp_path / "history.json", dry_run=False)
    assert result["dedup_results"]["partial_duplicates"][0]["action"] == "review_needed"
    assert not people["new"].get("merged_into")
