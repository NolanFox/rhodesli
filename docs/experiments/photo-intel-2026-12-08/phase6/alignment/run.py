"""Run with RAW_DIR P5_PRIVATE_DIR PRIVATE_OUTPUT_DIR. Append --replay to rescore saved corners.

Only the aggregate RESULTS.md and numeric metrics.json in the private output
directory are publication candidates. Keep manifest.json and records.json private.
"""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import tempfile

import cv2
import numpy as np

from alignment_stats import N, RESERVE, render, summarize
from transfer import METHODS, Estimator, compare, resize_reference

HERE = Path(__file__).resolve().parent
EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}


def _hash(path):
    return sha256(path.read_bytes()).hexdigest()


def _freeze(out):
    digest = _hash(HERE / "PROTOCOL.md")
    if _hash(out / "PROTOCOL.md") != digest or (out / "PROTOCOL.sha256").read_text().split()[0] != digest:
        raise ValueError("Coordinator freeze missing or mismatched")
    return digest


def _save(path, body):
    if not isinstance(body, str):
        body = json.dumps(body, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        tmp.write(body)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def candidates(paths, flags):
    """Exclude all real flags and reproduce the pre-decode phase-five synthetic draw."""
    ordered = sorted(paths)
    names = {p.name for p in ordered}
    pairs = {frozenset((pair["a"], pair["b"])) for pair in flags}
    if len(flags) != 134 or len(pairs) != 134 or any(len(p) != 2 or not p <= names for p in pairs):
        raise ValueError("Unexpected phase-five flag inventory")
    excluded = set().union(*pairs)
    synthetic = {p.name for p in random.Random(20261212).sample(ordered, 150)}
    pool = [p for p in ordered if p.name not in excluded | synthetic]
    random.Random(2026121301).shuffle(pool)
    return pool


def _read(path):
    data = path.read_bytes()
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE) if data else None
    if image is None or min(image.shape) < 240:
        return None, None
    reference = resize_reference(image)
    if min(reference.shape) < 240:
        return None, None
    return reference, sha256(data).hexdigest()


def select(raw, p5):
    paths = [p for p in raw.iterdir() if p.is_file() and p.suffix.lower() in EXTS]
    if any(p.is_symlink() for p in paths):
        raise ValueError("Expected regular source files")
    flags = json.loads((p5 / "run1" / "m2_pairs.json").read_text())
    pool = candidates(paths, flags)
    seen = set()
    selected = []
    for path in pool:
        _, digest = _read(path)
        if digest is None or digest in seen:
            continue
        selected.append({"filename": path.name, "sha256": digest})
        seen.add(digest)
        if len(selected) == RESERVE + N:
            break
    return {"reserve": selected[:RESERVE], "held": selected[RESERVE:]}


def _score(raw, held, records_path):
    rows = json.loads(records_path.read_text()) if records_path.exists() else []
    if len(rows) > N or [r["index"] for r in rows] != list(range(len(rows))):
        raise ValueError("Invalid interrupted run")
    if len(rows) == N:
        return rows
    estimators = {name: Estimator(name) for name in METHODS}

    def prepare(i):
        item = held[i]
        image, digest = _read(raw / item["filename"])
        if digest != item["sha256"]:
            raise ValueError("Input changed during measurement")
        return image, {k: estimator.features(image) for k, estimator in estimators.items()}

    image, features = prepare(len(rows))
    for i in range(len(rows), N):
        next_image, following = prepare((i + 1) % N)
        rows.append(compare(i, image, features, following, estimators))
        _save(records_path, rows)
        image, features = next_image, following
        if len(rows) % 10 == 0:
            print(f"Completed {len(rows)}/{N} original blocks", flush=True)
    return rows


def main(raw, p5, out, replay=False):
    raw, p5, out = (p.resolve() for p in (raw, p5, out))
    if any(out.is_relative_to(p) for p in (raw, p5, HERE)):
        raise ValueError("Choose a separate private output directory")
    digest = _freeze(out)
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    manifest_path, records_path = out / "manifest.json", out / "records.json"
    if replay:
        if json.loads(manifest_path.read_text())["protocol"] != digest:
            raise ValueError("Incompatible replay")
        rows = json.loads(records_path.read_text())
    else:
        manifest = {
            "protocol": digest,
            "implementation": {f: _hash(HERE / f) for f in ("transfer.py", "run.py", "alignment_stats.py")},
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            **select(raw, p5),
        }
        if manifest_path.exists():
            if manifest != json.loads(manifest_path.read_text()):
                raise ValueError("Refusing to mix inputs or implementations from different runs")
        elif records_path.exists():
            raise ValueError("Existing scores have no manifest")
        else:
            _save(manifest_path, manifest)
        if len(manifest["held"]) < N:
            available = len(manifest["reserve"]) + len(manifest["held"])
            _save(out / "metrics.json", {"decision": "UNDERPOWERED", "available": available})
            print(f"UNDERPOWERED with {available} eligible originals")
            return
        rows = _score(raw, manifest["held"], records_path)
    results = summarize(rows)
    _save(out / "metrics.json", results)
    _save(out / "RESULTS.md", render(results, digest))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("raw", "p5", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--replay", action="store_true")
    main(**vars(parser.parse_args()))
