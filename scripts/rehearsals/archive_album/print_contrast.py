"""Compare fixed lightness equalization against untreated historical print scans on a local CPU."""

import argparse
import json
import os
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

from scripts.evaluate_detection_reviews import _clip, matched_regions
from scripts.rehearsals.archive_album.archival_faces import DIGEST, digest, page_counts, ratios, select, truth_boxes
from scripts.rehearsals.archive_album.compare_scrfd import _proposals

MODEL_SHA = "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91"
CONTROL_SHA = "c509e1d3d4b1df82377bc62a18826d3f01d1debc629547a65b3dd44ea4d68715"
REVIEW_SHA = "9a3bfb7653af3421540c488a09a88b8fbc3e43348d0824159871e505b7f2189d"
ARMS = ("untreated", "clahe")


def inputs(root, controls):
    cases = []
    for photo, label, sha in select(root):
        with Image.open(photo) as source:
            if source.getexif().get(274, 1) != 1:
                raise ValueError("Published boxes require upright source pixels.")
            cases.append((photo, sha, source.size, truth_boxes(label, *source.size), photo.stem.split("__")[0]))
    if len(set(case[4] for case in cases)) != 48 or sum(len(case[3]) for case in cases) != 219:
        raise ValueError("Expected the pinned 48 distinct pages and 219 reviewed faces.")
    manifest = controls / "inventory.json"
    if digest(manifest) != CONTROL_SHA or digest(controls / "blind-review.txt") != REVIEW_SHA:
        raise ValueError("The Met controls or their existing visual review changed.")
    for row in json.loads(manifest.read_text())["rows"]:
        photo = controls / f"{row['object']}.jpg"
        if digest(photo) != row["sha256"]:
            raise ValueError("A Met control image changed.")
        cases.append((photo, row["sha256"], tuple(row["display_size"]), [], str(row["object"])))
    return cases


def whole_frame(detector, bgr):
    regions = _proposals(detector, bgr)
    if regions:
        return regions, False
    height, width = bgr.shape[:2]
    dx, dy = int(width * 0.4), int(height * 0.4)
    padded = cv2.copyMakeBorder(bgr, dy, dy, dx, dx, cv2.BORDER_CONSTANT, value=(128, 128, 128))
    return _proposals(detector, padded, -dx, -dy), True


def score(cases, model):
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    import onnxruntime as ort
    from insightface.model_zoo.model_zoo import ModelRouter

    cv2.setNumThreads(1)
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    detector = ModelRouter(str(model)).get_model(providers=["CPUExecutionProvider"], sess_options=options)
    if detector.taskname != "detection":
        raise ValueError("Expected the installed detection module.")
    detector.prepare(ctx_id=0, input_size=(640, 640), det_thresh=0.5, nms_thresh=0.4)
    enhancer = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    whole_frame(detector, cv2.imread(str(cases[0][0])))  # Untimed warm-up.
    pages = []
    for index, (photo, sha, size, truth, group) in enumerate(cases):
        original = cv2.imread(str(photo))
        if original is None or tuple(original.shape[1::-1]) != size:
            raise ValueError("Source decoding differs from pinned displayed dimensions.")
        page = {"group": group, "sha256": sha, "size": size, "truth": truth}
        for arm in ARMS if index % 2 == 0 else reversed(ARMS):
            started = perf_counter()
            bgr = original
            if arm == "clahe":
                lab = cv2.cvtColor(original, cv2.COLOR_BGR2LAB)
                lab[:, :, 0] = enhancer.apply(lab[:, :, 0])
                bgr = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
            proposals, retry = whole_frame(detector, bgr)
            seconds = perf_counter() - started
            raw = [row["bounds"] for row in proposals]
            clipped = [_clip(box, *size) for box in raw]
            valid = [box for box in clipped if box[0] < box[2] and box[1] < box[3]]
            paired = matched_regions(truth, valid, 0.50)
            counts = page_counts(truth, [{"bbox": box} for box in raw], size)
            page[arm] = {
                "proposals": proposals,
                "matched": sorted(i for i, _ in paired),
                "counts": counts,
                "seconds": seconds,
                "empty_retry": retry,
                "invalid": len(raw) - len(valid),
                "clipped": sum(a != b for a, b in zip(raw, clipped)),
            }
        pages.append(page)
    return pages


