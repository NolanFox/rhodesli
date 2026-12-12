"""In-memory synthetic fixtures only."""

from PIL import Image, ImageDraw
import pytest

from screen import coverage, screen


def card():
    img = Image.new("L", (1000, 800), 230)
    draw = ImageDraw.Draw(img)
    for x in range(320, 560, 20):
        draw.line([(x, 720), (x, 742), (x + 11, 742)], 20, width=3)
    for y in (30, 70, 110):
        draw.line([(400, y), (750, y)], 15, width=2)
    draw.rectangle((850, 35, 935, 140), outline=35, width=3)
    return img


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_candidates_and_coordinates(angle):
    row = screen(card().rotate(angle, expand=True))
    assert row["flags"] == ["imprint", "ruled", "box"]
    for label, (x, y) in (("imprint", (0.44, 0.91)), ("ruled", (0.575, 0.09)), ("box", (0.89, 0.11))):
        for _ in range(angle // 90):
            x, y = y, 1 - x
        proposal = row["candidates"][label]
        left, top, right, bottom = proposal["bbox"]
        assert 0 <= left < x < right <= 1 and 0 <= top < y < bottom <= 1
        assert {"top": bottom <= 0.2, "bottom": top >= 0.8, "right": left >= 0.8, "left": right <= 0.2}[
            proposal["edge"]
        ]
        assert proposal["score"] > 0


def test_ignore_interior_and_abstain():
    interior = Image.new("L", (1000, 800), 220)
    interior.paste(card().resize((580, 460)), (210, 170))
    blank = Image.new("L", interior.size, 220)
    assert screen(interior) == screen(blank)
    assert screen(blank)["flags"] == []
    assert screen(Image.new("L", interior.size, 50))["status"] == "abstain"
    assert screen(Image.new("L", (199, 350), 240))["reason"] == "small"


def test_partial_and_irregular():
    img = Image.new("L", (1000, 800), 230)
    draw = ImageDraw.Draw(img)
    draw.line([(850, 35), (850, 140), (935, 140), (935, 35)], 35, width=3)
    for y in (30, 50, 110):
        draw.line([(400, y), (750, y)], 15, width=2)
    assert screen(img)["flags"] == []


def test_aggregate():
    rows = [
        screen(card()),
        screen(Image.new("L", (600, 700), 255)),
        screen(Image.new("L", (600, 700), 35)),
        dict(status="missing"),
        dict(status="unreadable"),
    ]
    report = coverage(rows)
    assert report["indexed"] == 5
    assert report["screened"] == 2
    assert report["screened_without_flag"] == 1
    assert report["multiple_flags"] == report["any_flag"] == report["exclusive"]["imprint+ruled+box"] == 1
    assert report["inclusive"] == {"imprint": 1, "ruled": 1, "box": 1}
    assert report["missing"] == report["abstain"] == report["unreadable"] == 1
