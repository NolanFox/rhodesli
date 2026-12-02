"""Regression checks for the fixed published-box comparison."""

from pathlib import Path

import pytest

from scripts.rehearsals.archive_album.archival_faces import page_counts, select, truth_boxes


def test_yolo_geometry_and_duplicate_review_cost(tmp_path):
    labels = tmp_path / "labels.txt"
    labels.write_text("0 0.5 0.5 0.4 0.5 " + "0.5 0.5 1 " * 5 + "\n")
    truth = truth_boxes(labels, 100, 80)
    assert truth == [[30, 20, 70, 60]]
    proposals = [{"bbox": truth[0]}, {"bbox": [31, 19, 69, 60]}, {"bbox": [120, 100, 124, 106]}]
    assert page_counts(truth, proposals, (100, 80)) == [1, 1, 3, 1, 1, 1]
    labels.write_text("0 0.5 0.5 0.4 0.5")
    with pytest.raises(ValueError, match="landmarks"):
        truth_boxes(labels, 100, 80)


def test_missing_or_substituted_sample_cannot_be_scored(tmp_path):
    with pytest.raises(ValueError, match="pinned"):
        select(tmp_path)
