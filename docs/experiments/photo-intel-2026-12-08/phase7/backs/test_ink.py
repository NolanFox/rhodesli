"""Synthetic controls only. No scan fixture or saved image is needed."""

from io import BytesIO

import cv2
import numpy as np
import pytest
from ink import score
from PIL import Image


def _rank(gray):
    stream = BytesIO()
    Image.fromarray(gray).save(stream, format="JPEG", quality=88)
    stream.seek(0)
    return score(stream)


def _paper():
    return np.tile(np.linspace(207, 228, 640, dtype=np.uint8), (400, 1))


def _positive(kind):
    card = _paper()
    if kind == "stamp":
        cv2.circle(card, (145, 198), 39, 125, 3)
        cv2.circle(card, (145, 198), 31, 125, 2)
    else:
        # Abstract looping strokes.
        t = np.arange(0, 25, 0.1)
        points = np.column_stack((130 + 9 * t + 14 * np.sin(t), 180 + 18 * np.cos(t)))
        cv2.polylines(card, [points.astype(np.int32)], False, 105, 2)
    return card


def _controls():
    rng = np.random.default_rng(510)
    yield _paper()
    yield np.zeros_like(_paper())
    dust = _paper()
    dust[rng.integers(400, size=200), rng.integers(640, size=200)] = 30
    yield dust
    border = _paper()
    cv2.rectangle(border, (8, 8), (630, 390), 45, 3)
    cv2.line(border, (70, 120), (510, 120), 80, 2)
    yield border
    texture = rng.normal(0, 25, (400, 640))
    for center, spread in ((119, 53), (205, 18)):
        field = cv2.resize(rng.normal(center, spread, (15, 24)), (640, 400))
        yield np.clip(field + texture, 0, 255).astype(np.uint8)


@pytest.mark.parametrize("kind", ["stamp", "loops"])
def test_sparse_ink_beats_controls(kind):
    sample = _positive(kind)
    value = _rank(sample)
    assert 0 < value <= 1
    assert value == _rank(sample)
    assert min(value, _rank(np.rot90(sample)), _rank(np.repeat(np.repeat(sample, 3, 0), 3, 1))) > max(
        map(_rank, _controls())
    )


def test_uniform_and_tiny_scans():
    assert _rank(np.full((400, 600), 235, dtype=np.uint8)) == 0
    assert _rank(_paper()[:20]) == 0
