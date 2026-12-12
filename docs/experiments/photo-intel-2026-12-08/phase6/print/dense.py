"""Dense whole-frame agreement for geometrically verified print pairs.

Preserve the phase-five pair order. A is registered to B, so swapping them
can change the estimate. This reranker does not retrieve candidate pairs.
"""

import cv2
import numpy as np

_TILE = 32
_SHIFT = 2
_HALO = 3 + _SHIFT  # Gaussian radius and maximum local displacement


def _resize(image):
    """Reproduce the phase-five ORB input, including rounding and interpolation."""
    h, w = image.shape
    scale = 800 / max(h, w)
    if scale >= 1:
        return image
    return cv2.resize(image, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def _registration(a, b):
    # Same ordered matches, homography, and geometric gate as phase-five M2.
    # Its verifier discards H, so reproduce the fit here to retain that map.
    orb = cv2.ORB_create(nfeatures=1500)
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None or min(len(ka), len(kb)) < 8:
        return None, 0, 0.0
    matches = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
    good = [pair[0] for pair in matches if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]
    if len(good) < 8:
        return None, 0, 0.0
    src = np.float32([ka[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kb[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if matrix is None or mask is None or not np.isfinite(matrix).all():
        return None, 0, 0.0
    count = int(mask.sum())
    fraction = count / len(good)
    det = abs(float(np.linalg.det(matrix[:2, :2])))
    if count < 40 or fraction < 0.30 or not 0.2 <= det <= 5.0:
        return None, count, fraction
    return matrix, count, fraction


def _tile_ncc(tile, search):
    """Best signed correlation over integer shifts, or None for two bland tiles."""
    source = tile.astype(np.float64)
    source -= source.mean()
    norm = np.sqrt(np.sum(source * source))
    center = search[_SHIFT:-_SHIFT, _SHIFT:-_SHIFT]
    if norm < 5 * _TILE and center.std(dtype=np.float64) < 5:
        return None
    if norm < 2 * _TILE:
        return 0.0

    # Each window has 32² pixels. Its centered L2 norm is 32 times its
    # population SD. One-sided texture loss contributes a zero, not a skip.
    windows = np.lib.stride_tricks.sliding_window_view(search.astype(np.float64), tile.shape)
    windows = windows - windows.mean(axis=(-2, -1), keepdims=True)
    norms = np.sqrt(np.einsum("...ij,...ij->...", windows, windows))
    products = np.einsum("...ij,ij->...", windows, source)
    scores = np.divide(products, norm * norms, out=np.zeros_like(products), where=norms >= 2 * _TILE)
    return float(np.clip(scores.max(), -1, 1))


def _empty():
    return dict(score=0.0, support=0.0, tiles=0.0, tail=0.0, median=0.0, inliers=0.0, frac=0.0)


def _aligned(a, b, matrix):
    """Compute overlap and photometric evidence in the target coordinate system."""
    h, w = b.shape
    warped = cv2.warpPerspective(a.astype(np.float32), matrix, (w, h), flags=cv2.INTER_LINEAR)
    weights = cv2.warpPerspective(np.ones(a.shape, np.float32), matrix, (w, h), flags=cv2.INTER_LINEAR)
    valid = weights == 1.0
    a_blur = cv2.GaussianBlur(warped, (7, 7), 1.2)
    b_blur = cv2.GaussianBlur(b.astype(np.float32), (7, 7), 1.2)
    values = []
    for y in range((h % _TILE) // 2, h - _TILE + 1, _TILE):
        for x in range((w % _TILE) // 2, w - _TILE + 1, _TILE):
            right, bottom = x + _TILE, y + _TILE
            if min(x, y, w - right, h - bottom) < _HALO:
                continue
            if not valid[y - _HALO : bottom + _HALO, x - _HALO : right + _HALO].all():
                continue
            search = b_blur[y - _SHIFT : bottom + _SHIFT, x - _SHIFT : right + _SHIFT]
            value = _tile_ncc(a_blur[y:bottom, x:right], search)
            if value is not None:
                values.append(value)

    result = _empty()
    result.update(support=float(valid.mean()), tiles=float(len(values)))
    if len(values) >= 8:
        values.sort()
        tail = float(np.mean(values[: (len(values) + 9) // 10]))
        median = float(np.median(values))
        result.update(tail=tail, median=median, score=float(np.clip((2 * tail + median) / 3, 0, 1)))
    return result


def measure(a, b):
    """Score two nonempty 8-bit grayscale arrays. Missing geometric evidence scores zero.

    Support is the fraction of B covered by fully sampled A pixels before
    removing the halo. Tiles counts the textured patches in the usable area.
    """
    for image in (a, b):
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 2 or image.size == 0:
            raise ValueError("Expected two nonempty gray uint8 arrays")
        if min(image.shape) < 8 or 800 * min(image.shape) < 8 * max(image.shape):
            return _empty()
    a, b = _resize(a), _resize(b)
    matrix, count, fraction = _registration(a, b)
    result = _empty() if matrix is None else _aligned(a, b, matrix)
    result.update(inliers=float(count), frac=float(fraction))
    return result
