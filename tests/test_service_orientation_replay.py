"""Geometry behind the local detection-only service orientation experiment."""

import io

import pytest
from PIL import Image, ImageDraw, ImageOps

from scripts.rehearsals.archive_album.service_orientation import background_corner, displayed_box, tagged_bytes


@pytest.mark.parametrize("orientation", [6, 8])
@pytest.mark.parametrize("display_bounds", [(0, 0, 20, 10), (18, 7, 35, 22), (39, 30, 53, 37)])
def test_old_boxes_map_to_displayed_pixel_edges(orientation, display_bounds):
    image = Image.new("RGB", (53, 37))
    x1, y1, x2, y2 = display_bounds
    ImageDraw.Draw(image).rectangle((x1, y1, x2 - 1, y2 - 1), fill="white")
    with Image.open(io.BytesIO(tagged_bytes(image, orientation))) as tagged:
        assert tagged.getexif()[274] == orientation
        assert tagged.size == image.size[::-1]
        stored_box = tagged.convert("L").point(lambda v: 255 if v > 127 else 0).getbbox()
        rendered = ImageOps.exif_transpose(tagged)
        assert rendered.size == image.size
        assert rendered.convert("L").point(lambda v: 255 if v > 127 else 0).getbbox() == display_bounds
        assert displayed_box(stored_box, tagged.size, orientation) == list(display_bounds)


def test_corner_selection_uses_guard_band_and_fixed_order():
    size = (120, 90)
    assert background_corner(size, []) == (0, 0, 30, 30)
    # This box lies outside the top-left crop but crosses its eight-pixel guard band.
    left = [34, 4, 40, 10]
    assert background_corner(size, [left]) == (90, 0, 120, 30)
    right = [95, 7, 110, 14]
    assert background_corner(size, [left, right]) == (0, 60, 30, 90)
    bottom_left = [0, 60, 16, 70]
    assert background_corner(size, [left, right, bottom_left]) == (90, 60, 120, 90)
    assert background_corner(size, [left, right, bottom_left, [91, 61, 100, 80]]) is None
    assert background_corner((71, 90), []) is None
