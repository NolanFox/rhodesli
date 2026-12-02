"""Compare two localized print details for evidence of a shared photographic exposure."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from scripts.curator_similar import _signature, similarity_distance


def context_box(box, width, height):
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError("Provide a display-oriented rectangle inside the source.")
    dx, dy = (x1 - x0) / 2, (y1 - y0) / 2
    return (max(0, round(x0 - dx)), max(0, round(y0 - dy)), min(width, round(x1 + dx)), min(height, round(y1 + dy)))


def corners(shape, box):
    height, width = shape
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    positions = {(x, y) for x in (0, width - w) for y in (0, height - h)}
    return [(x, y, x + w, y + h) for x, y in sorted(positions) if x + w <= x0 or y + h <= y0 or x >= x1 or y >= y1]


def detail(image, box):
    x0, y0, x1, y1 = box
    grey = cv2.GaussianBlur(image[y0:y1, x0:x1], (0, 0), 1.4)
    scale = 640 / max(grey.shape)
    return cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale <= 1 else cv2.INTER_LINEAR)


def register(first, second):
    sift = cv2.SIFT_create(nfeatures=1500)
    a, ad = sift.detectAndCompute(first, None)
    b, bd = sift.detectAndCompute(second, None)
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
    for points, image in ((xy[keep], first), (uv[keep], second)):
        h, w = image.shape
        coverage.append(float(cv2.contourArea(cv2.convexHull(points))) / (h * w) if count >= 3 else 0)
        quadrants.append(len({(bool(x >= w / 2), bool(y >= h / 2)) for x, y in points}))
    report.update(
        crop_hull_fractions=coverage,
        occupied_quadrants=quadrants,
        suggest_copy_review=count >= 12
        and count / len(mutual) >= 0.60
        and min(coverage) >= 0.08
        and min(quadrants) >= 3,
    )
    return report, transform


def _clothing_patch(image, box):
    # Normalize the paper detail relative to each independently located portrait.
    # Start all samples below the supplied face rectangle, including the translation halo.
    x0, y0, x1, y1 = box
    width, height = x1 - x0, y1 - y0
    xs = x0 + np.arange(-4, 168, dtype=np.float32) * width / 160
    ys = y1 + np.arange(1, 134, dtype=np.float32) * height / 240
    if xs[0] < 0 or ys[0] < 0 or xs[-1] >= image.shape[1] or ys[-1] >= image.shape[0]:
        return None
    mx, my = np.meshgrid(xs, ys)
    sampled = cv2.remap(image, mx, my, cv2.INTER_LINEAR)
    return cv2.GaussianBlur(sampled, (0, 0), 1.6).astype("float32")


def _correlation(a, b):
    a, b = a - np.mean(a), b - np.mean(b)
    norm = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.sum(a * b) / norm) if norm else 0.0


def clothing_registration(images, boxes):
    """Use one side of a printed garment to align and the other side to verify."""
    a, b = (_clothing_patch(im, box) for im, box in zip(images, boxes, strict=True))
    if a is None or b is None:
        return {"suggest_copy_review": False, "reason": "garment region outside source"}
    # Both search windows stay below the nominated face. Fit with the left half only.
    y, h, x, w, halo = 16, 85, 17, 68, 15
    template = a[y : y + h, x : x + w]
    window = b[y - halo : y + h + halo, x - halo : x + w + halo]
    if np.std(template) < 3 or np.std(window) < 3:
        return {"suggest_copy_review": False, "reason": "garment lacks contrast"}
    surface = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, (dx, dy) = cv2.minMaxLoc(surface)
    dx, dy = dx - halo, dy - halo
    right_x = x + w
    first, second = (a[y : y + h, right_x : right_x + w], b[y + dy : y + dy + h, right_x + dx : right_x + dx + w])
    # Gradients use adjacent pixels entirely inside the held-out half.
    gradient = _correlation(
        np.concatenate([np.diff(first, axis=0).ravel(), np.diff(first, axis=1).ravel()]),
        np.concatenate([np.diff(second, axis=0).ravel(), np.diff(second, axis=1).ravel()]),
    )
    return {
        "suggest_copy_review": score >= 0.70 and gradient >= 0.50,
        "fit_luminance_ncc": score,
        "held_garment_gradient_ncc": gradient,
        "translation_xy": [dx, dy],
    }


def run(paths, boxes, comparison=None):
    inputs, crops, regions, signatures, digests = [], [], [], [], []
    for path, box in zip(paths, boxes, strict=True):
        digest = sha256(path.read_bytes()).hexdigest()
        digests.append(digest)
        info = path.stat()
        signatures.append(_signature(path, info.st_size, info.st_mtime_ns, digest))
        with Image.open(path) as raw:
            image = np.asarray(ImageOps.exif_transpose(raw).convert("L"))
        region = context_box(box, image.shape[1], image.shape[0])
        inputs.append(image)
        regions.append(region)
        crops.append(detail(image, region))
    if digests[0] == digests[1]:
        raise ValueError("Inputs are byte-identical. Use ordinary duplicate detection.")
    positive, transform = register(*crops)
    controls = []
    for i in (0, 1):
        for box in corners(inputs[i].shape, regions[i]):
            check, _ = register(detail(inputs[i], box), crops[1 - i])
            # Move the original reference rectangle by the measured corner offset.
            sx, sy = box[0] - regions[i][0], box[1] - regions[i][1]
            shifted = [v + (sx if j % 2 == 0 else sy) for j, v in enumerate(boxes[i])]
            garment = clothing_registration([inputs[i], inputs[1 - i]], [shifted, boxes[1 - i]])
            controls.append(dict(side=i, box=box, garment=garment, **check))
    if comparison:
        if comparison.exists():
            raise FileExistsError(comparison)
        a, b = crops
        if transform is None:
            raise ValueError("No crop transform is available for display.")
        mapped = cv2.warpAffine(a, transform, (b.shape[1], b.shape[0]))
        # Matched intensity edges appear grey. Offset edges show their source color.
        panel = np.hstack(
            [cv2.cvtColor(mapped, cv2.COLOR_GRAY2RGB), cv2.cvtColor(b, cv2.COLOR_GRAY2RGB), np.dstack([mapped, b, b])]
        )
        Image.fromarray(panel).save(comparison, format="PNG")
    return {
        "schema": "rhodesli-print-registration/1",
        "opencv": cv2.__version__,
        "sha256": digests,
        "contexts": regions,
        "whole_scan_suggested": similarity_distance(*signatures) is not None,
        "nominated_pair": positive,
        "garment": clothing_registration(inputs, boxes),
        "nonoverlap_controls": controls,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--first-box", type=int, nargs=4, required=True)
    parser.add_argument("--second-box", type=int, nargs=4, required=True)
    parser.add_argument("--comparison", type=Path, help="Optional private aligned print-detail PNG")
    args = parser.parse_args()
    print(json.dumps(run([args.first, args.second], [args.first_box, args.second_box], args.comparison), indent=2))
