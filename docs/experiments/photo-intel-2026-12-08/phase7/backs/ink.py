"""Rank scans by sparse marks on paper. This score is not a probability.

Light-toned fronts, diagrams, scratches and printer marks may rank high.
Faint pencil, heavy writing, dark paper and heavily cropped scans may rank
low. A score cannot establish the side of a print, its contents or a pairing.
"""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def score(path: Path) -> float:
    """Read one scan in memory, requesting a reduced grayscale JPEG decode."""
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    with Image.open(path) as image:
        # Request the largest decoder reduction that retains a 640px long side.
        factor = max(1, max(image.size) // 640)
        image.draft("L", tuple(max(1, dim // factor) for dim in image.size))
        image.thumbnail((640, 640), Image.Resampling.LANCZOS)
        return _ink_on_paper(np.asarray(image.convert("L")))


def _ink_on_paper(gray: np.ndarray) -> float:
    if min(gray.shape) < 32:
        return 0.0
    # Discount scanner edges. A pale, quiet background should occupy much of
    # the page even if a few patches are full of strokes.
    dy, dx = (max(1, n // 25) for n in gray.shape)
    page = np.ascontiguousarray(gray[dy:-dy, dx:-dx])
    smooth = cv2.GaussianBlur(page, (3, 3), 0.65)
    tone = cv2.blur(smooth, (17, 17))
    grain = cv2.blur(cv2.absdiff(smooth, tone), (17, 17))
    paper = np.mean((tone >= 135) & (grain <= 6))
    tonal_range = np.percentile(tone, 90) - np.percentile(tone, 10)
    flatness = (0.05 + 0.95 * paper) ** 2 / (1 + (tonal_range / 55) ** 2)

    # A closing fills narrow dark gaps. Require local contrast on a relatively
    # light field, then discount dense texture even if it looks like ink.
    closed = cv2.morphologyEx(smooth, cv2.MORPH_CLOSE, np.ones((13, 13), np.uint8))
    marks = (closed >= 125) & (cv2.subtract(closed, smooth) >= 18)
    density = marks.mean()
    _, _, stats, _ = cv2.connectedComponentsWithStats(marks.astype(np.uint8), connectivity=8)
    support = 0
    for _, _, w, h, area in stats[1:]:
        # Avoid isolated flecks, solid blocks and long straight rules.
        if area >= 14 and min(w, h) >= 3 and max(w, h) <= 14 * min(w, h) and area < 0.82 * w * h:
            support += min(int(area), 0.004 * page.size)
    strokes = support / page.size
    signal = strokes / (strokes + 0.003)
    return float(flatness * signal / (1 + (density / 0.085) ** 2))
