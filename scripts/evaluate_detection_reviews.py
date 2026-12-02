#!/usr/bin/env python3
"""Score detection and crop coverage against reviewed boxes in an authorized workspace."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.optimize import linear_sum_assignment

from scripts.compare_ml_embeddings import compute_iou


def _box(value):
    if (
        not isinstance(value, list)
        or len(value) != 4
        or not all(type(point) in (int, float) and math.isfinite(point) for point in value)
        or value[0] >= value[2]
        or value[1] >= value[3]
    ):
        raise ValueError("Expected four ordered, finite pixel coordinates.")
    return value


def _clip(box, width, height):
    return [
        max(0, min(width, box[0])),
        max(0, min(height, box[1])),
        max(0, min(width, box[2])),
        max(0, min(height, box[3])),
    ]


def matched_regions(truth, predicted, threshold):
    """Pair truth and proposal indices, maximizing qualifying matches before IoU."""
    if not truth or not predicted:
        return []
    iou = np.array([[compute_iou(box, candidate) for candidate in predicted] for box in truth])
    # A single qualifying match outweighs the sum of all IoU tie-breakers.
    reward = np.where(iou >= threshold, 1 + iou / (min(iou.shape) + 1), 0)
    rows, guides = linear_sum_assignment(reward, maximize=True)
    return [(int(i), int(j)) for i, j in zip(rows, guides) if reward[i, j] > 0]


def _workspace_file(root, relative_path):
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Image and crop references must stay in the benchmark workspace.")
    return path


def _verify_source(root, case, width, height):
    path = _workspace_file(root, case["image"])
    with path.open("rb") as image_file:
        if hashlib.file_digest(image_file, "sha256").hexdigest() != case["sha256"]:
            raise ValueError("A reviewed source does not match its approved SHA-256.")
    with Image.open(path) as image:
        if ImageOps.exif_transpose(image).size != (width, height):
            raise ValueError("Reviewed coordinates must use the source's displayed dimensions.")


def _crop_status(root, crop):
    if not crop:
        return "missing"
    path = _workspace_file(root, crop)
    try:
        with Image.open(path) as image:
            image.load()
            return "decoded"
    except FileNotFoundError:
        return "missing"
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return "unreadable"


def evaluate_detection_reviews(manifest_path: Path, threshold: float) -> dict:
    if not 0 < threshold <= 1:
        raise ValueError("Choose an IoU threshold above zero and at most one.")
    workspace = manifest_path.resolve().parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "rhodesli-detection-review/1" or not manifest.get("approval_ref", "").strip():
        raise ValueError("An approved, versioned human detection benchmark is required.")
    cases = manifest.get("images", [])
    if not cases:
        raise ValueError("The detection benchmark contains no images.")

    hashes = set()
    groups = set()
    totals = dict.fromkeys(
        (
            "reviewed_images",
            "unresolved_images",
            "truth_regions",
            "proposals",
            "matches",
            "clipped_proposals",
            "invalid_proposals",
            "decoded_crops",
            "missing_crops",
            "unreadable_crops",
        ),
        0,
    )
    for case in cases:
        digest = case.get("sha256", "")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or digest in hashes:
            raise ValueError("Each case needs a distinct digest so exact duplicate bytes do not inflate coverage.")
        hashes.add(digest)
        status = case.get("review_status")
        if status == "unresolved":
            totals["unresolved_images"] += 1
            continue
        if status != "human_reviewed" or not case.get("review_ref", "").strip() or not case.get("capture_group"):
            raise ValueError("Each scored image needs human review provenance and a capture group.")
        width, height = case["size"]
        if type(width) is not int or type(height) is not int or width < 1 or height < 1:
            raise ValueError("Reviewed images need positive integer dimensions.")
        _verify_source(workspace, case, width, height)
        groups.add(case["capture_group"])
        totals["reviewed_images"] += 1
        truth = [_box(row) for row in case["truth"]]
        if any(_clip(box, width, height) != box for box in truth):
            raise ValueError("Human-reviewed regions must fit inside the source image.")
        totals["truth_regions"] += len(truth)
        proposals = []
        for candidate in case["proposals"]:
            totals["proposals"] += 1
            totals[_crop_status(workspace, candidate.get("crop")) + "_crops"] += 1
            try:
                box = _box(candidate["bbox"])
            except ValueError:
                totals["invalid_proposals"] += 1
                continue
            clipped = _clip(box, width, height)
            totals["clipped_proposals"] += int(clipped != box)
            if clipped[0] >= clipped[2] or clipped[1] >= clipped[3]:
                totals["invalid_proposals"] += 1
                continue
            proposals.append(clipped)
        totals["matches"] += len(matched_regions(truth, proposals, threshold))

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None

    matches = totals["matches"]
    false_positives = totals["proposals"] - matches
    return {
        "schema": "rhodesli-detection-metrics/1",
        "iou_threshold": threshold,
        "reviewed_capture_groups": len(groups),
        **totals,
        "unmatched_truth_regions": totals["truth_regions"] - matches,
        "false_positive_proposals": false_positives,
        "precision": ratio(matches, totals["proposals"]),
        "recall": ratio(matches, totals["truth_regions"]),
        "false_positives_per_reviewed_image": ratio(false_positives, totals["reviewed_images"]),
        "decoded_crop_rate": ratio(totals["decoded_crops"], totals["proposals"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--iou", type=float, default=0.5)
    args = parser.parse_args()
    try:
        score = evaluate_detection_reviews(args.manifest, args.iou)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(score, indent=2))


if __name__ == "__main__":
    main()
