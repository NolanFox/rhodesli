"""Review replay must include failures and keep independent evaluation groups apart."""

import hashlib
import json

import pytest
from PIL import Image, ImageDraw, ImageOps

from core.auto_cluster import TIER_2_THRESHOLD
from scripts.evaluate_detection_reviews import evaluate_detection_reviews
from scripts.evaluate_review_retrieval import DISPLAY_DISTANCE, evaluate, main, synthetic_packet


def test_synthetic_replay_exposes_conditioned_retrieval_and_operating_tradeoffs():
    report = evaluate(synthetic_packet())
    held = report["holdout"]
    assert report["evidence"] == "synthetic_scores_only"
    assert DISPLAY_DISTANCE == TIER_2_THRESHOLD
    assert report["margin_threshold_inclusive"] == 0.10
    assert report["margin_fit_calibration_probes"] == 11
    assert held["probes"] == 17
    assert held["mated_missing_from_shortlist"] == 2
    assert held["rank1_conditioned_on_returning_mate"] == 6 / 9
    assert held["recall_at_1"] == 6 / 11
    assert held["recall_at_3"] == held["recall_at_5"] == 8 / 11
    assert held["mrr"] == pytest.approx(7 / 11)
    assert held["distance_only"]["false_show_rate_mate_absent"] == 3 / 6
    assert held["distance_and_margin"]["false_show_rate_mate_absent"] == 1 / 6
    assert held["distance_only"]["fallback"] == 5
    assert held["distance_and_margin"]["fallback"] == 11
    assert held["distance_and_margin"]["correct"] == 3
    assert held["distance_and_margin"]["wrong_mated"] == 2
    assert report["slices"]["similar_relative"]["distance_only"]["same_family_error"] == 2
    assert report["slices"]["similar_relative"]["distance_and_margin"]["same_family_error"] == 0
    base = report["correctness_calibration_on_holdout"]["distance_only"]
    candidate = report["correctness_calibration_on_holdout"]["distance_and_margin"]
    assert base["scored"] == candidate["scored"] == 15
    assert candidate["brier"] < base["brier"]
    assert candidate["ece_10_bins"] > base["ece_10_bins"]



def test_synthetic_holdout_has_independent_score_patterns_and_failure_modes():
    splits = synthetic_packet()["splits"]
    calibration, holdout = (splits[split]["probes"] for split in ("calibration", "holdout"))
    calibration_patterns = {tuple(score for _, score in probe["ranked"]) for probe in calibration}
    holdout_patterns = {tuple(score for _, score in probe["ranked"]) for probe in holdout}
    assert calibration_patterns.isdisjoint(holdout_patterns)
    assert {score for pattern in calibration_patterns for score in pattern}.isdisjoint(
        score for pattern in holdout_patterns for score in pattern
    )
    assert min(map(len, calibration_patterns)) == 2
    assert () in holdout_patterns
    assert any(len(pattern) == 1 for pattern in holdout_patterns)
    assert any(len(pattern) > 1 and pattern[0] == pattern[1] for pattern in holdout_patterns)
    assert any(len(probe["ranked"]) == 6 and probe["ranked"][5][0] == probe["subject"] for probe in holdout)


@pytest.mark.parametrize(
    "key, expected",
    [("subject", "Identity leaked"), ("family_group", "Family group leaked"),
     ("capture_group", "Capture group leaked"), ("sha256", "Exact duplicate bytes")],
)
def test_rejects_cross_split_leakage(key, expected):
    packet = synthetic_packet()
    calibration = packet["splits"]["calibration"]["gallery"][0]
    holdout = packet["splits"]["holdout"]["gallery"][0]
    holdout[key] = calibration[key]
    with pytest.raises(ValueError, match=expected):
        evaluate(packet)


@pytest.mark.parametrize("key, expected", [("capture_group", "Capture group leaked"),
                                           ("sha256", "Exact duplicate bytes")])
def test_rejects_gallery_probe_capture_leakage(key, expected):
    packet = synthetic_packet()
    holdout = packet["splits"]["holdout"]
    holdout["probes"][0][key] = holdout["gallery"][0][key]
    with pytest.raises(ValueError, match=expected):
        evaluate(packet)


def test_rejects_repeated_subject_from_same_capture_even_if_scan_bytes_changed():
    packet = synthetic_packet()
    holdout = packet["splits"]["holdout"]
    probe = holdout["probes"][0]
    holdout["probes"].append({**probe, "sha256": "f" * 64})
    with pytest.raises(ValueError, match="once per capture group"):
        evaluate(packet)


@pytest.mark.parametrize(
    "change, expected",
    [("out_of_scope", "scoped gallery"), ("duplicate_candidate", "distinct identities"),
     ("nonfinite", "finite L2"), ("unsorted", "best-first"), ("wrong_truth", "contradicts")],
)
def test_rejects_invalid_ranked_packets(change, expected):
    packet = synthetic_packet()
    probe = packet["splits"]["holdout"]["probes"][0]
    if change == "out_of_scope":
        probe["ranked"][0][0] = "calibration-a"
    elif change == "duplicate_candidate":
        probe["ranked"][1][0] = probe["ranked"][0][0]
    elif change == "nonfinite":
        probe["ranked"][0][1] = float("inf")
    elif change == "unsorted":
        probe["ranked"].reverse()
    elif change == "wrong_truth":
        probe["truth"] = "mate_absent"
    with pytest.raises(ValueError, match=expected):
        evaluate(packet)


