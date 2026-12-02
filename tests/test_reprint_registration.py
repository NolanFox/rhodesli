import numpy as np
import pytest

pytest.importorskip("cv2", reason="offline print registration requires local OpenCV")

from scripts.rehearsals.archive_album.reprint_registration import clothing_registration, context_box, corners


def test_clothing_uses_print_below_face_and_accepts_identical_held_detail():
    random = np.random.default_rng(44)
    a = random.integers(0, 256, (500, 400), dtype=np.uint8)
    b = a.copy()
    box = (90, 60, 220, 220)
    b[: box[3], :] = 255
    result = clothing_registration([a, b], [box, box])
    assert result["suggest_copy_review"] and result["translation_xy"] == [0, 0]
    assert result["held_garment_gradient_ncc"] == pytest.approx(1.0, abs=1e-5)


def test_geometry_ignores_overlapping_controls_and_reports_missing_detail():
    bounds = context_box((0, 10, 80, 70), 100, 100)
    assert bounds == (0, 0, 100, 100) and corners((100, 100), bounds) == []
    blank = np.zeros((50, 50), dtype=np.uint8)
    assert clothing_registration([blank, blank], [(10, 10, 45, 49)] * 2)["reason"] == "garment region outside source"
