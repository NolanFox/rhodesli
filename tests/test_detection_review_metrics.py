import hashlib
import json

import pytest
from PIL import Image

from scripts.evaluate_detection_reviews import evaluate_detection_reviews


def test_detection_metrics_match_one_to_one_and_report_unresolved_coverage(tmp_path):
    source = tmp_path / "fixture.png"
    Image.new("RGB", (20, 20), "grey").save(source)
    Image.new("RGB", (8, 8), "grey").save(tmp_path / "decoded.png")
    (tmp_path / "damaged.jpg").write_bytes(b"unreadable")
    document = {
        "schema": "rhodesli-detection-review/1",
        "approval_ref": "fixture-permission",
        "images": [
            {
                "review_status": "human_reviewed",
                "review_ref": "fixture-human-evidence",
                "capture_group": "fixture-provenance",
                "image": "fixture.png",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "size": [20, 20],
                "truth": [[0, 0, 12, 10], [4, 0, 16, 10]],
                "proposals": [
                    {"bbox": [1, 0, 14, 10], "crop": "decoded.png"},
                    {"bbox": [0, 0, 8, 10], "crop": "damaged.jpg"},
                    {"bbox": [30, 0, 44, 10]},
                ],
            },
            {"review_status": "unresolved", "sha256": "b" * 64},
        ],
    }
    manifest = tmp_path / "review.json"
    manifest.write_text(json.dumps(document))

    result = evaluate_detection_reviews(manifest, 0.5)

    assert result["reviewed_images"] == result["unresolved_images"] == result["reviewed_capture_groups"] == 1
    assert result["matches"] == 2 and result["unmatched_truth_regions"] == 0
    assert result["false_positive_proposals"] == result["clipped_proposals"] == result["invalid_proposals"] == 1
    assert result["decoded_crops"] == result["unreadable_crops"] == result["missing_crops"] == 1
    assert result["precision"] == pytest.approx(2 / 3)
    assert result["recall"] == 1
    assert "fixture-human" not in json.dumps(result)

    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="approved SHA-256"):
        evaluate_detection_reviews(manifest, 0.5)
