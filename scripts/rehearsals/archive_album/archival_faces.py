"""Replay the frozen public Archival Faces detection comparison with installed CPU models."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from core.ingest_inbox import generate_crop
from scripts.compare_ml_embeddings import compute_iou
from scripts.evaluate_detection_reviews import _clip, evaluate_detection_reviews, matched_regions
from scripts.rehearsals.archive_album.compare_scrfd import MODELS, load_detector, scan


DIGEST = "33c113261d6d70773c8ea8c387a102bde2039c2f9879d2335b6b30844cbf9466"
REFERENCE = "Vaško et al., Archival Faces v1.0, doi:10.5281/zenodo.15077975, CC BY-NC 4.0"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def select(root):
    folder = root / "ArchivalFaces/fold_0/images"
    photos = sorted(
        folder.glob("*.jpg"), key=lambda p: hashlib.sha256(p.relative_to(root).as_posix().encode()).digest()
    )[:48]
    fingerprint = hashlib.sha256()
    items = []
    for photo in photos:
        label = folder.parent / "labels" / (photo.stem + ".txt")
        sha = digest(photo)
        fingerprint.update(f"{photo.relative_to(root).as_posix()}\t{sha}\t{digest(label)}\n".encode())
        items.append((photo, label, sha))
    if fingerprint.hexdigest() != DIGEST:
        raise ValueError("The selected sources or annotations differ from the pinned 48-image sample.")
    return items


def truth_boxes(label, width, height):
    boxes = []
    for line in label.read_text().splitlines():
        values = line.split()
        if len(values) != 20 or float(values[0]) != 0:
            raise ValueError("Expected one YOLO face and five annotated landmarks per row.")
        x, y, w, h = map(float, values[1:5])
        bounds = [(x - w / 2) * width, (y - h / 2) * height, (x + w / 2) * width, (y + h / 2) * height]
        # Decimal rounding in the publisher's normalised coordinates.
        if min(bounds[0:2]) < -0.01 or bounds[2] > width + 0.01 or bounds[3] > height + 0.01 or w <= 0 or h <= 0:
            raise ValueError("Invalid published rectangle.")
        boxes.append(_clip(bounds, width, height))
    return boxes


def page_counts(truth, predictions, size):
    boxes = [_clip(row["bbox"], *size) for row in predictions]
    valid = [box for box in boxes if box[0] < box[2] and box[1] < box[3]]
    pairs = matched_regions(truth, valid, 0.5)
    matched_truth = {i for i, _ in pairs}
    matched_boxes = {j for _, j in pairs}
    small = {i for i, (x1, y1, x2, y2) in enumerate(truth) if min(x2 - x1, y2 - y1) <= 64}
    duplicate = sum(
        any(compute_iou(box, t) >= 0.5 for t in truth) for j, box in enumerate(valid) if j not in matched_boxes
    )
    return [len(pairs), len(truth), len(boxes), len(matched_truth & small), len(small), duplicate]


def ratios(counts):
    tp, truth, proposed, small_tp, small_truth, _ = counts.T
    return np.column_stack((tp / proposed, tp / truth, small_tp / small_truth))


def bootstrap(runs):
    # The same page draws compare all policies. Keep whole pages together.
    pages = sorted(next(iter(runs.values())))
    draws = np.random.default_rng(20261202).integers(len(pages), size=(4000, len(pages)))
    samples = {key: ratios(np.array([rows[page] for page in pages])[draws].sum(axis=1)) for key, rows in runs.items()}

    def limits(values):
        return dict(
            zip(("precision", "recall", "small_recall"), np.quantile(values, [0.025, 0.975], axis=0).T.tolist())
        )

    return {
        "intervals": {key: limits(value) for key, value in samples.items()},
        "paired_differences": {
            f"{a} minus {b}": limits(samples[a] - samples[b])
            for a, b in (
                ("det_10g+tiles", "det_10g"),
                ("det_500m+tiles", "det_500m"),
                ("det_500m", "det_10g"),
                ("det_500m+tiles", "det_10g+tiles"),
            )
        },
    }


def evaluate(items, output, models):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    sources = output / "sources"
    sources.mkdir()
    cases = []
    for index, (photo, label, sha) in enumerate(items):
        name = f"{index:02d}.jpg"
        target = sources / name
        shutil.copyfile(photo, target)
        with Image.open(target) as image:
            size = list(image.size)
            if image.getexif().get(274, 1) != 1:
                raise ValueError("Published boxes require upright source pixels.")
        cases.append(
            {
                "review_status": "human_reviewed",
                "review_ref": f"{REFERENCE} / {label.name}",
                "capture_group": photo.stem.split("__")[0],
                "sha256": sha,
                "size": size,
                "image": "sources/" + name,
                "truth": truth_boxes(label, *size),
            }
        )
    groups = {}
    result = {"sample_sha256": DIGEST, "methods": {}, "model_sha256": {}}
    for model, relative in MODELS.items():
        path = models / relative
        result["model_sha256"][model] = digest(path)
        detector = load_detector(path)
        scan(detector, cv2.imread(str(output / cases[0]["image"])))  # unmeasured warm-up
        policies = {model: [], model + "+tiles": []}
        seconds = dict.fromkeys(policies, 0.0)
        for i, case in enumerate(cases):
            photo = output / case["image"]
            detection = scan(detector, cv2.imread(str(photo)))
            props = []
            for j, proposal in enumerate(detection["baseline"] + detection["tile_additions"]):
                crop_dir = output / model / "crops"
                name = generate_crop({"face_id": f"{i}-{j}", "filepath": photo, "bbox": proposal["bounds"]}, crop_dir)
                props.append(
                    {"bbox": proposal["bounds"], "crop": str((crop_dir / name).relative_to(output)) if name else None}
                )
            policies[model].append(dict(case, proposals=props[: len(detection["baseline"])]))
            policies[model + "+tiles"].append(dict(case, proposals=props))
            seconds[model] += detection["baseline_seconds"]
            seconds[model + "+tiles"] += detection["baseline_seconds"] + detection["extra_tile_seconds"]
        for key, images in policies.items():
            manifest = output / (key + ".json")
            manifest.write_text(
                json.dumps({"schema": "rhodesli-detection-review/1", "approval_ref": REFERENCE, "images": images})
            )
            stats = evaluate_detection_reviews(manifest, 0.5)
            pages = groups[key] = {}
            for case in images:
                counts = page_counts(case["truth"], case["proposals"], case["size"])
                page = case["capture_group"]
                pages[page] = np.array(counts) + pages.get(page, 0)
            tp, truth, proposed, small_tp, small_truth, dup = map(int, np.sum(list(pages.values()), axis=0))
            assert (tp, truth, proposed) == (stats["matches"], stats["truth_regions"], stats["proposals"])
            result["methods"][key] = dict(
                stats,
                small_matches=small_tp,
                small_truth=small_truth,
                duplicate_proposals=dup,
                detector_seconds=round(seconds[key], 3),
            )
        del detector
    result.update(bootstrap(groups))
    (output / "aggregate.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Directory containing the publisher's ArchivalFaces/fold_0 tree")
    parser.add_argument("--models", type=Path, default=Path.home() / ".insightface/models")
    parser.add_argument("--output", required=True, type=Path, help="New private result directory outside Git")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    items = select(args.root)
    output = args.output.resolve()
    if output.exists() or any((p / ".git").exists() for p in output.parents):
        parser.error("Choose a new output directory outside a checkout.")
    if args.execute:
        result = evaluate(items, output, args.models)
        print(json.dumps(result, indent=2))
    else:
        print(f"Verified {len(items)} pinned images and labels. Add --execute to score on the local CPU.")


if __name__ == "__main__":
    main()
