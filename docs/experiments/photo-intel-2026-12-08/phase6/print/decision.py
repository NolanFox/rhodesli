"""Develop and lock the print threshold using only the original review sample."""

from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys

import cv2
from baseline import m3, p5, originals, rescans
from dense import measure
from frame import frame, frozen, pair, read, write

LABELS = {"SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE"}


def labels(rows, expected):
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Expected a JSON array of votes")
    votes = {row["id"]: row["label"] for row in rows}
    if len(votes) != len(rows) or votes.keys() != set(expected) or set(votes.values()) - LABELS:
        raise ValueError("Invalid or incomplete votes")
    return votes


def choose(rows):
    """Select with exact counts. Compare scores without prior rounding."""
    npos = sum(truth for _, truth in rows)
    trials = []
    for j in range(2, 39):
        accepted = [y for x, y in rows if x >= j / 40]
        tp = sum(accepted)
        fp = len(accepted) - tp
        allowed = len(accepted) >= 15 and 20 * tp >= 19 * len(accepted)
        f1 = Fraction(2 * tp, npos + len(accepted) or 1)
        rank = (1, tp, -fp, -j) if allowed else (0, f1, tp, -j)
        trials.append((rank, dict(threshold=j / 40, grid_index=j, fallback=not allowed,
                                  n=len(rows), positives=npos, kept=tp+fp, true_positives=tp)))
    return max(trials, key=lambda r: r[0])[1]


def code_hash():
    h = hashlib.sha256()
    here = Path(__file__).resolve().parent
    for filename in ("frame.py", "baseline.py", "dense.py", "decision.py"):
        h.update((here / filename).read_bytes())
    h.update(Path(p5.__file__).read_bytes())
    return h.hexdigest()


def score_flag(root, r):
    a, b = (p5.load_gray(root / r[k]) for k in ("a", "b"))
    result = measure(a, b)
    if result["inliers"] != r["inliers"] or round(result["frac"], 3) != r["frac"]:
        raise ValueError("Geometric fit differs from baseline")
    return dict(a=r["a"], b=r["b"], m2=True, m3=m3(r), **result)


def develop(prior, root, out):
    protocol = frozen(out)
    _, dev, flags = frame(prior)
    keys = read(prior / "sheets_key.json")
    ids = [r["id"] for r in keys]
    votes = [labels(read(prior / f"reader_{family}.json"), ids) for family in ("sonnet", "opus")]
    truth = {pair(r): all(v[r["id"]] == "SAME_PRINT" for v in votes)
             for r in keys if r["group"] == "cand"}
    if truth.keys() != dev or sum(truth.values()) != 36:
        raise ValueError("Invalid development cohort")
    rows = [score_flag(root, r) for r in flags if pair(r) in dev]
    decision = choose([(r["score"], truth[pair(r)]) for r in rows])
    decision.update(protocol_sha256=protocol, code_sha256=code_hash(), opencv=cv2.__version__)
    write(out / "development.json", rows)
    write(out / "LOCK.json", decision)
    print(json.dumps(decision, indent=2))


def locked(out):
    lock = read(Path(__file__).with_name("LOCK.json"))
    if lock["code_sha256"] != code_hash() or lock["protocol_sha256"] != frozen(out):
        raise ValueError("Unexpected code or protocol change")
    return lock["threshold"]


def predict(prior, root, out):
    threshold = locked(out)
    selected, dev, _ = frame(prior)
    replay = read(out / "retrieval.json")
    if replay["protocol"] != frozen(out):
        raise ValueError("Mismatched replay protocol")
    actual = read(out / "key.json")
    if {(pair(r), r["group"]) for r in actual} != {(pair(r), r["group"]) for r in selected}:
        raise ValueError("Unexpected reader frame")
    held = [score_flag(root, r) for r in replay["real"] if pair(r) not in dev]
    if len(held) != 74:
        raise ValueError("Missing held-out flags")
    write(out / "held.json", held)
    synthetic = []
    for (p, scan), receipt in zip(rescans(originals(root)), replay["synthetic"], strict=True):
        if receipt["a"] != p.name:
            raise ValueError("Unexpected rescan order")
        kept = receipt["m2"] and measure(p5.load_gray(p), scan)["score"] >= threshold
        synthetic.append(dict(receipt, dense=kept))
    controls = []
    for r in read(out / "control_flags.json"):
        kept = r["m2"] and measure(p5.load_gray(root / r["a"]), p5.load_gray(root / r["b"]))["score"] >= threshold
        controls.append(dict(r, dense=kept))
    if len(controls) != 3000 or len(synthetic) != 150:
        raise ValueError("Missing control outcomes")
    checks = {name: {k: sum(row[k] for row in data) for k in ("m2", "m3", "dense")}
              for name, data in (("synthetic", synthetic), ("random", controls))}
    write(out / "control_summary.json", checks)
    print(json.dumps(checks))


if __name__ == "__main__":
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    {"develop": develop, "predict": predict}[sys.argv[1]](*map(Path, sys.argv[2:]))
