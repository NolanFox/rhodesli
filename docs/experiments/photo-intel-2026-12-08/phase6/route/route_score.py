"""Three-stage CLI for isolated calibration and scoring.

The coordinator uses split once per primary read. Only the two development
files go to the lead before the threshold lock. Save lock stdout as JSON and
commit it before evaluation. Evaluate takes complete readings and writes only
aggregates to stdout. Use the same locked source files for both operations.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

from route_stats import DOC, LABELS, PHOTO, STRATA, UNSURE, choose_threshold, decision, rates

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_key(rows):
    if not isinstance(rows, list) or len(rows) != 200:
        raise ValueError("Expected 200 presentations")
    identifiers, seen, sizes, counts = set(), {}, {}, Counter()
    for row in rows:
        code, group, h = row["id"], row["group"], row["stratum"]
        if not isinstance(code, str) or len(code) != 8 or code in identifiers:
            raise ValueError("Invalid or repeated opaque ID")
        identifiers.add(code)
        if h not in STRATA or group not in {"development", "held", "control"}:
            raise ValueError("Invalid group or stratum")
        size = row["N_h"]
        if type(size) is not int or size < 98 or size != sizes.setdefault(h, size):
            raise ValueError("Incorrect stratum size")
        counts[h, group] += 1
        for method in ("T", "S"):
            value = row[method]
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ValueError("Expected finite score in [0, 1]")
        identity = row["sha256"]
        if identity in seen:
            old = seen[identity]
            if group != "control" or any(old[k] != row[k] for k in ("group", "stratum", "a", "T", "S")):
                raise ValueError("An original crosses sets or occurs more than once")
        seen[identity] = row
    if any(counts[h, group] != n for h in STRATA for group, n in (("development", 24), ("held", 72), ("control", 4))):
        raise ValueError("Incorrect draw sizes")
    if sizes["high"] != math.ceil(sum(sizes.values()) / 4):
        raise ValueError("Incorrect stratum weights")
    checks = Counter(r["sha256"] for r in rows if r["group"] == "control")
    if len(checks) != 4 or set(checks.values()) != {2}:
        raise ValueError("Expected four distinct repeated controls")


def read_votes(path, requested):
    rows = json.loads(path.read_text())
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON list")
    clean = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "label"}:
            raise ValueError("Readings must contain only id and label")
        code = row["id"]
        if not isinstance(code, str) or code in clean or row["label"] not in LABELS:
            raise ValueError("Unexpected label or duplicate ID")
        clean[code] = row["label"]
    if clean.keys() != {r["id"] for r in requested}:
        raise ValueError("Foreign or missing opaque IDs")
    return clean


def split(rows, full, key, dest):
    """Coordinator only. Never emit a test or control reading at this stage."""
    root = key.resolve(strict=True).parent
    if not dest.parent.resolve(strict=True).is_relative_to(root):
        raise ValueError("Place the development extract in the private packet directory")
    if any((parent / ".git").exists() for parent in dest.resolve().parents):
        raise ValueError("Readings must stay outside Git")
    subset = [{"id": r["id"], "label": full[r["id"]]} for r in rows if r["group"] == "development"]
    with dest.open("x", encoding="utf-8") as handle:
        json.dump(subset, handle, indent=2)
        handle.write("\n")


def agreement(rows, a, b):
    matrix = [[0] * len(LABELS) for _ in LABELS]
    for row in rows:
        code = row["id"]
        matrix[LABELS.index(a[code])][LABELS.index(b[code])] += 1
    matches = sum(matrix[i][i] for i in range(len(LABELS)))
    expected = sum(sum(matrix[i]) * sum(c[i] for c in matrix) for i in range(len(LABELS)))
    n = len(rows)
    return {
        "labels": list(LABELS), "rows_first_columns_second": matrix,
        "matches": matches, "n": n,
        "kappa": (n * matches - expected) / (n * n - expected) if expected != n * n else None,
    }


def consensus(rows, *readers):
    truth = {}
    for row in rows:
        code = row["id"]
        label, n = Counter(reader[code] for reader in readers).most_common(1)[0]
        truth[code] = label if n >= 2 else UNSURE
    return truth


def repeatability(rows, reader):
    groups = defaultdict(list)
    for row in rows:
        if row["group"] == "control":
            groups[row["sha256"]].append(reader[row["id"]])
    return {"matches": sum(a == b for a, b in groups.values()), "pairs": len(groups)}


def lock(rows, a, b, key_hash):
    dev = [r for r in rows if r["group"] == "development"]
    truth = consensus(dev, a, b)
    thresholds = {m: choose_threshold(dev, truth, m) for m in ("T", "S")}
    # Bind the exact released votes, even if a swap preserves every aggregate.
    votes = sorted((r["id"], a[r["id"]], b[r["id"]]) for r in dev)
    return {
        "key_sha256": key_hash,
        "development_sha256": hashlib.sha256(json.dumps(votes, separators=(",", ":")).encode()).hexdigest(),
        "source_sha256": {f: digest(HERE / f) for f in ("PROTOCOL.md", "route_score.py", "route_stats.py", "route_prepare.py")},
        "threshold_numerators": thresholds,
        "denominator": 40,
        "development_both_classes": {DOC, PHOTO} <= set(truth.values()),
        "agreement": agreement(dev, a, b),
        "development": rates(dev, truth, thresholds),
    }


def evaluate(rows, a, b, key_hash, frozen, third=None):
    if frozen != lock(rows, a, b, key_hash):
        raise ValueError("Locked decision does not replay from the development subset")
    held = [r for r in rows if r["group"] == "held"]
    thresholds = frozen["threshold_numerators"]
    readings = {"sonnet": a, "opus": b}
    main = rates(held, consensus(held, a, b), thresholds, bootstrap=True)
    result = {
        "key_sha256": key_hash,
        "threshold_numerators": thresholds, "denominator": 40,
        "primary": main,
        "decision": decision(main, frozen["development_both_classes"]),
        "held_agreement": {"sonnet_opus": agreement(held, a, b)},
    }
    if third is not None:
        readings["gemini"] = third
        result["held_agreement"].update(
            sonnet_gemini=agreement(held, a, third),
            opus_gemini=agreement(held, b, third),
        )
        result["sensitivity_only"] = rates(held, consensus(held, a, b, third), thresholds, bootstrap=True)
    result["repeatability"] = {name: repeatability(rows, reader) for name, reader in readings.items()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="command", required=True)
    for name, args in {
        "split": ("key", "full", "dev_file"),
        "lock": ("key", "sonnet_dev", "opus_dev"),
        "evaluate": ("key", "frozen", "sonnet_full", "opus_full"),
    }.items():
        sub = tasks.add_parser(name)
        for field in args:
            sub.add_argument(field, type=Path)
        if name == "evaluate":
            sub.add_argument("--gemini", type=Path)
    args = parser.parse_args()
    rows = json.loads(args.key.read_text())
    validate_key(rows)
    frame = json.loads(args.key.with_name("frame.json").read_text())
    key_hash = digest(args.key)
    if frame["key_sha256"] != key_hash or frame["protocol_sha256"] != digest(HERE / "PROTOCOL.md"):
        raise ValueError("Frame does not match the key or protocol")
    if args.command == "split":
        split(rows, read_votes(args.full, rows), args.key, args.dev_file)
        return
    if args.command == "lock":
        dev = [r for r in rows if r["group"] == "development"]
        result = lock(rows, read_votes(args.sonnet_dev, dev), read_votes(args.opus_dev, dev), key_hash)
    else:
        third = read_votes(args.gemini, rows) if args.gemini else None
        result = evaluate(
            rows, read_votes(args.sonnet_full, rows), read_votes(args.opus_full, rows), key_hash,
            json.loads(args.frozen.read_text()), third,
        )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
