"""Synthetic reader controls. All marks and layouts are invented in memory."""

from math import cos, sin

from PIL import Image, ImageDraw, ImageFont


def _label(draw, center, text, size, color="#49443e"):
    draw.text(center, text, font=ImageFont.load_default(size=size), anchor="mm", fill=color)


def _writing(draw, left, top, lengths):
    # Slanted loops and pen lifts with no words, dates or signatures.
    for row, count in enumerate(lengths):
        x = left
        for word in range(count):
            points = []
            for i in range(115):
                t = i * 0.22
                height = 14 + 6 * sin(0.4 * t + word + row)
                y = height * cos(t)
                points.append((x + 3.1 * t + 6 * sin(t) - 0.32 * y, top + row * 60 + y - 0.2 * t))
            draw.line(points, fill="#284678", width=3, joint="curve")
            x += 99


def control(group: str, variant: int) -> Image.Image:
    """Return a fresh RGB card, blank, memo or chart, without file metadata."""
    if group not in ("positive", "negative") or type(variant) is not int or variant not in (0, 1, 2):
        raise ValueError("Expected positive or negative and an integer from 0 to 2")
    size = (560, 840) if (group, variant) == ("negative", 1) else (840, 560)
    card = Image.new("RGB", size, "#f3eddb")
    draw = ImageDraw.Draw(card)
    rule = "#827469"
    if group == "negative":
        if variant == 1:
            _label(draw, (280, 76), "MEMORANDUM", 35)
            for y in range(190, 800, 60):
                draw.line((55, y, 505, y), fill=rule, width=2)
            _writing(draw, 65, 158, [4, 4, 3, 1, 0, 3, 4, 2])
        elif variant == 2:
            _label(draw, (420, 64), "GEOMETRY TEST CHART", 32)
            for x in range(100, 741, 80):
                draw.line((x, 130, x, 450), fill=rule, width=2)
            for y in range(130, 451, 80):
                draw.line((100, y, 740, y), fill=rule, width=2)
            for x in (180, 420, 660):
                for radius in (20, 45, 70):
                    draw.ellipse((x - radius, 290 - radius, x + radius, 290 + radius), outline="#252525", width=4)
        return card

    if variant == 0:
        _label(draw, (420, 59), "POST CARD", 44)
        _label(draw, (420, 106), "PHOTOGRAPH ON OTHER SIDE", 18)
        draw.line((420, 140, 420, 515), fill=rule, width=3)
        draw.rectangle((688, 35, 795, 162), outline=rule, width=3)
        _label(draw, (741, 75), "POSTAGE", 17)
        draw.ellipse((613, 80, 740, 207), outline="#42404b", width=4)
        for y in (120, 141, 162):
            draw.line([(x, y + 6 * sin(x / 14)) for x in range(588, 806)], fill="#42404b", width=3)
        for y in (295, 366, 437):
            draw.line((475, y, 770, y), fill=rule, width=2)
        _writing(draw, 64, 208, [3, 3, 2, 3])
    elif variant == 1:
        for x in (210, 630):
            for y in (90, 280, 470):
                _label(draw, (x, y), "PRINTED ON PHOTO PAPER", 22, "#958c7b")
        stamp = "#773654"
        for inset in (0, 8):
            draw.rectangle((247 + inset, 305 + inset, 593 - inset, 412 - inset), outline=stamp, width=3)
        _label(draw, (420, 359), "PROCESSED", 38, stamp)
    else:
        _label(draw, (420, 85), "REVERSE OF PHOTOGRAPH", 30)
        draw.line((145, 121, 695, 121), fill=rule, width=2)
        _writing(draw, 116, 210, [6, 5, 2, 5, 3])
    return card
