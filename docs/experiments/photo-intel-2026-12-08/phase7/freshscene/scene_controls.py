"""Invented streetscapes for checking a four-view comparison task.

Each set starts with an anchor. Only the first three sets contain a second
view of the anchor building, in position two. These are comprehension checks.
"""

from PIL import Image, ImageDraw

# Roof lines in a common drafting space. Each facade has its own fenestration
# and doorway arrangement. Colors stay constant across all buildings.
_FACADES = (
    (
        [(165, 210), (280, 100), (395, 210), (560, 210), (560, 155), (690, 155), (690, 210), (735, 210)],
        ("rose", "slits", "arch"),
        0,
    ),
    (
        [(165, 130), (315, 130), (315, 210), (475, 210), (475, 105), (610, 105), (610, 210), (735, 210)],
        ("pair", "kite", "rose"),
        2,
    ),
    (
        [
            (165, 190),
            (355, 190),
            (355, 140),
            (425, 140),
            (425, 95),
            (490, 95),
            (490, 140),
            (540, 140),
            (540, 190),
            (735, 190),
        ],
        ("grille", "rose", "slits"),
        1,
    ),
    (
        [(165, 210), (165, 150), (240, 105), (315, 150), (315, 210), (560, 210), (650, 110), (735, 210)],
        ("kite", "arch", "pair"),
        0,
    ),
    ([(165, 120), (735, 205)], ("slits", "pair", "grille"), 1),
    ([(165, 210), (450, 95), (735, 210)], ("arch", "kite", "arch"), 2),
    (
        [
            (165, 145),
            (215, 145),
            (215, 200),
            (305, 200),
            (305, 145),
            (355, 145),
            (355, 200),
            (545, 200),
            (545, 145),
            (595, 145),
            (595, 200),
            (685, 200),
            (685, 145),
            (735, 145),
        ],
        ("pair", "slits", "kite"),
        1,
    ),
    ([(165, 190), (345, 105), (345, 190), (535, 105), (535, 190), (735, 105)], ("grille", "pair", "arch"), 0),
    ([(165, 200), (210, 155), (690, 155), (735, 200)], ("rose", "kite", "rose"), 1),
    ([(165, 210), (515, 210), (515, 135), (625, 90), (735, 135)], ("arch", "grille", "slits"), 2),
    ([(165, 115), (360, 115), (360, 160), (580, 160), (580, 200), (735, 200)], ("kite", "pair", "grille"), 0),
    ([(165, 210), (315, 210), (315, 90), (585, 90), (585, 210), (735, 210)], ("slits", "arch", "slits"), 1),
    (
        [(165, 185), (260, 110), (355, 185), (450, 110), (545, 185), (640, 110), (735, 185)],
        ("pair", "grille", "kite"),
        2,
    ),
)
_SETS = ((0, 0, 4, 5), (1, 1, 6, 7), (2, 2, 8, 9), (3, 10, 11, 12))
_CROPS = ((28, 29), (130, 76), (121, 31), (38, 80))
_FRAME = "#493f3d"
_GLASS = "#3a6372"
_STONE = "#efdeb7"


def _window(d, x, kind):
    if kind == "rose":
        for r, c in [(62, _FRAME), (55, _GLASS), (17, _STONE)]:
            d.ellipse((x - r, 297 - r, x + r, 297 + r), fill=c)
        for dx, dy in ((0, 54), (54, 0), (38, 38), (38, -38)):
            d.line((x - dx, 297 - dy, x + dx, 297 + dy), fill=_STONE, width=5)
    elif kind == "kite":
        d.polygon([(x, 231), (x + 64, 297), (x, 363), (x - 64, 297)], fill=_GLASS, outline=_FRAME, width=8)
        d.line((x, 240, x, 355), fill=_STONE, width=6)
        d.line((x - 54, 297, x + 54, 297), fill=_STONE, width=6)
    elif kind == "slits":
        for dx, top in ((-45, 275), (0, 234), (45, 255)):
            d.rectangle((x + dx - 14, top, x + dx + 14, 353), fill=_GLASS, outline=_FRAME, width=5)
    elif kind == "grille":
        d.rectangle((x - 64, 250, x + 64, 343), fill=_GLASS, outline=_FRAME, width=7)
        for dx in (-30, 0, 30):
            d.line((x + dx, 257, x + dx, 337), fill=_STONE, width=6)
        d.line((x - 57, 282, x + 57, 282), fill=_STONE, width=6)
    else:
        for center, r in [(x, 49)] if kind == "arch" else [(x - 33, 28), (x + 33, 28)]:
            d.rounded_rectangle((center - r, 239, center + r, 350), radius=r, fill=_GLASS, outline=_FRAME, width=6)
            d.rectangle((center - r, 300, center + r, 353), fill=_GLASS, outline=_FRAME, width=5)
            d.line((center, 249, center, 347), fill=_STONE, width=5)
    d.rectangle((x - 71, 367, x + 71, 377), fill=_FRAME)


def _view(building, crop, foreground):
    canvas = Image.new("RGB", (900, 680), "#b0c8cf")
    d = ImageDraw.Draw(canvas)
    d.rectangle((0, 510, 899, 679), fill="#ad9c85")
    roof, windows, door = _FACADES[building]
    d.polygon([(165, 526), *roof, (735, 526)], fill="#d6ae87", outline=_FRAME, width=5)
    d.line(roof, fill="#743f33", width=16, joint="curve")
    d.rectangle((165, 392, 735, 402), fill=_STONE)
    for i, (x, kind) in enumerate(zip((263, 450, 637), windows, strict=True)):
        _window(d, x, kind)
        if i == door:
            d.rectangle((x - 48, 404, x + 48, 526), fill="#714639", outline=_FRAME, width=7)
            d.rectangle((x - 34, 417, x + 34, 447), fill=_GLASS, outline=_STONE, width=4)
            d.line((x, 452, x, 524), fill=_FRAME, width=5)
            d.ellipse((x + 10, 478, x + 20, 488), fill=_STONE)
        else:
            # Differently spaced masonry vents underneath the two side bays.
            for j in range(2 + (building + i) % 3):
                x0 = x - 58 + 31 * j
                d.rectangle((x0, 431, x0 + 18, 482), fill=_FRAME)
    d.rectangle((168, 526, 732, 537), fill=_FRAME)
    # Move loose planter boxes between views. The fixed facade remains visible.
    for x in ((205, 327), (618, 710), (355, 467), (278, 589))[foreground]:
        for dx, dy, r in ((-22, -3, 23), (16, 0, 29), (0, -22, 26)):
            d.ellipse((x + dx - r, 523 + dy - r, x + dx + r, 523 + dy + r), fill="#56694a", outline="#384936", width=3)
        d.polygon([(x - 43, 522), (x + 43, 522), (x + 30, 580), (x - 30, 580)], fill="#ae6745", outline=_FRAME, width=4)
        d.rectangle((x - 48, 521, x + 48, 535), fill="#cb8968", outline=_FRAME, width=3)
    left, top = _CROPS[crop]
    return canvas.crop((left, top, left + 736, top + 576))


def control(index: int) -> list[Image.Image]:
    """Return four fresh RGB images without metadata or external assets."""
    if type(index) is not int or not 0 <= index < 4:
        raise ValueError("Expected an integer index from 0 through 3")
    return [
        _view(building, (index + position) % 4, (position + 2 * index) % 4)
        for position, building in enumerate(_SETS[index])
    ]
