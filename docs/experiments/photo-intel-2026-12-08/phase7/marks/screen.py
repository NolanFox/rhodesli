"""Screen outer fifths for documentary geometry. No OCR, claims or image exports.

Inputs are an index, its flat original-file mirror and an exact collection selector.
Only edge strips are analyzed. Each candidate must sit on a light, low-texture
patch. The scores rank within a class, never as probabilities. All coordinates
are normalized xyxy in unrotated file space, exclusive on the right and bottom.
"""

import argparse
import itertools
import json
import os
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

CLASSES = ("imprint", "ruled", "box")
EDGES = ("top", "right", "bottom", "left")


def paper(gray):
    # Admit broad pale areas despite some ink and gentle variation in illumination.
    if gray.size < 64:
        return False
    center = float(np.median(gray))
    return center >= 145 and cv2.inRange(gray, center - 23, center + 23).mean() >= 0.76 * 255


def usable(gray):
    # Require a contiguous light patch, not just a high mean over a whole edge.
    h, w = gray.shape
    for y in (0, h // 2):
        for x in range(0, w - w // 5 + 1, max(1, w // 10)):
            if paper(gray[y : y + h // 2, x : x + w // 5]):
                return True
    return False


def imprints(stats, unit, width):
    # Look for at least six glyph-sized components on a common baseline.
    glyphs = sorted(
        (int(x), int(y), int(w), int(h))
        for x, y, w, h, area in stats
        if 0.010 * unit <= h <= 0.075 * unit
        and 0.13 * h <= w <= 1.6 * h
        and 0.10 * w * h <= area <= 0.92 * w * h
    )
    # Very dense bands are ineligible, guarding the quadratic alignment search.
    if len(glyphs) > 320:
        return
    seen = set()
    for _, y, _, h in glyphs:
        baseline = y + h
        aligned = [
            g for g in glyphs if 0.60 * h <= g[3] <= 1.6 * h and abs(g[1] + g[3] - baseline) <= 0.32 * h
        ]
        line = []
        for g in aligned + [None]:
            if line and (g is None or g[0] > line[-1][0] + line[-1][2] + 1.7 * h):
                if len(line) >= 6:
                    l, t = line[0][0], min(v[1] for v in line)
                    r, b = max(v[0] + v[2] for v in line), max(v[1] + v[3] for v in line)
                    bounds = (l, t, r, b)
                    if 0.07 * unit <= r - l <= 0.72 * width and r - l >= 3.5 * (b - t) and bounds not in seen:
                        seen.add(bounds)
                        yield bounds, len(line)
                line = []
            if g is not None:
                line.append(g)


def rules(ink, unit):
    # Long flat strokes, with two similar gaps and ≥70% of the shortest in common.
    width = ink.shape[1]
    length = max(12, round(0.18 * width))
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, max(2, unit // 125)), np.uint8))
    mask = cv2.morphologyEx(joined, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
    bars = sorted(
        (int(y), int(x), int(w), int(h))
        for x, y, w, h, _ in cv2.connectedComponentsWithStats(mask)[2][1:]
        if w >= length and h <= 0.013 * unit
    )
    if len(bars) > 40:
        return
    for a, b, c in itertools.combinations(bars, 3):
        d, e = b[0] - a[0], c[0] - b[0]
        if min(d, e) < 0.018 * unit or min(d, e) < 0.75 * max(d, e):
            continue
        common = min(v[1] + v[2] for v in (a, b, c)) - max(v[1] for v in (a, b, c))
        if common >= 0.70 * min(a[2], b[2], c[2]):
            yield (
                (min(a[1], b[1], c[1]), a[0], max(v[1] + v[2] for v in (a, b, c)), c[0] + c[3]),
                common / width * min(d, e) / max(d, e),
            )


def boxes(ink, unit):
    # Nearly rectangular connected contour near a corner, with four supported sides.
    width = ink.shape[1]
    for contour in cv2.findContours(ink, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(contour)
        if min(w, h) < 0.05 * unit or max(w, h) > 0.28 * unit or not 0.55 <= w / h <= 1.8:
            continue
        if min(x, width - x - w) > 0.16 * unit or y > 0.12 * unit:
            continue
        area = abs(cv2.contourArea(contour)) / (w * h)
        if area < 0.76:
            continue
        patch = ink[y : y + h, x : x + w]
        k = max(2, round(0.09 * min(w, h)))
        support = min(
            np.any(side, axis=0).mean() for side in (patch[:k], patch[-k:], patch.T[:k], patch.T[-k:])
        )
        if support >= 0.65:
            yield (x, y, x + w, y + h), area * support


def locate(edge, rect, shape, fraction):
    """Map a processed strip back to the original file, including all four rotations."""
    h, w = shape
    x, y, r, b = rect
    x, y, r, b = x / w, y / h * fraction, r / w, b / h * fraction
    coords = ((x, y, r, b), (1 - b, x, 1 - y, r), (1 - r, 1 - b, 1 - x, 1 - y), (y, 1 - r, b, 1 - x))[edge]
    return [round(v, 6) for v in coords]


def screen(image):
    w, h = image.size
    candidates = {}
    eligible = []
    if min(w, h) < 200:
        return {"status": "abstain", "reason": "small", "flags": [], "candidates": candidates}
    scale = min(1, 1200 / max(w, h))
    unit = round(min(w, h) * scale)
    bands = ((0, 0, w, h // 5), (w - w // 5, 0, w, h), (0, h - h // 5, w, h), (0, 0, w // 5, h))
    for edge, bounds in enumerate(bands):
        strip = image.crop(bounds).convert("L")
        fraction = (w // 5) / w if edge % 2 else (h // 5) / h
        if scale < 1:
            strip = strip.resize(tuple(max(1, round(v * scale)) for v in strip.size), Image.Resampling.BOX)
        gray = np.ascontiguousarray(np.rot90(np.asarray(strip), edge))
        if not usable(gray):
            continue
        eligible.append(EDGES[edge])
        # Dark local contrast, robust to slowly varying paper shade.
        smooth = cv2.GaussianBlur(gray, (0, 0), max(1.5, 0.007 * unit))
        ink = cv2.threshold(cv2.subtract(smooth, gray), 23, 255, cv2.THRESH_BINARY)[1]
        stats = cv2.connectedComponentsWithStats(ink)[2][1:]
        for label, regions in zip(
            CLASSES, (imprints(stats, unit, gray.shape[1]), rules(ink, unit), boxes(ink, unit))
        ):
            for (x, y, r, b), score in regions:
                if label in candidates and score <= candidates[label]["score"]:
                    continue
                pad = max(2, round(0.012 * unit))
                rect = (
                    max(0, x - pad),
                    max(0, y - pad),
                    min(gray.shape[1], r + pad),
                    min(gray.shape[0], b + pad),
                )
                if not paper(gray[rect[1] : rect[3], rect[0] : rect[2]]):
                    continue
                candidates[label] = dict(
                    edge=EDGES[edge], bbox=locate(edge, rect, gray.shape, fraction), score=float(score)
                )
    return dict(
        status="screened" if eligible else "abstain",
        reason=None if eligible else "no_paper_patch",
        edges=eligible,
        flags=[k for k in CLASSES if k in candidates],
        candidates=candidates,
    )


def inventory(catalog, raw, target):
    photos = json.loads(catalog.read_text())["photos"]
    names = Counter(Path(row["path"]).name for row in photos.values())
    if not target or not any(row.get("collection") == target for row in photos.values()):
        raise ValueError("Empty or unmatched collection")
    for key, row in sorted(photos.items()):
        name = Path(row["path"]).name
        path = raw / name
        item = dict(key=key, target=row.get("collection") == target, flags=[], candidates={})
        if not name or names[name] != 1 or path.is_symlink() or not path.is_file():
            item.update(status="missing")
        else:
            try:
                with Image.open(path) as image:
                    item.update(screen(image))
            except (OSError, Image.DecompressionBombError):
                item.update(status="unreadable")
        yield item


def coverage(rows):
    count = Counter(row["status"] for row in rows)
    groups = Counter(tuple(row["flags"]) for row in rows if row["status"] == "screened")
    combinations = [c for n in range(1, 4) for c in itertools.combinations(CLASSES, n)]
    return dict(
        indexed=len(rows),
        **{s: count[s] for s in ("screened", "abstain", "unreadable", "missing")},
        abstention_reasons=dict(Counter(r["reason"] for r in rows if r["status"] == "abstain")),
        screened_without_flag=groups[()],
        any_flag=count["screened"] - groups[()],
        multiple_flags=sum(n for c, n in groups.items() if len(c) > 1),
        inclusive={k: sum(n for c, n in groups.items() if k in c) for k in CLASSES},
        exclusive={"+".join(c): groups[c] for c in combinations},
    )


def run(catalog, raw, target, private):
    private = private.resolve(strict=True)
    if (
        private.stat().st_mode & 0o077
        or private.is_relative_to(raw.resolve())
        or any((p / ".git").exists() for p in (private, *private.parents))
    ):
        raise ValueError("Use a private 0700 directory outside repositories and originals")
    os.umask(0o077)
    cv2.setNumThreads(1)
    rows = list(inventory(catalog, raw, target))
    payload = json.dumps({"rows": rows}, sort_keys=True, separators=(",", ":")) + "\n"
    path = private / "screen.json"
    if path.is_symlink():
        raise ValueError("Refusing symlink")
    if path.exists():
        if path.read_text() != payload:
            raise ValueError("Inventory changed. Use a fresh private directory.")
    else:
        with path.open("x") as fh:
            fh.write(payload)
    return {
        "scope": "Indexed files by unique basename in flat mirror. Target is a subset of all.",
        "method": "Only outer fifths on each edge. Light, smooth patches required. No OCR or readers.",
        "classes": {
            "imprint": "Aligned compact dark components, ranked by count.",
            "ruled": "Three regularly spaced parallel strokes, ranked by shared span times gap similarity.",
            "box": "Corner rectangle, ranked by contour fill times weakest side support.",
        },
        "limitations": [
            "Layout proposals only. No accuracy, legibility, side, family, studio, place or date inference.",
            "Classes may overlap. Writing, decoration, borders and incidental patterns can trigger flags.",
            "Dark, skewed, faded, dense, interior, large or partial marks may be missed.",
            "Unflagged and abstained scans do not establish absence. File counts include related scans.",
        ],
        "all": coverage(rows),
        "target": coverage([r for r in rows if r["target"]]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "raw", "target", "private"):
        parser.add_argument(name, type=str if name == "target" else Path)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
