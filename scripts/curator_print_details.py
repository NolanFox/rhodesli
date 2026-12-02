"""Find shared print detail across frames or mounts, without identifying a sitter."""

from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.upload_staging import PIXEL_LIMIT


def detail(image, box):
    x0, y0, x1, y1 = box
    grey = cv2.GaussianBlur(image[y0:y1, x0:x1], (0, 0), 1.4)
    scale = 640 / max(grey.shape)
    size = tuple(max(1, round(side * scale)) for side in grey.shape[::-1])
    return cv2.resize(grey, size, interpolation=cv2.INTER_AREA if scale <= 1 else cv2.INTER_LINEAR)


def features(image):
    points, descriptors = cv2.SIFT_create(nfeatures=1500).detectAndCompute(image, None)
    return image.shape, points, descriptors


def register(first, second):
    return register_features(features(first), features(second))


def register_features(first, second):
    first_size, a, ad = first
    second_size, b, bd = second
    if min(len(a), len(b)) < 2:
        return {"suggest_copy_review": False, "mutual_matches": 0, "inliers": 0}, None

    def matched(left, right):
        pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(left, right, k=2)
        return {(m.queryIdx, m.trainIdx) for m, n in pairs if m.distance < 0.75 * n.distance}

    mutual = sorted(matched(ad, bd) & {(j, i) for i, j in matched(bd, ad)})
    report = {"suggest_copy_review": False, "mutual_matches": len(mutual), "inliers": 0}
    if len(mutual) < 3:
        return report, None
    xy = np.float32([a[i].pt for i, _ in mutual])
    uv = np.float32([b[j].pt for _, j in mutual])
    cv2.setRNGSeed(20261202)
    transform, mask = cv2.estimateAffinePartial2D(xy, uv, method=cv2.RANSAC, ransacReprojThreshold=3)
    if mask is None:
        return report, None
    keep = mask.ravel().astype(bool)
    count = int(keep.sum())
    report.update(inliers=count, inlier_fraction=count / len(mutual))
    coverage, quadrants = [], []
    for points, (h, w) in ((xy[keep], first_size), (uv[keep], second_size)):
        coverage.append(float(cv2.contourArea(cv2.convexHull(points))) / (h * w) if count >= 3 else 0)
        quadrants.append(len({(bool(x >= w / 2), bool(y >= h / 2)) for x, y in points}))
    # A shared frame can supply well-distributed correspondences of its own.
    # Count only correspondences inside the central half of both prints.
    central = np.ones(count, dtype=bool)
    for points, (h, w) in ((xy[keep], first_size), (uv[keep], second_size)):
        x, y = points.T
        central &= (x >= w / 4) & (x <= 3 * w / 4) & (y >= h / 4) & (y <= 3 * h / 4)
    report.update(
        central_inliers=int(central.sum()),
        crop_hull_fractions=coverage,
        occupied_quadrants=quadrants,
        suggest_copy_review=count >= 12
        and count / len(mutual) >= 0.60
        and min(coverage) >= 0.08
        and min(quadrants) >= 3,
    )
    return report, transform


@lru_cache(maxsize=32)
def source_features(path, _size, _mtime, _digest):
    try:
        with Image.open(path) as image:
            if min(image.size) < 32 or image.width * image.height > PIXEL_LIMIT:
                return None
            image.draft("L", (1600, 1600))
            display = ImageOps.exif_transpose(image)
            display.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            pixels = np.asarray(display.convert("L"))
        thumb = detail(pixels, (0, 0, pixels.shape[1], pixels.shape[0]))
        return features(thumb)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, cv2.error):
        return None


def print_distance(first, second):
    if first is None or second is None:
        return None
    result, _ = register_features(first, second)
    if result["suggest_copy_review"] and result["central_inliers"] >= 3:
        return 1 / result["inliers"]
    return None
