"""Known whole-frame geometry and two estimators with the same geometric gate."""

import cv2
import numpy as np

METHODS = ("orb", "sift")
CONDITIONS = ("light", "severe")


def resize_reference(gray):
    """Phase-five resize, preserving aspect ratio and avoiding upsampling."""
    height, width = gray.shape
    scale = 800 / max(height, width)
    if scale >= 1:
        return gray
    return cv2.resize(gray, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)


def corners(shape):
    height, width = shape
    return np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32)


def rescan(reference, index, condition):
    """Return the grayscale query and the four source points used to generate it."""
    j = CONDITIONS.index(condition)
    rng = np.random.Generator(np.random.PCG64(2026121400 + 2 * index + j))
    side, degrees, jitter, size, gamma, contrast, quality = (
        ((0.86, 0.94), (1, 4), 0.012, (0.80, 0.95), (0.90, 1.10), (0.92, 1.08), (78, 92)),
        ((0.54, 0.68), (12, 22), 0.045, (0.68, 0.82), (0.70, 1.35), (0.75, 1.25), (45, 70)),
    )[j]
    height, width = reference.shape
    extents = np.array([width - 1, height - 1], np.float64)
    f = rng.uniform(*side)
    angle = np.deg2rad(rng.uniform(*degrees)) * (2 * int(rng.integers(0, 2)) - 1)
    c, s = np.cos(angle), np.sin(angle)
    points = (corners((2, 2)).astype(np.float64) - 0.5) * f * extents
    points = points @ np.array([[c, -s], [s, c]]).T
    points += rng.uniform(-jitter, jitter, (4, 2)) * extents
    points *= min(1.0, float(np.min(extents / np.ptp(points, axis=0))))
    points -= points.min(axis=0)
    # After a tight fit, rounding can leave a tiny negative span of slack.
    slack = extents - np.ptp(points, axis=0)
    if (slack < -1e-9).any():
        raise ArithmeticError("Quadrilateral exceeded reference bounds")
    points += rng.uniform(0, 1, 2) * np.maximum(slack, 0)
    truth = points.astype(np.float32)

    q = rng.uniform(*size)
    shape = (round(q * height), round(q * width))
    matrix = cv2.getPerspectiveTransform(truth, corners(shape))
    warped = cv2.warpPerspective(
        reference, matrix, shape[::-1], flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    g = rng.uniform(*gamma)
    k = rng.uniform(*contrast)
    tone = np.clip(((warped.astype(np.float64) / 255) ** g - 0.5) * k + 0.5, 0, 1)
    level = int(rng.integers(quality[0], quality[1] + 1))
    ok, encoded = cv2.imencode(".jpg", (tone * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, level])
    if not ok:
        raise RuntimeError("Synthetic JPEG encoding failed")
    query = cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)
    if query is None or query.shape != shape:
        raise RuntimeError("Synthetic JPEG decoding failed")
    return query, truth


def back_project(matrix, shape):
    """Return finite inverse corner coordinates or abstain on an undefined map."""
    if matrix is None or not np.isfinite(matrix).all():
        return None
    try:
        inverse = np.linalg.inv(matrix)
    except np.linalg.LinAlgError:
        return None
    with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
        xyw = np.column_stack((corners(shape), np.ones(4))) @ inverse.T
        if not np.isfinite(xyw).all() or np.any(xyw[:, 2] == 0):
            return None
        points = xyw[:, :2] / xyw[:, 2:]
    return points.tolist() if np.isfinite(points).all() else None


class Estimator:
    def __init__(self, method):
        if method not in METHODS:
            raise ValueError("Unknown method")
        self.method = method
        self.detector = cv2.ORB_create(nfeatures=1500) if method == "orb" else cv2.SIFT_create(nfeatures=1500)
        self.matcher = cv2.BFMatcher(cv2.NORM_HAMMING if method == "orb" else cv2.NORM_L2)

    def features(self, image):
        keypoints, desc = self.detector.detectAndCompute(image, None)
        if desc is None or len(keypoints) < 8:
            return None
        if self.method == "sift":
            desc = np.sqrt(desc / np.maximum(desc.sum(axis=1, keepdims=True), 1e-12))
        return np.float32([key.pt for key in keypoints]), desc

    def fit(self, reference, query, shape):
        """Estimate reference → query and transfer query corners back to the original."""
        cv2.setRNGSeed(20261213)
        if reference is None or query is None:
            return None
        a, da = reference
        b, db = query
        pairs = self.matcher.knnMatch(da, db, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
        if len(good) < 8:
            return None
        src = a[[m.queryIdx for m in good]].reshape(-1, 1, 2)
        dst = b[[m.trainIdx for m in good]].reshape(-1, 1, 2)
        matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        if matrix is None or mask is None or not np.isfinite(matrix).all():
            return None
        inliers = int(mask.sum())
        det = abs(float(np.linalg.det(matrix[:2, :2])))
        if inliers < 40 or inliers / len(good) < 0.30 or not 0.2 <= det <= 5.0:
            return None
        return back_project(matrix, shape)


def compare(index, reference, features, next_features, estimators):
    """Each row is a paired unit for the bootstrap. No derivative is written."""
    row = {"index": index, "shape": list(reference.shape), "null": {}}
    for condition in CONDITIONS:
        query, truth = rescan(reference, index, condition)
        result = {"truth": truth.tolist(), "shape": list(query.shape)}
        for name, estimator in estimators.items():
            target = estimator.features(query)
            result[name] = estimator.fit(features[name], target, query.shape)
            if condition == "severe":
                row["null"][name] = estimator.fit(next_features[name], target, query.shape) is not None
        row[condition] = result
    return row
