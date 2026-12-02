"""Evaluate internal tile edges on pinned, independently annotated Archival Faces fold 1."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

from core.ingest_inbox import generate_crop
from scripts.evaluate_detection_reviews import _clip, matched_regions
from scripts.rehearsals.archive_album.archival_faces import digest, page_counts, ratios, select, truth_boxes
from scripts.rehearsals.archive_album.compare_scrfd import scan
from scripts.rehearsals.archive_album.print_contrast import CONTROL_SHA, MODEL_SHA, REVIEW_SHA

FOLD_SHA = "0a6423c9b7c40d4f138b854ffac1054a8939784ce1bcdcde02d371c52a9dd318"
ARMS = ("whole", "tiles", "edge")
PAIRS = (("tiles", "whole"), ("edge", "whole"), ("edge", "tiles"))


def read_cases(archive, previous, controls):
    old = select(previous)
    excluded = {p.stem.split("__")[0] for p, _, _ in old}
    old_sha = {sha for _, _, sha in old}
    files = (archive / "ArchivalFaces/fold_1/images").iterdir()
    paths = [p.relative_to(archive) for p in files if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    members, cases = [], []
    for member in sorted(paths, key=lambda p: hashlib.sha256(p.as_posix().encode()).digest()):
        group = member.stem.split("__")[0]
        if group in excluded:
            continue
        excluded.add(group)
        label = member.parent.parent / "labels" / member.with_suffix(".txt").name
        photo, text = archive / member, archive / label
        sha = digest(photo)
        if sha in old_sha:
            raise ValueError("The new fold overlaps the previous image bytes.")
        members.append(
            dict(
                member=member.as_posix(),
                label=label.as_posix(),
                image_sha256=sha,
                label_sha256=digest(text),
                page=group,
            )
        )
        with Image.open(photo) as image:
            if image.getexif().get(274, 1) != 1:
                raise ValueError("Published rectangles require upright pixels.")
            cases.append((group, photo, sha, image.size, truth_boxes(text, *image.size), "archive"))
        if len(members) == 48:
            break
    fingerprint = hashlib.sha256((json.dumps(members, indent=2) + "\n").encode()).hexdigest()
    if fingerprint != FOLD_SHA:
        raise ValueError(f"Selection differs from the pre-inference freeze: {fingerprint}")
    manifest = controls / "inventory.json"
    if digest(manifest) != CONTROL_SHA or digest(controls / "blind-review.txt") != REVIEW_SHA:
        raise ValueError("The reviewed botanical controls changed.")
    for row in json.loads(manifest.read_text())["rows"]:
        photo = controls / f"{row['object']}.jpg"
        if digest(photo) != row["sha256"]:
            raise ValueError("A botanical control changed.")
        cases.append((str(row["object"]), photo, row["sha256"], tuple(row["display_size"]), [], "control"))
    return cases


class DetectionTrace:
    """Observe an incumbent scan without changing its inputs, scores or winners."""

    def __init__(self, detector):
        self.detector = detector
        self.calls = []

    def detect(self, image, **kwargs):
        boxes, landmarks = self.detector.detect(image, **kwargs)
        self.calls.append((image.shape[:2], boxes))
        return boxes, landmarks


def tile_origins(trace, size):
    width, height = size
    origins = {}
    windows = [
        (left, top, right, bottom)
        for top, bottom in ((0, height * 3 // 5), (height * 2 // 5, height))
        for left, right in ((0, width * 3 // 5), (width * 2 // 5, width))
    ]
    for (shape, boxes), window in zip(trace.calls[-4:], windows, strict=True):
        left, top, right, bottom = window
        if shape != (bottom - top, right - left):
            raise ValueError("Incumbent tile dimensions changed.")
        for x1, y1, x2, y2, score in boxes:
            key = (float(x1) + left, float(y1) + top, float(x2) + left, float(y2) + top, float(score))
            # Incumbent stable sorting keeps the first of exact score/box ties.
            origins.setdefault(key, window)
    return origins


def internal_edge(bounds, window, size):
    x1, y1, x2, y2 = bounds
    left, top, right, bottom = window
    width, height = size
    margin = max(2.0, 0.02 * min(x2 - x1, y2 - y1))
    return (
        (left > 0 and x1 - left <= margin)
        or (top > 0 and y1 - top <= margin)
        or (right < width and right - x2 <= margin)
        or (bottom < height and bottom - y2 <= margin)
    )


def score_case(detector, case, out):
    group, photo, sha, size, truth, kind = case
    image = cv2.imread(str(photo))
    if image is None or tuple(image.shape[1::-1]) != size:
        raise ValueError("Display and model sizes differ.")
    trace = DetectionTrace(detector)
    detection = scan(trace, image)
    started = perf_counter()
    origins = tile_origins(trace, size)
    whole, extra = detection["baseline"], detection["tile_additions"]
    for row in extra:
        row["window"] = origins[(*row["bounds"], row["score"])]
        row["internal_edge"] = internal_edge(row["bounds"], row["window"], size)
    edge_seconds = perf_counter() - started
    cards = whole + extra
    for i, row in enumerate(cards):
        name = generate_crop(dict(face_id=f"{sha[:16]}-{i}", filepath=photo, bbox=row["bounds"]), out)
        row["crop_sha256"] = None
        if name:
            with Image.open(out / name) as crop:
                crop.load()
                if min(crop.size) > 0:
                    row["crop_sha256"] = digest(out / name)
    policies = {
        "whole": list(range(len(whole))),
        "tiles": list(range(len(cards))),
        "edge": [i for i, row in enumerate(cards) if not row.get("internal_edge")],
    }
    page = dict(
        group=group,
        kind=kind,
        sha256=sha,
        size=size,
        truth=truth,
        cards=cards,
        empty_retry=detection["padding_retry"],
        whole_seconds=detection["baseline_seconds"],
        tiles_seconds=detection["extra_tile_seconds"],
        filter_seconds=edge_seconds,
    )
    for arm, indices in policies.items():
        boxes = [cards[i]["bounds"] for i in indices]
        clipped = [_clip(box, *size) for box in boxes]
        valid = [box for box in clipped if box[0] < box[2] and box[1] < box[3]]
        crop_sha = [cards[i]["crop_sha256"] for i in indices if cards[i]["crop_sha256"]]
        page[arm] = dict(
            indices=indices,
            matched=sorted(i for i, _ in matched_regions(truth, valid, 0.5)),
            counts=page_counts(truth, [dict(bbox=box) for box in boxes], size),
            invalid_bounds=len(clipped) - len(valid),
            invalid_crop=len(indices) - len(crop_sha),
            duplicate_crop=len(crop_sha) - len(set(crop_sha)),
            clipped=sum(a != b for a, b in zip(clipped, boxes)),
        )
    return page


def summarize(pages):
    archive = [p for p in pages if p["kind"] == "archive"]
    controls = [p for p in pages if p["kind"] == "control"]
    draws = np.random.default_rng(20261202).integers(len(archive), size=(4000, len(archive)))
    result = dict(fold_sha256=FOLD_SHA, control_sha256=CONTROL_SHA, model_sha256=MODEL_SHA, methods={}, comparisons={})
    samples = {}
    unmatched_per_page = {}
    for arm in ARMS:
        counts = np.array([p[arm]["counts"] for p in archive])
        tp, truth, cards, small, small_truth, duplicate = map(int, counts.sum(axis=0))
        seconds = [
            p["whole_seconds"]
            + (p["tiles_seconds"] if arm != "whole" else 0)
            + (p["filter_seconds"] if arm == "edge" else 0)
            for p in pages
        ]
        result["methods"][arm] = dict(
            matches=tp,
            truth=truth,
            cards=cards,
            unmatched=cards - tp,
            small_matches=small,
            small_truth=small_truth,
            duplicate_matchable=duplicate,
            control_cards=sum(p[arm]["counts"][2] for p in controls),
            historical_seconds=sum(s for s, p in zip(seconds, pages) if p["kind"] == "archive"),
            control_seconds=sum(s for s, p in zip(seconds, pages) if p["kind"] == "control"),
            **{
                key: sum(p[arm][key] for p in pages)
                for key in ("invalid_bounds", "invalid_crop", "duplicate_crop", "clipped")
            },
        )
        samples[arm] = ratios(counts[draws].sum(axis=1))
        unmatched_per_page[arm] = (counts[:, 2] - counts[:, 0])[draws].mean(axis=1)
    for new, old in PAIRS:
        retained = gained = lost = gained_small = lost_small = pages_changed = 0
        for p in archive:
            before, after = set(p[old]["matched"]), set(p[new]["matched"])
            small = {i for i, (x, y, r, b) in enumerate(p["truth"]) if min(r - x, b - y) <= 64}
            gained += len(after - before)
            lost += len(before - after)
            retained += len(before & after)
            gained_small += len((after - before) & small)
            lost_small += len((before - after) & small)
            pages_changed += before != after
        intervals = np.quantile(samples[new] - samples[old], [0.025, 0.975], axis=0).T.tolist()
        result["comparisons"][f"{new} minus {old}"] = dict(
            gained=gained,
            lost=lost,
            retained=retained,
            gained_small=gained_small,
            lost_small=lost_small,
            pages_changed=pages_changed,
            unmatched_per_page_95pct=np.quantile(
                unmatched_per_page[new] - unmatched_per_page[old], [0.025, 0.975]
            ).tolist(),
            paired_95pct=dict(zip(("precision", "recall", "small_recall"), intervals)),
        )
    result["source_counts"] = dict(
        archive=len(archive),
        controls=len(controls),
        archive_empty_retry=sum(p["empty_retry"] for p in archive),
        control_empty_retry=sum(p["empty_retry"] for p in controls),
    )
    result["pages_with_edge_rejections"] = sum(len(p["tiles"]["indices"]) != len(p["edge"]["indices"]) for p in archive)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "previous", "controls", "model", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--execute", action="store_true", help="Run the frozen comparison and write private receipts.")
    args = parser.parse_args()
    if digest(args.model) != MODEL_SHA:
        parser.error("Expected the pinned installed SCRFD detection module.")
    cases = read_cases(args.archive, args.previous, args.controls)
    if not args.execute:
        print(f"Verified {len(cases)} sources. Pass --execute to run the comparison.")
        return
    args.output.mkdir(parents=True, mode=0o700, exist_ok=False)
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    import onnxruntime as ort
    from insightface.model_zoo.model_zoo import ModelRouter

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    cv2.setNumThreads(1)
    detector = ModelRouter(str(args.model)).get_model(providers=["CPUExecutionProvider"], sess_options=options)
    if detector.taskname != "detection":
        raise ValueError("Expected a detection module.")
    detector.prepare(ctx_id=0, input_size=(640, 640), det_thresh=0.5, nms_thresh=0.4)
    scan(detector, cv2.imread(str(cases[0][1])))  # Untimed warm-up.
    pages = [score_case(detector, case, args.output / "crops") for case in cases]
    (args.output / "pages.json").write_text(json.dumps(pages) + "\n")
    (args.output / "aggregate.json").write_text(json.dumps(summarize(pages), indent=2) + "\n")


if __name__ == "__main__":
    main()
