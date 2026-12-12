"""Exercise reader controls without saving any images."""

from hashlib import sha256
from itertools import product

import pytest
from controls import control
from PIL import Image


def test_reproducible_and_distinct():
    digests = set()
    for group, variant in product(("positive", "negative"), range(3)):
        first = control(group, variant)
        second = control(group, variant)
        assert isinstance(first, Image.Image)
        assert first.mode == "RGB" and max(first.size) <= 896
        assert not first.info and not first.getexif()
        assert first is not second
        assert first.size == second.size and first.tobytes() == second.tobytes()
        assert all(low == high for low, high in first.getextrema()) == ((group, variant) == ("negative", 0))
        digests.add(sha256(first.tobytes()).digest())
    assert len(digests) == 6


@pytest.mark.parametrize(
    "group, variant", [("", 0), ("positive", 3), ("negative", -1), ("negative", True), ("positive", 1.0)]
)
def test_invalid(group, variant):
    with pytest.raises(ValueError):
        control(group, variant)
