"""Compare installed Rhodesli face detectors on pinned museum scans, entirely on the local CPU."""

import argparse
import hashlib
import json
from importlib.metadata import version
import os
import platform
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps

from scripts.rehearsals.archive_album.compare_regions import OVERLAP, iou, is_small, unique_tiles
from scripts.rehearsals.archive_album.museum_intake import read_catalog


MODELS = {"det_10g": "buffalo_l/det_10g.onnx", "det_500m": "buffalo_sc/det_500m.onnx"}


def load_detector(path):
    """Load the detection module by local filename. Do not load an embedding model."""
    path = Path(path).resolve(strict=True)
    if path.name not in {Path(relative).name for relative in MODELS.values()}:
        raise ValueError("Choose the installed det_10g or det_500m detection module.")
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    from insightface.model_zoo import get_model

    detector = get_model(str(path), download=False, providers=["CPUExecutionProvider"])
    if detector.taskname != "detection":
        raise ValueError("A face-detection model is required.")
    detector.prepare(ctx_id=0, input_size=(640, 640), det_thresh=0.5, nms_thresh=0.4)
    return detector


def _proposals(detector, image, dx=0, dy=0):
    rows, _landmarks = detector.detect(image, max_num=0, metric="default")
    return [
        {"bounds": [float(x1) + dx, float(y1) + dy, float(x2) + dx, float(y2) + dy], "score": float(score)}
        for x1, y1, x2, y2, score in rows
    ]


def scan(detector, image):
    """Run incumbent whole/padded detection plus four tiles on a displayed BGR image."""
    import cv2

    height, width = image.shape[:2]
    if min(width, height) < 5:
        raise ValueError("The four-tile comparison requires images at least five pixels on each side.")
    started = perf_counter()
    baseline = _proposals(detector, image)
    retried = not baseline
    if retried:
        dx, dy = int(width * 0.4), int(height * 0.4)
        padded = cv2.copyMakeBorder(image, dy, dy, dx, dx, cv2.BORDER_CONSTANT, value=(128, 128, 128))
        baseline = _proposals(detector, padded, -dx, -dy)
    whole_done = perf_counter()

    tiles = []
    for top, bottom in ((0, height * 3 // 5), (height * 2 // 5, height)):
        for left, right in ((0, width * 3 // 5), (width * 2 // 5, width)):
            tiles.extend(_proposals(detector, image[top:bottom, left:right], left, top))
    distinct = unique_tiles(tiles)
    # The shadow policy preserves every original card, even if a tile has a higher score.
    additions = [row for row in distinct if all(iou(row["bounds"], b["bounds"]) < OVERLAP for b in baseline)]
    return {
        "baseline": baseline,
        "tile_additions": additions,
        "padding_retry": retried,
        "tile_proposals": len(tiles),
        "tile_suppressed": len(tiles) - len(distinct),
        "tile_matches_baseline": len(distinct) - len(additions),
        "baseline_seconds": whole_done - started,
        "extra_tile_seconds": perf_counter() - whole_done,
    }


def _digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def run(inventory, records, models, output):
    import cv2
    import onnxruntime
    from core.ingest_inbox import generate_crop

    result = {
        "schema": "rhodesli-scrfd-comparison/1",
        "images": len(records),
        "reviewed_images": 0,
        "inventory_sha256": _digest(inventory),
        "system": platform.platform(),
        "opencv": cv2.__version__,
        "insightface": version("insightface"),
        "onnxruntime": onnxruntime.__version__,
        "models": {},
    }
    for variant, model_path in models.items():
        started = perf_counter()
        detector = load_detector(model_path)
        load_seconds = perf_counter() - started
        first = cv2.imread(str(inventory.parent / next(iter(records))))
        if first is None:
            raise ValueError("The first source image could not be decoded.")
        scan(detector, first)
        rows = []
        for index, (name, entry) in enumerate(records.items()):
            path = inventory.parent / name
            image = cv2.imread(str(path))
            if image is None or list(image.shape[1::-1]) != entry["dimensions"]:
                raise ValueError("OpenCV displayed dimensions differ from the pinned inventory.")
            row = scan(detector, image)
            row.update(source_sha256=entry["sha256"], size=entry["dimensions"])
            for k, box in enumerate(row["baseline"] + row["tile_additions"]):
                crop_dir = output / variant / "crops"
                bounds = box["bounds"]
                x1, y1, x2, y2 = bounds
                h, w = image.shape[:2]
                box["invalid"] = max(0, x1) >= min(w, x2) or max(0, y1) >= min(h, y2)
                box["clipped"] = x1 < 0 or y1 < 0 or x2 > w or y2 > h
                crop = generate_crop({"face_id": f"{index}-{k}", "filepath": path, "bbox": bounds}, crop_dir)
                box["crop"] = str((crop_dir / crop).relative_to(output)) if crop else None
                box["decoded"] = bool(crop and cv2.imread(str(crop_dir / crop)) is not None)
            rows.append(row)
        with (output / f"{variant}-private-proposals.json").open("x") as file:
            json.dump(rows, file, indent=2)
        totals = result["models"][variant] = {
            "sha256": _digest(model_path),
            "bytes": model_path.stat().st_size,
            "load_seconds": round(load_seconds, 3),
            **{
                key: sum(row[key] for row in rows)
                for key in ("padding_retry", "tile_proposals", "tile_suppressed", "tile_matches_baseline")
            },
            **{key: round(sum(row[key] for row in rows), 3) for key in ("baseline_seconds", "extra_tile_seconds")},
        }
        for policy in ("baseline", "tile_additions"):
            boxes = [box for row in rows for box in row[policy]]
            totals[policy] = {
                "proposals": len(boxes),
                "images": sum(bool(row[policy]) for row in rows),
                "small": sum(map(is_small, boxes)),
                **{key: sum(box[key] for box in boxes) for key in ("invalid", "clipped", "decoded")},
            }
        del detector
    (output / "aggregate.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="Pinned Cleveland Museum of Art CC0 inventory.")
    parser.add_argument("--models", type=Path, default=Path.home() / ".insightface/models")
    parser.add_argument("--output", type=Path, required=True, help="New private directory outside any checkout.")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    inventory = args.inventory.resolve()
    _, records = read_catalog(inventory)
    if len(records) > 30:
        parser.error("Choose at most 30 historical photographs per run.")
    models = {name: args.models / path for name, path in MODELS.items()}
    if not all(path.is_file() for path in models.values()):
        parser.error("Both detector files must already exist locally.")
    for name, record in records.items():
        with Image.open(inventory.parent / name) as photo:
            if (
                photo.format != "JPEG"
                or max(photo.size) > 8000
                or photo.width * photo.height > 4_000_000
                or list(ImageOps.exif_transpose(photo).size) != record["dimensions"]
            ):
                parser.error("Choose bounded JPEG derivatives with pinned displayed dimensions.")
    output = args.output.resolve()
    if output.exists() or any((p / ".git").exists() for p in output.parents):
        parser.error("Choose a new private output directory outside Git.")
    if not args.execute:
        print(f"Validated {len(records)} photos. Use --execute for the local comparison.")
        return
    output.mkdir(mode=0o700, parents=True)
    print(json.dumps(run(inventory, records, models, output), indent=2))


if __name__ == "__main__":
    main()
