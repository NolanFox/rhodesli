"""Offline reproduction of preselected historical portrait panels.

Run as python -m scripts.rehearsals.historical_retrieval.run SOURCE_DIR OUTPUT.
SOURCE_DIR contains the pinned input files for the selected panel.
"""

import argparse
import csv
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

from core.ingest_inbox import extract_faces
from scripts.evaluate_review_retrieval import DISPLAY_DISTANCE


MODEL_HASHES = {
    "det_10g.onnx": "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91",
    "w600k_r50.onnx": "4c06341c33c2ca1f86781dab0e829f88ad5b64be9fba56e56bc9ebdefc619e43",
}


def verify(path, expected):
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Content differs from frozen source: {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--panel",
        choices=("civil_war", "civil_war_extension", "barnes_siblings", "clara_barton", "rkd_figures"),
        default="civil_war",
    )
    args = parser.parse_args()
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    with Path(__file__).with_name(f"{args.panel}.tsv").open(encoding="utf-8", newline="") as handle:
        items = list(csv.DictReader(handle, delimiter="\t"))
    for name, digest in MODEL_HASHES.items():
        verify(Path.home() / ".insightface/models/buffalo_l" / name, digest)
    for item in items:
        verify(args.source_dir / item["file"], item["sha256"])

    started = time.monotonic()
    vectors, detections = {}, {}
    with tempfile.TemporaryDirectory() as temporary:
        for item in items:
            key = item["capture"]
            # A lossless RGB transport gives the canonical decoder the same path for GIF and JPEG.
            png = Path(temporary) / f"{key}.png"
            with Image.open(args.source_dir / item["file"]) as image:
                image.convert("RGB").save(png)
            faces, _, _ = extract_faces(png)
            detections[key] = len(faces)
            if len(faces) == 1:
                vectors[key] = faces[0]["mu"]
    distances = {
        key: {other: float(np.linalg.norm(vec - candidate)) for other, candidate in vectors.items()}
        for key, vec in vectors.items()
    }
    gallery = [item for item in items if item["role"] == "gallery"]
    rankings = []
    for probe in (item for item in items if item["role"] == "probe"):
        available = distances.get(probe["capture"], {})
        mate_in_gallery = any(g["person"] == probe["person"] for g in gallery)
        for remove_mate in ((False, True) if mate_in_gallery else (False,)):
            candidates = [
                (available[g["capture"]], g["person"])
                for g in gallery
                if g["capture"] in available and not (remove_mate and g["person"] == probe["person"])
            ]
            candidates.sort()
            # Equal distances share the lower, conservative rank.
            correct = next((d for d, name in candidates if name == probe["person"]), None)
            rank = sum(d <= correct for d, _ in candidates) if correct is not None else None
            rankings.append({
                "probe": probe["capture"], "mate_withheld": remove_mate, "true_rank": rank,
                "displayed": bool(candidates and candidates[0][0] < DISPLAY_DISTANCE),
            })
    result = {
        "source": args.panel, "display_distance_exclusive": DISPLAY_DISTANCE,
        "models": MODEL_HASHES, "detected_face_counts": detections, "distances": distances,
        "rankings": rankings, "inference_and_ranking_seconds": round(time.monotonic() - started, 3),
    }
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    main()
