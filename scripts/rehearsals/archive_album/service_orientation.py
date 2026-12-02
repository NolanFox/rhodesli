"""Paired detection-only service replay on tagged derivatives of the frozen Archival Faces sample."""

import argparse
import asyncio
import hashlib
import io
import json
import math
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageOps, features
from starlette.datastructures import Headers, UploadFile

from scripts.rehearsals.archive_album.archival_faces import DIGEST, digest, page_counts, select, truth_boxes
from scripts.rehearsals.archive_album.compare_scrfd import load_detector


def tagged_bytes(displayed, orientation):
    """Write one quarter-turned stored raster; EXIF instructs a viewer how to put it back."""
    rotation = {6: Image.Transpose.ROTATE_90, 8: Image.Transpose.ROTATE_270}[orientation]
    metadata = Image.Exif()
    metadata[274] = orientation
    data = io.BytesIO()
    displayed.transpose(rotation).save(data, format="JPEG", quality=95, subsampling=0, exif=metadata)
    return data.getvalue()


def displayed_box(bounds, stored_size, orientation):
    x1, y1, x2, y2 = bounds
    width, height = stored_size
    if orientation == 6:
        return [height - y2, x1, height - y1, x2]
    if orientation == 8:
        return [y1, width - x2, y2, width - x1]
    raise ValueError("Choose a quarter-turn EXIF orientation.")


def background_corner(size, truth):
    """First fixed corner square with a guard band clear of every published box."""
    w, h = size
    side = min(w, h) // 3
    if side < 24:
        return None
    margin = max(8, math.ceil(min(w, h) * 0.025))
    for y in (0, h - side):
        for x in (0, w - side):
            if all(
                b[2] <= x - margin or b[0] >= x + side + margin or b[3] <= y - margin or b[1] >= y + side + margin
                for b in truth
            ):
                return x, y, x + side, y + side
    return None


class DetectionOnly:
    """The real service serializer reads vector fields. Supply empty arrays and never load recognition."""

    def __init__(self, detector):
        self.detector = detector

    def get(self, bgr):
        boxes, _ = self.detector.detect(bgr, max_num=0, metric="default")
        return [
            SimpleNamespace(bbox=b[:4], det_score=b[4], normed_embedding=np.empty(0), embedding=np.empty(0))
            for b in boxes
        ]


async def service(data, *, old_decode=False):
    # Loading main first registers the service router.
    from ml_service import main  # noqa: F401
    from ml_service.detect import detect_and_embed

    upload = UploadFile(io.BytesIO(data), filename="scan.jpg", headers=Headers({"content-type": "image/jpeg"}))
    decoder = patch.object(ImageOps, "exif_transpose", lambda image: image) if old_decode else nullcontext()
    with decoder:
        response = await detect_and_embed(upload, _token="local-replay")
    size = response["image_size"]
    return (
        [row["bbox"] for row in response["faces"]],
        [size["width"], size["height"]],
        response["processing_time_ms"],
    )


async def replay(items, model, output):
    from ml_service import main  # noqa: F401
    from ml_service import detect

    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    detector = DetectionOnly(load_detector(model))
    rows = []
    with patch.object(detect, "get_face_analyzer", return_value=detector):
        await service(items[0][0].read_bytes())  # untimed warm-up
        for idx, (photo, label, source_hash) in enumerate(items):
            original = photo.read_bytes()
            with Image.open(io.BytesIO(original)) as opened:
                if opened.getexif().get(274, 1) != 1:
                    raise ValueError("The published source must be upright.")
                image = opened.convert("RGB")
                if ImageOps.exif_transpose(opened).convert("RGB").tobytes() != image.tobytes():
                    raise ValueError("The two decoders disagree on an upright control.")
            truth = truth_boxes(label, *image.size)
            orientation = (6, 8)[idx % 2]
            tagged = tagged_bytes(image, orientation)
            with Image.open(io.BytesIO(tagged)) as encoded:
                stored_size = encoded.size
                if ImageOps.exif_transpose(encoded).size != image.size:
                    raise ValueError("Tag and published displayed dimensions disagree.")
            row = {
                "source_sha256": source_hash,
                "label_sha256": digest(label),
                "orientation": orientation,
                "tagged_sha256": hashlib.sha256(tagged).hexdigest(),
                "methods": {},
            }
            for policy, data in (("original", original), ("stored", tagged), ("displayed", tagged)):
                old = policy == "stored"
                boxes, size, ms = await service(data, old_decode=old)
                if size != list(stored_size if old else image.size):
                    raise ValueError("Unexpected dimensions returned by the service decoder.")
                if old:
                    boxes = [displayed_box(b, stored_size, orientation) for b in boxes]
                counts = page_counts(truth, [{"bbox": b} for b in boxes], image.size)
                row["methods"][policy] = {"counts": counts, "milliseconds": ms, "displayed_boxes": boxes}
            crop = background_corner(image.size, truth)
            if crop:
                data = tagged_bytes(image.crop(crop), orientation)
                row["control"] = {"bounds": crop, "sha256": hashlib.sha256(data).hexdigest()}
                for policy in ("stored", "displayed"):
                    boxes, _, _ = await service(data, old_decode=policy == "stored")
                    row["control"][policy] = len(boxes)
            rows.append(row)

    result = {
        "sample_sha256": DIGEST,
        "model_sha256": digest(model),
        "pillow": Image.__version__,
        "libjpeg": features.version_codec("jpg"),
        "images": len(rows),
        "methods": {},
        "controls": {},
    }
    counts = {}
    for policy in ("original", "stored", "displayed"):
        matrix = counts[policy] = np.array([row["methods"][policy]["counts"] for row in rows])
        tp, truth, proposed, small, small_truth, dup = map(int, matrix.sum(axis=0))
        result["methods"][policy] = {
            "matched": tp,
            "truth": truth,
            "proposals": proposed,
            "small_matched": small,
            "small_truth": small_truth,
            "duplicate_proposals": dup,
            "seconds": round(sum(row["methods"][policy]["milliseconds"] for row in rows) / 1000, 3),
        }
    controls = [row["control"] for row in rows if "control" in row]
    for policy in ("stored", "displayed"):
        result["controls"][policy] = {
            "eligible": len(controls),
            "with_proposals": sum(c[policy] > 0 for c in controls),
            "proposals": sum(c[policy] for c in controls),
        }
    draws = np.random.default_rng(20261202).integers(len(rows), size=(4000, len(rows)))
    recall_delta = (counts["displayed"][:, 0] - counts["stored"][:, 0])[draws].sum(axis=1) / counts["stored"][:, 1][
        draws
    ].sum(axis=1)
    result["paired_recall_delta_95pct"] = np.quantile(recall_delta, [0.025, 0.975]).tolist()
    for name, payload in (("aggregate", result), ("private-pages", rows)):
        (output / (name + ".json")).write_text(json.dumps(payload, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=Path.home() / ".insightface/models/buffalo_l/det_10g.onnx")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    items = select(args.root)
    output = args.output.resolve()
    if output.exists() or any((p / ".git").exists() for p in output.parents):
        parser.error("Choose a new output directory outside Git.")
    if digest(args.model) != "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91":
        parser.error("This comparison requires the pinned det_10g weights.")
    if args.execute:
        print(json.dumps(asyncio.run(replay(items, args.model, output)), indent=2))
    else:
        print(f"Verified {len(items)} source images and labels. Use --execute for local CPU scoring.")


if __name__ == "__main__":
    main()
