"""Rank pale border morphology and outer-strip brightness in a held-out pool.

Use --eligible for an object of catalog keys mapped to base and sha fields,
--prior-lists for three exclusion lists and --raw for the originals directory.
Only an explicit --private-output outside Git saves individual results.
These are visual cues. Margins cannot establish provenance or a date.
"""

import argparse
import json
import os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
import sys

import cv2
import numpy as np
from PIL import Image

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)


def ramp(v, low, high):
    return np.clip((v - low) / (high - low), 0, 1)


def side(band):
    # Each column is a spatial bin. Candidate lines vary by at most 12 rows
    # end to end (4% of the short dimension across the tested span).
    smooth = cv2.resize(np.ascontiguousarray(band), (48, 48), interpolation=cv2.INTER_AREA).astype(np.float32)
    along = np.arange(48)
    slope = np.arange(-12, 13, 2)[:, None]
    line = np.rint((along / 47 - 0.5) * slope).astype(int)
    y = (np.arange(3, 44)[:, None, None] + line).reshape(-1, 48)
    valid = (y >= 3) & (y <= 43)
    y = y.clip(3, 43)
    pale = np.stack([smooth[y - i, along] for i in (1, 2, 3)])
    dark = np.stack([smooth[y + i, along] for i in (1, 2, 3, 4)]).mean(0)
    light = pale.mean(0)
    support = valid * ramp(light, 150, 225) * ramp(light - dark, 6, 48) * (1 - ramp(pale.std(0), 4, 28))
    # A run of adjacent low-support bins should count against an otherwise strong edge.
    blocks = support.reshape(len(y), 12, 4).mean(axis=2)
    weakest = (blocks[:, :-1] + blocks[:, 1:]).min(axis=1) / 2
    return float(np.max(0.7 * support.mean(axis=1) + 0.3 * weakest))


def score(gray):
    short = min(gray.shape)
    if short < 64:
        raise ValueError("Insufficient margin resolution")
    shell = max(1, int(short * 0.025))
    depth = int(short * 0.16)
    edges = []
    brightness = []
    for k in range(4):
        x = np.rot90(gray, k)
        crop = int(0.12 * x.shape[1])
        brightness.append(x[:shell].mean() / 255)
        edges.append(side(x[:depth, crop:-crop]))
    # A missing side sharply reduces support without masking the order of weak candidates.
    return float((0.02 + min(edges)) ** 0.5 * np.prod(np.asarray(edges) + 0.02) ** 0.125), float(np.mean(brightness))


def measure(row, raw_dir):
    base = row["base"]
    path = raw_dir / base
    if path.name != base or not path.is_file() or path.is_symlink():
        raise ValueError("Expected an original directly inside the source directory")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != row["sha"]:
        raise ValueError("Original digest mismatch")
    with Image.open(BytesIO(raw)) as image:
        factor = max(1, max(image.size) // 768)
        image.draft("L", tuple(max(1, n // factor) for n in image.size))
        image.thumbnail((768, 768), Image.Resampling.LANCZOS)
        return score(np.asarray(image.convert("L")))


def unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate key")
    return data


def compare(eligible, previous, raw_dir):
    """Return blinded scores in digest order and the three 32-position lists."""
    if set(previous) != {"blind", "suffix", "ink"} or not isinstance(eligible, dict):
        raise ValueError("Unexpected pool or exclusion list")
    if not all(isinstance(arm, list) and len(set(arm)) == len(arm) for arm in previous.values()):
        raise ValueError("Expected distinct entries in each prior list")
    excluded = set().union(*previous.values())
    if not excluded <= eligible.keys() or len(eligible) - len(excluded) < 32:
        raise ValueError("Unknown exclusions or too few eligible records")
    order = sorted(eligible.keys() - excluded, key=lambda k: (eligible[k]["sha"], eligible[k]["base"]))
    if len({eligible[k]["base"] for k in order}) != len(order):
        raise ValueError("Duplicate original")
    blind = Random(2026123001).sample(order, 32)
    values = {k: measure(eligible[k], raw_dir) for k in order}
    edge, white = [sorted(order, key=lambda k: -values[k][i])[:32] for i in range(2)]
    return dict(scores=values, edge=edge, white=white, blind=blind)


def output_path(dest, raw_dir):
    folder = dest.parent.resolve(strict=True)
    if folder.is_relative_to(raw_dir.resolve(strict=True)):
        raise ValueError("Keep private output outside the original scans")
    for ancestor in (folder, *folder.parents):
        if (
            ancestor.name == ".git"
            or (ancestor / ".git").exists()
            or ((ancestor / "HEAD").is_file() and (ancestor / "objects").is_dir())
        ):
            raise ValueError("Private output must be outside Git")
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Refusing to overwrite output")
    return folder / dest.name


def run(eligible_path, prior_path, raw_dir, dest=None):
    out = output_path(dest, raw_dir) if dest is not None else None
    pool = eligible_path.read_bytes()
    prior = prior_path.read_bytes()
    result = compare(json.loads(pool, object_pairs_hook=unique), json.loads(prior, object_pairs_hook=unique), raw_dir)
    data = (json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if out is not None:
        with os.fdopen(os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
            handle.write(data)
    edge, white, blind = (set(result[k]) for k in ("edge", "white", "blind"))
    return dict(
        verified=len(result["scores"]),
        edge_white=len(edge & white),
        edge_blind=len(edge & blind),
        white_blind=len(white & blind),
        common=len(edge & white & blind),
        union=len(edge | white | blind),
        eligible_sha256=sha256(pool).hexdigest(),
        prior_sha256=sha256(prior).hexdigest(),
        predictions_sha256=sha256(data).hexdigest(),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eligible", required=True, type=Path)
    parser.add_argument("--prior-lists", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args(argv)
    try:
        aggregate = run(args.eligible, args.prior_lists, args.raw, args.private_output)
    except Exception:
        sys.exit("Comparison failed. Check inputs, original digests and output location.")
    print(json.dumps(aggregate, sort_keys=True))


if __name__ == "__main__":
    main()
