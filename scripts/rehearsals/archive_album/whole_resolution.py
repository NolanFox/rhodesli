"""Compare added full-resolution and corner-tile detection on disjoint Archival Faces pages."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from scripts.evaluate_detection_reviews import _clip, matched_regions
from scripts.rehearsals.archive_album.archival_faces import digest, page_counts, ratios, truth_boxes
from scripts.rehearsals.archive_album.compare_regions import OVERLAP, iou, unique_tiles
from scripts.rehearsals.archive_album.compare_scrfd import _proposals, scan
from scripts.rehearsals.archive_album.print_contrast import CONTROL_SHA, MODEL_SHA, REVIEW_SHA

FOLD_SHA = "ea4ae2ee262318bfd9a59b40eba8d3ef5d3f333b6f46cb70eec0bdabe04c59f8"
ARMS = ("whole", "tiles", "large")


def cases(inputs, controls):
    manifest = inputs / "holdout.json"
    if digest(manifest) != FOLD_SHA:
        raise ValueError("Expected the frozen fold 2 manifest.")
    rows = []
    for row in json.loads(manifest.read_text()):
        source = inputs / "archival-faces" / row["member"]
        label = inputs / "archival-faces" / row["label"]
        if digest(source) != row["image_sha256"] or digest(label) != row["label_sha256"]:
            raise ValueError("A held image or annotation changed.")
        with Image.open(source) as image:
            if image.getexif().get(274, 1) != 1:
                raise ValueError("The annotation requires upright input.")
            rows.append((source, row["page"], True, row["image_sha256"], image.size, truth_boxes(label, *image.size)))
    if len(rows) != 48 or len({r[1] for r in rows}) != 48:
        raise ValueError("Expected 48 independent source pages.")
    if digest(controls / "inventory.json") != CONTROL_SHA or digest(controls / "blind-review.txt") != REVIEW_SHA:
        raise ValueError("Expected the 12 previously reviewed Met controls.")
    for r in json.loads((controls / "inventory.json").read_text())["rows"]:
        source = controls / f"{r['object']}.jpg"
        if digest(source) != r["sha256"]:
            raise ValueError("A control image changed.")
        rows.append((source, str(r["object"]), False, r["sha256"], tuple(r["display_size"]), []))
    return rows


class CheckedSession:
    """Observe every actual ONNX feed and verify its three output grids, including landmarks."""

    def __init__(self, session):
        self.session = session
        self.expected = 640
        self.feeds = []

    def run(self, outputs, feed):
        size = self.expected
        if next(iter(feed.values())).shape != (1, 3, size, size):
            raise ValueError("The model did not receive the requested detector input.")
        result = self.session.run(outputs, feed)
        anchors = [2 * (size // stride) ** 2 for stride in (8, 16, 32)]
        expected = [(n, width) for width in (1, 4, 10) for n in anchors]
        if [array.shape for array in result] != expected:
            raise ValueError("The model's output grids differ from the requested input.")
        self.feeds.append(size)
        return result


class AtSize:
    def __init__(self, detector, size):
        self.detector, self.size = detector, size
        self.cpu_ends = []

    def detect(self, image, **kwargs):
        self.detector.session.expected = self.size
        result = self.detector.detect(image, input_size=(self.size, self.size), **kwargs)
        self.cpu_ends.append(process_time())
        return result


def additions(whole, extra):
    return [r for r in unique_tiles(extra) if all(iou(r["bounds"], b["bounds"]) < OVERLAP for b in whole)]


def run_page(detector, row, large_first):
    path, page, historical, sha, size, truth = row
    bgr = cv2.imread(str(path))
    if bgr is None or tuple(bgr.shape[1::-1]) != size:
        raise ValueError("Detector and displayed source dimensions differ.")
    detector.session.feeds.clear()
    standard, large = AtSize(detector, 640), AtSize(detector, 1280)
    for arm in ("large", "tiles") if large_first else ("tiles", "large"):
        wall, cpu = perf_counter(), process_time()
        if arm == "large":
            raw = _proposals(large, bgr)
            extra_wall, extra_cpu = perf_counter() - wall, process_time() - cpu
        else:
            base = scan(standard, bgr)
            tile_wall, tile_cpu = perf_counter() - wall, process_time() - cpu
            whole_cpu = standard.cpu_ends[int(base["padding_retry"])] - cpu
    wall, cpu = perf_counter(), process_time()
    extra = additions(base["baseline"], raw)
    extra_wall += perf_counter() - wall
    extra_cpu += process_time() - cpu
    whole = base["baseline"]
    timings = {
        "whole": (base["baseline_seconds"], whole_cpu),
        "tiles": (tile_wall, tile_cpu),
        "large": (base["baseline_seconds"] + extra_wall, whole_cpu + extra_cpu),
    }
    receipt = dict(
        page=page,
        historical=historical,
        sha256=sha,
        truth=truth,
        size=size,
        retry=base["padding_retry"],
        feeds=detector.session.feeds.copy(),
        large_first=large_first,
    )
    for arm, cards in (("whole", whole), ("tiles", whole + base["tile_additions"]), ("large", whole + extra)):
        boxes = [c["bounds"] for c in cards]
        clipped = [_clip(b, *size) for b in boxes]
        valid = [b for b in clipped if b[2] > b[0] and b[3] > b[1]]
        receipt[arm] = dict(
            cards=cards,
            counts=page_counts(truth, [dict(bbox=b) for b in boxes], size),
            matched=sorted(i for i, _ in matched_regions(truth, valid, 0.5)),
            invalid=len(boxes) - len(valid),
            clipped=sum(a != b for a, b in zip(boxes, clipped)),
            wall=timings[arm][0],
            cpu=timings[arm][1],
        )
    if receipt["feeds"].count(640) != 5 + base["padding_retry"] or receipt["feeds"].count(1280) != 1:
        raise ValueError("An expected detector pass was missing or repeated.")
    return receipt


def verify_crops(pages, inputs, output):
    """Run the actual private crop writer once per distinct box on each source."""
    from core.ingest_inbox import generate_crop

    for page, (path, _, _, sha, _, _) in zip(pages, inputs, strict=True):
        seen = {}
        for arm in ARMS:
            hashes = []
            for card in page[arm]["cards"]:
                bounds = tuple(card["bounds"])
                if bounds not in seen:
                    name = generate_crop(dict(face_id=f"{sha[:16]}-{len(seen)}", filepath=path, bbox=bounds), output)
                    crop_hash = None
                    if name:
                        with Image.open(output / name) as crop:
                            crop.load()
                            if min(crop.size) > 0:
                                crop_hash = digest(output / name)
                    seen[bounds] = crop_hash
                hashes.append(seen[bounds])
            page[arm]["invalid_crops"] = hashes.count(None)
            valid = [value for value in hashes if value]
            page[arm]["duplicate_crops"] = len(valid) - len(set(valid))


def summary(rows):
    archive = [r for r in rows if r["historical"]]
    controls = [r for r in rows if not r["historical"]]
    draws = np.random.default_rng(20261202).integers(len(archive), size=(4000, len(archive)))
    methods, compared, samples = {}, {}, {}
    for arm in ARMS:
        counts = np.array([r[arm]["counts"] for r in archive])
        matched, truth, cards, small, small_truth, dups = map(int, counts.sum(axis=0))
        samples[arm] = ratios(counts[draws].sum(axis=1))
        methods[arm] = dict(
            matched=matched,
            truth=truth,
            cards=cards,
            small=small,
            small_truth=small_truth,
            duplicates=dups,
            unmatched=cards - matched,
            invalid=sum(r[arm]["invalid"] for r in rows),
            invalid_crops=sum(r[arm]["invalid_crops"] for r in rows),
            duplicate_crops=sum(r[arm]["duplicate_crops"] for r in rows),
            clipped=sum(r[arm]["clipped"] for r in rows),
            controls=sum(len(r[arm]["cards"]) for r in controls),
            archive_wall=sum(r[arm]["wall"] for r in archive),
            archive_cpu=sum(r[arm]["cpu"] for r in archive),
            controls_wall=sum(r[arm]["wall"] for r in controls),
            controls_cpu=sum(r[arm]["cpu"] for r in controls),
        )
    for new, old in (("tiles", "whole"), ("large", "whole"), ("large", "tiles")):
        totals = dict(gained=0, lost=0, retained=0, gained_small=0, lost_small=0, pages_gained=0, pages_lost=0)
        paired_counts = []
        for r in archive:
            a, b = (set(r[k]["matched"]) for k in (new, old))
            small = {i for i, (x, y, X, Y) in enumerate(r["truth"]) if min(X - x, Y - y) <= 64}
            totals["gained"] += len(a - b)
            totals["lost"] += len(b - a)
            totals["retained"] += len(a & b)
            totals["gained_small"] += len((a - b) & small)
            totals["lost_small"] += len((b - a) & small)
            totals["pages_gained"] += len(a) > len(b)
            totals["pages_lost"] += len(a) < len(b)
            c = len(r[new]["cards"]) - len(r[old]["cards"])
            net = len(a) - len(b)
            paired_counts.append([net, len(a & small) - len(b & small), c, c - net])
        paired = np.asarray(paired_counts)
        names = ("matched", "small", "cards", "unmatched")
        if old == "whole":
            net_faces, net_small, added_cards, _ = map(int, paired.sum(axis=0))
            totals["added_cards"] = added_cards
            totals["net_matches_per_added_card"] = net_faces / added_cards if added_cards else None
            totals["net_small_per_added_card"] = net_small / added_cards if added_cards else None
        totals["mean_per_page"] = dict(zip(names, paired.mean(axis=0).tolist()))
        totals["per_page_ci"] = dict(
            zip(names, np.quantile(paired[draws].mean(axis=1), [0.025, 0.975], axis=0).T.tolist())
        )
        totals["paired_ci"] = dict(
            zip(
                ("precision", "recall", "small_recall"),
                np.quantile(samples[new] - samples[old], [0.025, 0.975], axis=0).T.tolist(),
            )
        )
        compared[f"{new} minus {old}"] = totals
    return dict(
        manifest=FOLD_SHA,
        model=MODEL_SHA,
        historical=len(archive),
        controls=len(controls),
        historical_empty_retries=sum(r["retry"] for r in archive),
        control_empty_retries=sum(r["retry"] for r in controls),
        methods=methods,
        comparisons=compared,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for field in ("inputs", "controls", "model", "output"):
        cli.add_argument("--" + field, required=True, type=Path)
    cli.add_argument("--execute", action="store_true")
    args = cli.parse_args()
    if digest(args.model) != MODEL_SHA:
        cli.error("Choose the pinned local SCRFD weights.")
    rows = cases(args.inputs, args.controls)
    if not args.execute:
        print(f"Verified {len(rows)} sources.")
        return
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.environ["NO_ALBUMENTATIONS_UPDATE"] = "1"
    import onnxruntime as ort
    from insightface.model_zoo.model_zoo import ModelRouter

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    # ONNX metadata describes 640 output grids statically. Check real outputs instead.
    options.log_severity_level = 3
    cv2.setNumThreads(1)
    detector = ModelRouter(str(args.model)).get_model(providers=["CPUExecutionProvider"], sess_options=options)
    if detector.taskname != "detection" or list(detector.session.get_providers()) != ["CPUExecutionProvider"]:
        raise ValueError("Expected the installed detection-only CPU model.")
    detector.prepare(ctx_id=0, input_size=(640, 640), det_thresh=0.5, nms_thresh=0.4)
    detector.session = CheckedSession(detector.session)
    blank = np.zeros((113, 211, 3), np.uint8)
    for side in (640, 1280):
        AtSize(detector, side).detect(blank)
    pages = [run_page(detector, row, i % 2 == 1) for i, row in enumerate(rows)]
    verify_crops(pages, rows, args.output / "crops")
    (args.output / "pages.json").write_text(json.dumps(pages) + "\n")
    (args.output / "aggregate.json").write_text(json.dumps(summary(pages), indent=2) + "\n")


if __name__ == "__main__":
    main()
