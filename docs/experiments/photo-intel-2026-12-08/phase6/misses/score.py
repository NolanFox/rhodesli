"""Coordinator first, then replay only after release.

python score.py PRIVATE_DIR SONNET_JSON OPUS_JSON [GEMINI_JSON]
Inputs are complete private arrays of {id,label}. Stdout is aggregate JSON.
"""
import argparse
from collections import Counter
import importlib.util
from itertools import combinations
import json
from math import comb
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("misses_measure", HERE / "measure.py")
measure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(measure)
check = measure.check
METHODS = ("candidate", "m1", "incumbent")
LABELS = ("SAME_PRINT", "SAME_SITTING", "DIFFERENT", "UNSURE")
POSITIVE = LABELS[0]


def votes(rows, ids):
    check(isinstance(rows, list) and len(rows) == len(ids), "Incomplete reading")
    result = {}
    for row in rows:
        check(isinstance(row, dict) and set(row) == {"id", "label"}
              and row["id"] in ids and row["id"] not in result
              and row["label"] in LABELS, "Invalid, duplicate or unexpected reading")
        result[row["id"]] = row["label"]
    return result


def ratio(x, n):
    return x / n if n else None


def agreement(a, b, ids):
    pairs = Counter((a[i], b[i]) for i in ids)
    n = len(ids)
    p, q = (sum(r[i] == POSITIVE for i in ids) for r in (a, b))
    expected = p*q + (n-p)*(n-q)
    observed = sum(v for (x, y), v in pairs.items() if (x == POSITIVE) == (y == POSITIVE))
    return dict(labels=LABELS, table=[[pairs[x, y] for y in LABELS] for x in LABELS],
                disagreements=sum(v for (x, y), v in pairs.items() if x != y),
                unsure=sum(v for xy, v in pairs.items() if "UNSURE" in xy),
                binary_disagreements=n-observed,
                kappa=ratio(n*observed-expected, n*n-expected))


def bounds(N, n, x):
    """Invert inclusive hypergeometric tails using exact integer arithmetic."""
    check(0 <= x <= n <= N, "Invalid sample")
    denom = comb(N, n)
    kept = []
    for k in range(x, N-n+x+1):
        lower = sum(comb(k, j) * comb(N-k, n-j) for j in range(max(0, n-N+k), x))
        equal = comb(k, x) * comb(N-k, n-x)
        if 40 * min(lower + equal, denom - lower) >= denom:
            kept.append(k)
    return [kept[0], kept[-1]]


def finite(study, full):
    results = {}
    for name in ("missed", *METHODS):
        def selected(r):
            return name == "missed" or r[name]

        census = sum(r["y"] for r in study if r["group"] == "census" and selected(r))
        sampled = [r for r in study if r["group"] == "sample" and selected(r)]
        N = sum(selected(r) for r in full if r["group"] == "sample")
        queue = sum(selected(r) for r in full)
        interval = [census + k for k in bounds(N, len(sampled), sum(r["y"] for r in sampled))]
        results[name] = dict(total=interval)
        results[name]["prevalence" if name == "missed" else "precision"] = (
            [x / queue for x in interval] if queue else None)
    return results


def raw(rows):
    return dict(audited=len(rows), positives=sum(r["y"] for r in rows), methods={
        m: dict(selected=sum(r[m] for r in rows), selected_positive=sum(r[m] and r["y"] for r in rows))
        for m in METHODS})


def discordant(rows):
    result = {}
    for name, method, other in (("gains", "candidate", "m1"), ("losses", "m1", "candidate")):
        unique = [r for r in rows if r[method] and not r[other]]
        recovered = [r for r in unique if r["y"]]
        result[name] = dict(selected=len(unique), positives=len(recovered),
                            weighted_selected=sum(r["weight"] for r in unique),
                            weighted_positives=sum(r["weight"] for r in recovered),
                            positive_components=len({r["component"] for r in recovered}))
    return result


def block_sums(rows):
    names = sorted({r["component"] for r in rows})
    index = {name: i for i, name in enumerate(names)}
    blocks = np.zeros((len(names), 2 + 2*len(METHODS)), dtype=np.int64)
    for r in rows:
        values = [1, r["y"]]
        for method in METHODS:
            values.extend([r[method], r[method] and r["y"]])
        blocks[index[r["component"]]] += np.array(values, dtype=np.int64) * r["weight"]
    return blocks


def statistics(totals, bootstrap=False):
    weight, positive = totals[:2]
    with np.errstate(invalid="ignore", divide="ignore"):
        scale = 388 / weight if bootstrap else 1
        stats = dict(missed=positive * scale, prevalence=positive / weight)
        for i, method in enumerate(METHODS):
            selected, recovered = totals[2+2*i:4+2*i]
            stats[method + "_yield"] = recovered * scale
            stats[method + "_precision"] = recovered / selected
            stats[method + "_capture"] = recovered / positive
        for metric in ("yield", "precision", "capture"):
            stats["delta_" + metric] = stats["candidate_" + metric] - stats["m1_" + metric]
    return stats


