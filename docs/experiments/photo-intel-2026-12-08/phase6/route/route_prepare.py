"""Prepare private whole-image routing sheets only after the protocol freeze.

Run with RAW_DIR M2_PAIRS_JSON PRIVATE_ROUTE_DIR. Keep the key and all real
images outside the repository. Only the aggregate frame report can be published.
"""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "print"))
import packet  # noqa: E402

EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
SAMPLE_SEED = 20261221
PACKET_SEED = 26122191


def check_freeze(directory):
    spec = (HERE / "PROTOCOL.md").read_bytes()
    if spec != (directory / "PROTOCOL.md").read_bytes():
        raise ValueError("Public and private protocols differ")
    digest = hashlib.sha256(spec).hexdigest()
    entries = (directory / "PROTOCOL.sha256").read_text().strip().splitlines()
    if not entries or entries[-1].split()[:2] != [digest, "PROTOCOL.md"]:
        raise ValueError("Coordinator freeze does not match this protocol")
    return digest


def decode(path):
    with Image.open(path) as src:
        im = ImageOps.exif_transpose(src).convert("RGB")
        size = tuple(max(1, round(800 * n / max(im.size))) for n in im.size)
        return np.asarray(im.resize(size, Image.Resampling.LANCZOS))


def tone(rgb):
    luminance = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    chroma = float((rgb.max(axis=2) - rgb.min(axis=2)).mean())
    return float((luminance >= 185).mean()) * max(0.0, 1 - chroma / 80)


def line_support(ink):
    """Count repeated glyph runs and measure ink supported by long rules."""
    width = ink.shape[1]
    _, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    w, h, area = stats[:, 2], stats[:, 3], stats[:, 4]
    glyph = (w >= 2) & (w <= 40) & (h >= 3) & (h <= 40) & (area >= 5) & (area <= 900)
    glyph[0] = False
    closed = cv2.morphologyEx(glyph[labels].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 21), np.uint8))
    runs = cv2.connectedComponentsWithStats(closed, connectivity=8)[2][1:]
    w, h = runs[:, 2], runs[:, 3]
    n = np.count_nonzero((w >= 0.20 * width) & (h >= 5) & (h <= 48) & (w >= 3 * h))
    kernel = np.ones((1, max(12, math.ceil(0.22 * width))), np.uint8)
    rules = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
    return int(n), int(cv2.countNonZero(rules))


def structure(rgb, tonal):
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    lines, rules = line_support(ink)
    rotated_lines, rotated_rules = line_support(cv2.rotate(ink, cv2.ROTATE_90_CLOCKWISE))
    text = min(1.0, max(lines, rotated_lines) / 6)
    support = min(1.0, (rules + rotated_rules) / (1.5 * sum(ink.shape)))
    return 0.25 * tonal + 0.55 * text + 0.20 * support


def frame(root, flags):
    paths = sorted(
        p for p in root.iterdir()
        if p.suffix.lower() in EXTENSIONS and not p.is_symlink() and p.is_file()
    )
    pairs = {tuple(sorted([row["a"], row["b"]])) for row in flags}
    if len(flags) != 134 or len(pairs) != 134 or any(a == b for a, b in pairs):
        raise ValueError("Expected 134 distinct P5 flag pairs")
    if any(row.get("m2") is not True or row.get("b0") is not False for row in flags):
        raise ValueError("Expected nonidentical M2 flags")
    excluded = {name for pair in pairs for name in pair}
    by_name = {p.name: p for p in paths}
    if not excluded <= by_name.keys():
        raise ValueError("Flag endpoint absent from source frame")
    excluded_bytes = {hashlib.sha256(by_name[name].read_bytes()).digest() for name in excluded}
    counts = dict(input=len(paths), flagged_endpoints=len(excluded), endpoint_copies=0, duplicates=0, unreadable=0)
    seen = set()
    pool = []
    for path in paths:
        if path.name in excluded:
            continue
        digest = hashlib.sha256(path.read_bytes()).digest()
        if digest in excluded_bytes:
            counts["endpoint_copies"] += 1
            continue
        if digest in seen:
            counts["duplicates"] += 1
            continue
        seen.add(digest)
        try:
            rgb = decode(path)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            counts["unreadable"] += 1
            continue
        pool.append({"a": path.name, "T": tone(rgb), "sha256": digest.hex()})
    return pool, counts


def choose(pool):
    ordered = sorted(pool, key=lambda row: (-row["T"], row["a"]))
    cut = math.ceil(len(pool) / 4)
    rng = random.Random(SAMPLE_SEED)
    selected = []
    for label, rows in (("high", ordered[:cut]), ("low", ordered[cut:])):
        if len(rows) < 98:
            raise ValueError("UNDERPOWERED: fewer than 98 files in a stratum")
        rng.shuffle(rows)
        for i, row in enumerate(rows[:98]):
            group = "development" if i < 24 else "held" if i < 96 else "control"
            item = dict(row, group=group, stratum=label, N_h=len(rows))
            selected.append(item)
            if group == "control":
                selected.append(item.copy())
    return selected


def prepare(root, flags, directory):
    cv2.setNumThreads(1)
    root = root.resolve(strict=True)
    directory = directory.resolve(strict=True)
    freeze = check_freeze(directory)
    names = ("key.json", "manifest.json", "sheets", "frame.json")
    for name in names:
        packet._destination(directory / name, root)
    pool, report = frame(root, flags)
    rows = choose(pool)
    scores = {}
    for row in rows:
        name = row["a"]
        if name not in scores:
            if hashlib.sha256((root / name).read_bytes()).hexdigest() != row["sha256"]:
                raise ValueError("Sample changed during preparation")
            scores[name] = structure(decode(root / name), row["T"])
        row["S"] = scores[name]
    report.update(
        protocol_sha256=freeze, eligible=len(pool), strata={row["stratum"]: row["N_h"] for row in rows},
        presentations=dict(Counter(row["group"] for row in rows)), unique_sample=len(scores),
    )
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        source, output = Path(temp) / "records.json", Path(temp) / "rendered"
        source.write_text(json.dumps(rows))
        packet.build(source, root, output, PACKET_SEED)
        for name in ("key", "manifest"):
            report[name + "_sha256"] = hashlib.sha256((output / (name + ".json")).read_bytes()).hexdigest()
        (output / "frame.json").write_text(json.dumps(report, indent=2) + "\n")
        for name in names:
            (output / name).rename(directory / name)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("flags", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.raw, json.loads(args.flags.read_text()), args.directory), indent=2))