def measure_print_contrast(pages, cases):
    for page, (photo, sha, _, truth, _) in zip(pages, cases, strict=True):
        if page["sha256"] != sha:
            raise ValueError("The scored image differs from the pinned source.")
        if truth:
            lightness = cv2.cvtColor(cv2.imread(str(photo)), cv2.COLOR_BGR2LAB)[:, :, 0]
            low, high = np.percentile(lightness, [10, 90])
            page["original_lightness_span"] = float(high - low)


def summarize(pages):
    positives = [p for p in pages if p["truth"]]
    controls = [p for p in pages if not p["truth"]]
    draws = np.random.default_rng(20261202).integers(len(positives), size=(4000, len(positives)))
    samples = {}
    totals = {}
    for arm in ARMS:
        values = np.array([p[arm]["counts"] for p in positives])
        matches, truth, proposals, small, small_truth, duplicates = map(int, values.sum(axis=0))
        totals[arm] = {
            "matches": matches,
            "truth": truth,
            "proposals": proposals,
            "unmatched": proposals - matches,
            "small_matches": small,
            "small_truth": small_truth,
            "duplicates": duplicates,
            "pages_with_match": sum(bool(p[arm]["matched"]) for p in positives),
            "seconds": sum(p[arm]["seconds"] for p in positives),
            "empty_retries": sum(p[arm]["empty_retry"] for p in positives),
            "invalid": sum(p[arm]["invalid"] for p in positives),
            "clipped": sum(p[arm]["clipped"] for p in positives),
            "control_proposals": sum(len(p[arm]["proposals"]) for p in controls),
            "control_empty_retries": sum(p[arm]["empty_retry"] for p in controls),
        }
        samples[arm] = ratios(values[draws].sum(axis=1))
    gains = losses = small_gains = small_losses = improved = declined = switched = 0
    for p in positives:
        old, new = (set(p[arm]["matched"]) for arm in ARMS)
        little = {i for i, (x, y, x2, y2) in enumerate(p["truth"]) if min(x2 - x, y2 - y) <= 64}
        gains += len(new - old)
        losses += len(old - new)
        small_gains += len((new - old) & little)
        small_losses += len((old - new) & little)
        improved += len(new) > len(old)
        declined += len(new) < len(old)
        switched += old != new
    low_contrast = sorted(positives, key=lambda p: (p["original_lightness_span"], p["sha256"]))[:12]
    subgroup = {
        arm: dict(
            zip(
                ("matches", "truth", "proposals", "small_matches", "small_truth", "duplicates"),
                map(int, np.sum([p[arm]["counts"] for p in low_contrast], axis=0)),
            )
        )
        for arm in ARMS
    }
    subgroup["lightness_span_range"] = [p["original_lightness_span"] for p in (low_contrast[0], low_contrast[-1])]
    return {
        "historical": totals,
        "lowest_contrast_quarter": subgroup,
        "gained_faces": gains,
        "lost_faces": losses,
        "gained_small": small_gains,
        "lost_small": small_losses,
        "improved_pages": improved,
        "declined_pages": declined,
        "pages_with_changed_assignments": switched,
        "paired_95pct": dict(
            zip(
                ("precision", "recall", "small_recall"),
                np.quantile(samples["clahe"] - samples["untreated"], [0.025, 0.975], axis=0).T.tolist(),
            )
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("controls", type=Path)
    parser.add_argument("--model", type=Path, default=Path.home() / ".insightface/models/buffalo_l/det_10g.onnx")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    cases = inputs(args.archive, args.controls)
    if digest(args.model) != MODEL_SHA:
        parser.error("Use the verified full SCRFD model.")
    output = args.output.resolve()
    if output.exists() or any((p / ".git").exists() for p in output.parents):
        parser.error("Choose a new output directory outside Git.")
    if not args.execute:
        print(f"Verified {len(cases)} inputs and the local detector. Add --execute to score.")
        return
    pages = score(cases, args.model)
    measure_print_contrast(pages, cases)
    result = dict(
        summarize(pages),
        archive_sha256=DIGEST,
        control_sha256=CONTROL_SHA,
        control_review_sha256=REVIEW_SHA,
        model_sha256=MODEL_SHA,
        opencv=cv2.__version__,
        onnxruntime=version("onnxruntime"),
        insightface=version("insightface"),
    )
    output.mkdir(mode=0o700, parents=True)
    (output / "private-pages.json").write_text(json.dumps(pages, indent=2) + "\n")
    (output / "aggregate.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