def component_intervals(rows):
    blocks = block_sums(rows)
    g = len(blocks)
    draws = np.random.Generator(np.random.PCG64(2026122605)).integers(0, g, (10000, g))
    stats = statistics(blocks[draws].sum(axis=1).T, bootstrap=True)
    result = {}
    for name, values in stats.items():
        valid = values[np.isfinite(values)]
        interval = np.percentile(valid, [2.5, 97.5], method="linear").tolist() if len(valid) else None
        result[name] = dict(valid=len(valid), interval=interval)
    return result


def points(study, full):
    stats = statistics(block_sums(study).sum(axis=0))
    # In the full sample the weights sum to 388. After dropping a block the
    # remaining known frame size and the sum of audit weights can differ.
    stats["weighted_share"] = stats["prevalence"]
    stats["prevalence"] = stats["missed"] / len(full)
    return dict(frame=len(full), weight_sum=sum(r["weight"] for r in study),
                components=len({r["component"] for r in study}),
                queue={m: sum(r[m] for r in full) for m in METHODS},
                selection_components=len({r["component"] for r in study if r["candidate"]}),
                strata={g: raw([r for r in study if r["group"] == g]) for g in ("census", "sample")},
                audited=raw(study), discordant=discordant(study),
                estimates={k: float(v) if np.isfinite(v) else None for k, v in stats.items()})


def controls(rows):
    result = {}
    for group in ("null", "rescan"):
        subset = [r for r in rows if r["group"] == group]
        check(len(subset) == 6, "Missing controls")
        result[group] = dict(positive=sum(r["y"] for r in subset),
                             selected=sum(r["candidate"] for r in subset))
    result["pass"] = max(result["null"].values()) == 0 and min(result["rescan"].values()) >= 5
    return result


def decision(main, exact, boot, checks):
    audited = main["audited"]
    gains = main["discordant"]["gains"]
    selected = audited["methods"]["candidate"]["selected"]
    reasons = []
    if selected < 15:
        reasons.append("empty selection" if not selected else "fewer than 15 selections")
    if main["selection_components"] < 5:
        reasons.append("fewer than five selected components")
    if audited["positives"] < 5:
        reasons.append("zero positives" if not audited["positives"] else "fewer than five positives")
    for metric in ("candidate_precision", "candidate_capture", "delta_yield"):
        if boot[metric]["valid"] < 9500:
            reasons.append("insufficient valid draws for " + metric)
    if reasons:
        verdict = "UNDERPOWERED"
    elif not checks["pass"]:
        verdict = "CONTROL_FAILURE"
    elif (exact["candidate"]["precision"][0] >= .80
          and boot["candidate_precision"]["interval"][0] >= .80
          and main["estimates"]["candidate_capture"] >= .50
          and boot["delta_yield"]["interval"][0] > 0
          and gains["positives"] >= 3 and gains["positive_components"] >= 2):
        verdict = "PRIORITIZE_OFFLINE"
    else:
        verdict = "REJECT"
    return dict(verdict=verdict, control_warning=not checks["pass"], underpowered_reasons=reasons)


def evaluate(rows, full, readers, primary):
    labeled = [dict(r, y=sum(v[r["id"]] == POSITIVE for v in readers) >= 2) for r in rows]
    study = [r for r in labeled if r.get("weight")]
    checks = controls(labeled)
    main = points(study, full)
    exact, boot = finite(study, full), component_intervals(study)
    result = dict(main=main, finite=exact, bootstrap=boot, controls=checks,
                  outside_largest=points([r for r in study if not r["largest"]],
                                         [r for r in full if not r["largest"]]),
                  inside_largest={g: raw([r for r in study if r["largest"] and r["group"] == g])
                                  for g in ("census", "sample")})
    if primary:
        result["decision"] = decision(main, exact, boot, checks)
    return result


def score(out, paths):
    check(len(paths) in (2, 3), "Two complete primaries required")
    check(all(not a.samefile(b) for a, b in combinations(paths, 2)), "Repeated reader file")
    lock = measure.read(HERE / "LOCK.json")
    check(measure.lock(out) == lock, "Lock mismatch")
    key = measure.read(out / "key.json")
    predictions = measure.read(out / "predictions.json")
    index = {(r["a"], r["b"]): r for r in predictions}
    rows = [dict(index[r["a"], r["b"]], **r) for r in key]
    ids = {r["id"] for r in rows}
    study_ids = {r["id"] for r in rows if r.get("weight")}
    full = [r for r in predictions if "component" in r]
    readers = {name: votes(measure.read(path), ids)
               for name, path in zip(("sonnet", "opus", "gemini"), paths)}
    result = dict(agreement={a + "_" + b: agreement(readers[a], readers[b], study_ids)
                             for a, b in combinations(readers, 2)},
                  primary=evaluate(rows, full, list(readers.values())[:2], True))
    if len(readers) == 3:
        result["sensitivity"] = evaluate(rows, full, list(readers.values()), False)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("readings", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(score(args.out, args.readings), indent=2, allow_nan=False))
