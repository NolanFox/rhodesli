import pytest
from scripts.rehearsals.archive_album.photo_proxy_clusters import PANEL, coordinates, evaluate


def matrix(features):
    return {
        "detected_face_counts": {k: int(k in features) for k in PANEL},
        "distances": {a: {b: abs(x - y) for b, y in features.items()} for a, x in features.items()},
    }


def test_a_false_attachment_can_create_multiple_false_face_pairs():
    packet = matrix(dict(zip(PANEL, [0.0, 0.2, 1.8, 0.1], strict=True)))
    result = evaluate(packet)
    assert result["mated"]["correct_candidate"] == result["mated"]["false_candidate"] == 1
    assert result["mate_withheld"]["false_candidate"] == result["mate_withheld"]["no_match"] == 1
    joins = result["candidate_tier"]
    assert (joins["true_links"], joins["false_links"], joins["false_splits"], joins["true_separations"]) == (1, 2, 1, 2)
    assert joins["pairwise_precision"] == pytest.approx(1 / 3) and joins["size_weighted_purity"] == 0.75


def test_missed_detection_keeps_its_probe_and_true_pair():
    result = evaluate(matrix(dict(zip(list(PANEL)[:3], [0.0, 0.2, 1.8], strict=True))))
    assert result["exactly_one_face"] == 3 and result["mated"]["all_probes"] == 2
    assert result["mated"]["no_feature"] == result["mate_withheld"]["no_feature"] == 1
    assert result["candidate_tier"]["false_splits"] == 1 and result["candidate_tier"]["pairs"] == 6


def test_incomplete_or_inconsistent_distances_cannot_be_scored():
    packet = matrix(dict(zip(PANEL, [0.0, 0.2, 1.8, 0.1], strict=True)))
    packet["distances"]["townsend-gallery"]["townsend-probe"] = 0.8
    with pytest.raises(ValueError, match="Malformed"):
        coordinates(packet)
    packet["distances"].pop("townsend-probe")
    with pytest.raises(ValueError, match="whole pairwise"):
        coordinates(packet)
