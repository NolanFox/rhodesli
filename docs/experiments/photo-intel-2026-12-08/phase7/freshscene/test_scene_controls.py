"""Synthetic in-memory comparisons of fixed details and displaced views."""

from hashlib import sha256

import numpy as np
import pytest
from PIL import Image

from scene_controls import control

# Independent crop offsets in the common scene drawing.
_OFFSETS = ((28, 29), (130, 76), (121, 31), (38, 80))


def test_four_sets_reproducible():
    hashes = set()
    for index in range(4):
        views = control(index)
        assert len(views) == 4
        for first, second in zip(views, control(index), strict=True):
            assert isinstance(first, Image.Image) and first.mode == "RGB"
            assert first.width <= 768 and first.height <= 736
            assert not first.info and not first.getexif()
            assert first is not second and first.tobytes() == second.tobytes()
            hashes.add(sha256(first.tobytes()).digest())
    assert len(hashes) == 16


@pytest.mark.parametrize("index", range(4))
def test_roof_window_and_foreground(index):
    views = control(index)

    def patch(position, top, bottom):
        x, y = _OFFSETS[(index + position) % 4]
        return np.asarray(views[position])[top - y : bottom - y, 155 - x : 745 - x]

    for position in (1, 2, 3):
        for top, bottom in ((85, 225), (230, 380)):
            delta = np.any(patch(0, top, bottom) != patch(position, top, bottom), axis=2).mean()
            if index < 3 and position == 1:
                assert delta == 0
            else:
                assert delta > 0.05
        assert not np.array_equal(patch(0, 487, 585), patch(position, 487, 585))


@pytest.mark.parametrize("index", [-1, 4, True, 1.0, None])
def test_invalid(index):
    with pytest.raises(ValueError):
        control(index)