def test_calibration_selection_does_not_depend_on_holdout():
    packet = synthetic_packet()
    for probe in packet["splits"]["holdout"]["probes"]:
        probe["ranked"] = []
    report = evaluate(packet)
    assert report["margin_threshold_inclusive"] == 0.10
    assert report["holdout"]["mated_missing_from_shortlist"] == 11
    assert report["holdout"]["recall_at_1"] == 0
    assert report["holdout"]["distance_only"]["precision"] is None
    assert report["correctness_calibration_on_holdout"]["distance_only"]["brier"] is None


def test_keeps_distance_only_policy_when_calibration_cannot_show_a_benefit():
    packet = synthetic_packet()
    for probe in packet["splits"]["calibration"]["probes"]:
        probe["ranked"] = []
    report = evaluate(packet)
    assert report["candidate_policy_enabled_in_replay"] is False
    assert report["holdout"]["distance_only"] == report["holdout"]["distance_and_margin"]
    assert report["correctness_calibration_on_holdout"]["distance_only"]["brier"] is None


def _write_human_mode_fixture(path, *, reviewed=True):
    packet = synthetic_packet()
    packet.update(approval_ref="synthetic-approval-for-cli-test", approval_scope="local-offline-retrieval",
                  scorer_version="synthetic-scorer-for-cli-test")
    for block in packet["splits"].values():
        for row in block["gallery"] + block["probes"]:
            row.update(review_ref="synthetic-review-for-cli-test", review_status="human_verified" if reviewed else "model")
    payload = json.dumps(packet).encode()
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def test_cli_pins_approved_mode_and_reports_only_aggregates(tmp_path, capsys):
    scores = tmp_path / "local-scores.json"
    approved_hash = _write_human_mode_fixture(scores)
    assert main(["--approved-scores", str(scores), "--approved-sha256", approved_hash]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["evidence"] == "approved_offline_scores"
    for private in ("synthetic-approval", "synthetic-review", "holdout-h", "branch-6", approved_hash, str(scores)):
        assert private not in output

    scores.write_bytes(scores.read_bytes() + b"\n")
    with pytest.raises(SystemExit):
        main(["--approved-scores", str(scores), "--approved-sha256", approved_hash])
    assert "differ from the approved SHA-256" in capsys.readouterr().err


def test_cli_refuses_pinned_model_labels(tmp_path, capsys):
    scores = tmp_path / "local-scores.json"
    approved_hash = _write_human_mode_fixture(scores, reviewed=False)
    with pytest.raises(SystemExit):
        main(["--approved-scores", str(scores), "--approved-sha256", approved_hash])
    assert "independent human verification" in capsys.readouterr().err


def test_geometry_challenger_normalizes_display_orientation_before_regions_and_crops(tmp_path):
    """Compare actual JPEG pixels using one deterministic region extractor on both paths."""
    fixtures = [
        ("upright", (16, 12, 34, 32), 1, (88, 54), [[16, 12, 34, 32]]),
        ("rotated", (8, 13, 23, 32), 6, (54, 88), [[22, 8, 41, 23]]),
        ("empty", None, 1, (88, 54), []),
    ]
    reports = {}
    crop_sizes = {}
    source_digests = {}
    for variant, normalize in (("stored_pixels", False), ("displayed_pixels", True)):
        cases = []
        for name, rectangle, orientation, displayed_size, truth in fixtures:
            path = tmp_path / f"{name}.jpg"
            if not path.exists():
                with Image.new("L", (88, 54), color=18) as stored:
                    if rectangle:
                        left, top, right, bottom = rectangle
                        ImageDraw.Draw(stored).rectangle((left, top, right - 1, bottom - 1), fill=250)
                    exif = stored.getexif()
                    exif[274] = orientation
                    stored.save(path, quality=100, exif=exif)
            with Image.open(path) as original:
                raster = ImageOps.exif_transpose(original) if normalize else original
                box = raster.point(lambda level: 255 if level >= 200 else 0).getbbox()
                proposals = []
                if box is not None:
                    crop_name = f"{name}-{variant}.png"
                    raster.crop(box).save(tmp_path / crop_name)
                    with Image.open(tmp_path / crop_name) as crop:
                        crop.load()
                        crop_sizes[name, variant] = crop.size
                    proposals.append({"bbox": list(box), "crop": crop_name})
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert source_digests.setdefault(name, digest) == digest
            cases.append({
                "image": path.name, "sha256": digest,
                "review_status": "human_reviewed", "review_ref": "independently specified synthetic rectangles",
                "capture_group": name, "size": list(displayed_size), "truth": truth, "proposals": proposals,
            })
        packet = tmp_path / f"{variant}.json"
        packet.write_text(json.dumps({
            "schema": "rhodesli-detection-review/1", "approval_ref": "generated test pixels only", "images": cases,
        }))
        reports[variant] = evaluate_detection_reviews(packet, threshold=0.5)

    stored, displayed = reports["stored_pixels"], reports["displayed_pixels"]
    assert stored["matches"] == 1 and displayed["matches"] == 2
    assert stored["precision"] == stored["recall"] == 0.5
    assert displayed["precision"] == displayed["recall"] == 1.0
    assert stored["false_positive_proposals"] == stored["unmatched_truth_regions"] == 1
    assert displayed["false_positive_proposals"] == displayed["unmatched_truth_regions"] == 0
    assert stored["decoded_crops"] == displayed["decoded_crops"] == 2
    assert crop_sizes["upright", "stored_pixels"] == crop_sizes["upright", "displayed_pixels"] == (18, 20)
    assert crop_sizes["rotated", "stored_pixels"] == (15, 19)
    assert crop_sizes["rotated", "displayed_pixels"] == (19, 15)
    assert not any(name == "empty" for name, _ in crop_sizes)
