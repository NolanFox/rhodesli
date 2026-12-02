"""Geometry and local-model boundaries in the historical detector replay."""

import numpy as np
import pytest

from scripts.rehearsals.archive_album.compare_scrfd import load_detector, scan


class RecordedDetector:
    def __init__(self, boxes):
        self.boxes = iter(boxes)
        self.inputs = []

    def detect(self, pixels, *, max_num, metric):
        assert (max_num, metric) == (0, "default")
        self.inputs.append(pixels.shape[:2])
        return next(self.boxes), None


def test_preserves_whole_card_and_suppresses_tiles_in_display_coordinates():
    # Two left/right tiles observe the same small face at displayed x=45..55.
    detector = RecordedDetector(
        [
            [[70, 70, 90, 90, 0.65]],
            [[45, 12, 55, 27, 0.85]],
            [[5, 12, 15, 27, 0.90]],
            [],
            [[30, 30, 50, 50, 0.99]],
        ]
    )
    actual = scan(detector, np.zeros((100, 100, 3), dtype=np.uint8))
    assert actual["baseline"] == [{"bounds": [70, 70, 90, 90], "score": 0.65}]
    assert actual["tile_additions"] == [{"bounds": [45, 12, 55, 27], "score": 0.90}]
    assert not actual["padding_retry"]
    assert (actual["tile_proposals"], actual["tile_suppressed"], actual["tile_matches_baseline"]) == (3, 1, 1)
    assert detector.inputs == [(100, 100)] + [(60, 60)] * 4


def test_returns_padded_retry_to_original_geometry_and_accounts_for_empty_tiles():
    detector = RecordedDetector([[], [[60, 30, 72, 44, 0.7]], [], [], [], []])
    result = scan(detector, np.zeros((50, 100, 3), dtype=np.uint8))
    assert result["padding_retry"]
    assert result["baseline"] == [{"bounds": [20, 10, 32, 24], "score": 0.7}]
    assert result["tile_additions"] == []
    assert detector.inputs == [(50, 100), (90, 180)] + [(30, 60)] * 4


def test_non_detector_and_absent_weights_cannot_trigger_model_lookup(tmp_path):
    other = tmp_path / "w600k_r50.onnx"
    other.touch()
    with pytest.raises(ValueError, match="detection module"):
        load_detector(other)
    with pytest.raises(FileNotFoundError):
        load_detector(tmp_path / "det_500m.onnx")
