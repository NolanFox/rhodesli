"""Pair formation and fixed no-reference legibility scores. No inference or model files."""

import math

import cv2
import numpy as np
from scipy.stats import rankdata


def resize(gray):
    method = cv2.INTER_AREA if gray.shape[0] > 112 else cv2.INTER_LINEAR
    return cv2.resize(np.asarray(gray, np.float64), (112, 112), interpolation=method)


def scores(patch):
    image = cv2.GaussianBlur(patch, (0, 0), 1.0)
    dx = cv2.Sobel(image, cv2.CV_64F, 1, 0)
    dy = cv2.Sobel(image, cv2.CV_64F, 0, 1)

    def local(z):
        return cv2.blur(z, (7, 7))[3:-3, 3:-3]

    xx, yy, xy = local(dx * dx), local(dy * dy), local(dx * dy)
    return {
        "L": float(cv2.Laplacian(patch, cv2.CV_64F).var()),
        "G": float(np.hypot(xx - yy, 2 * xy).mean()),
        "trace": float((xx + yy).mean()),
        "smooth": float(cv2.Laplacian(image, cv2.CV_64F).var()),
    }


def pairs(rows, rng, maximum=72):
    """Select without replacement. Each input row must already represent a distinct photo."""
    if not rows:
        return []
    l_rank, g_rank = (rankdata([r[k] for r in rows]) / len(rows) for k in ("L", "G"))
    sizes = [math.floor(math.log2(r["size"])) for r in rows]
    eligible = [
        (i, j)
        for i in range(len(rows))
        for j in range(len(rows))
        if sizes[i] == sizes[j] and l_rank[i] >= 0.5 and l_rank[i] - l_rank[j] >= 0.1 and g_rank[j] - g_rank[i] >= 0.1
    ]
    rng.shuffle(eligible)
    used, selected = set(), []
    for i, j in eligible:
        if i in used or j in used:
            continue
        used.update((i, j))
        selected.append((i, j))
        if len(selected) >= maximum:
            break
    return selected
