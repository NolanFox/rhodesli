"""Synthetic whole-frame tests. No archive inputs or reader data."""

import cv2
import numpy as np
import pytest

import dense


def _texture(seed, side=512):
    # Distinct corners across the frame and texture at two scales.
    rng = np.random.default_rng(seed)
    coarse = rng.integers(10, 240, (side // 8, side // 8), dtype=np.uint8)
    fine = rng.integers(10, 240, (side, side), dtype=np.uint8)
    return cv2.addWeighted(cv2.resize(coarse, (side, side)), 0.75, fine, 0.25, 0)


def test_registration_survives_crop_gain_and_compression():
    original = _texture(5)
    cropped = original[17:-23, 28:-16]
    changed = np.rint(cropped * 0.85 + 20).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", changed, [cv2.IMWRITE_JPEG_QUALITY, 75])
    assert ok
    scan = cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)
    result = dense.measure(original, scan)
    assert result["inliers"] >= 40 and result["frac"] >= 0.30
    assert result["support"] > 0.95 and result["tiles"] >= 8
    assert result["score"] > 0.90


def test_shared_layout_does_not_hide_a_replaced_panel():
    frame = _texture(11)
    altered = frame.copy()
    altered[160:352, 160:352] = _texture(12, 192)
    clean = dense.measure(frame, frame)
    changed = dense.measure(frame, altered)
    assert clean["score"] == pytest.approx(1.0, abs=1e-6)
    # Sparse matches and a majority of consistent tiles both survive.
    assert changed["inliers"] >= 40 and changed["median"] > 0.95
    assert changed["score"] < 0.75


def test_shift_search_and_signed_contrast():
    region = _texture(29, 36)
    assert dense._tile_ncc(region[4:, :32], region) == pytest.approx(1.0)
    # A linear ramp stays anticorrelated under all permitted translations.
    ramp = np.tile(np.arange(36, dtype=np.uint8), (36, 1))
    assert dense._tile_ncc(ramp[2:-2, 2:-2], 255 - ramp) == pytest.approx(-1.0)


def test_only_jointly_flat_tiles_disappear():
    region = _texture(17, 36)
    flat = np.full_like(region, 100)
    assert dense._tile_ncc(flat[:32, :32], flat) is None
    assert dense._tile_ncc(flat[:32, :32], region) == 0.0
    assert dense._tile_ncc(region[:32, :32], flat) == 0.0


def test_overlap_ignores_unmapped_pixels_and_reserves_a_halo():
    left = _texture(33, 224)
    shift = np.array([[1, 0, 64], [0, 1, 0], [0, 0, 1]], dtype=float)
    right = np.roll(left, 64, axis=1)
    result = dense._aligned(left, right, shift)
    assert result["support"] == pytest.approx(160 / 224)
    assert result["tiles"] == 3 * 5
    assert result["score"] == pytest.approx(1.0)


def test_minimum_evidence_and_rounded_up_lower_tail(monkeypatch):
    small = _texture(31, 128)
    too_few = dense._aligned(small, small, np.eye(3))
    assert too_few["tiles"] == 4 and too_few["score"] == 0.0
    large = _texture(31, 224)
    values = iter([-1, 0, 0.25] + [1] * 22)
    monkeypatch.setattr(dense, "_tile_ncc", lambda *_: next(values))
    summary = dense._aligned(large, large, np.eye(3))
    assert summary["tiles"] == 25
    assert summary["tail"] == pytest.approx(-0.25)
    assert summary["median"] == 1.0
    assert summary["score"] == pytest.approx(1 / 6)


@pytest.mark.parametrize("side", [2, 160, 1000])
def test_no_registration_has_finite_zero_score(side):
    blank = np.zeros((side, side), dtype=np.uint8)
    result = dense.measure(blank, blank)
    assert all(type(v) is float and np.isfinite(v) for v in result.values())
    assert result["score"] == result["support"] == result["tiles"] == 0.0
