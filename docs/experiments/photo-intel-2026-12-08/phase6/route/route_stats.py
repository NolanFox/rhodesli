"""Population-weighted estimates for the prespecified two-stratum draw."""

from collections import Counter
from fractions import Fraction
from math import sqrt

import numpy as np

DOC = "DOCUMENT_OR_FORM"
PHOTO = "PHOTO"
UNSURE = "UNSURE"
LABELS = (PHOTO, DOC, "OTHER", UNSURE)
STRATA = ("high", "low")
METRICS = ("precision", "capture", "photo_false_diversion")
DRAWS = 10_000
SEED = 20261222


def choose_threshold(rows, truth, method):
    """N_h is proportional to the design weight since both strata use n_h = 24."""
    docs = sum(r["N_h"] for r in rows if truth[r["id"]] == DOC)
    photos = sum(r["N_h"] for r in rows if truth[r["id"]] == PHOTO)
    if not docs or not photos:
        return 41
    options = []
    for j in range(42):
        flags = [r for r in rows if r[method] >= j / 40]
        mass = sum(r["N_h"] for r in flags)
        tp = sum(r["N_h"] for r in flags if truth[r["id"]] == DOC)
        fp = sum(r["N_h"] for r in flags if truth[r["id"]] == PHOTO)
        if 20 * fp <= photos:
            options.append((Fraction(tp, docs), Fraction(tp, mass or 1), -Fraction(fp, photos), j))
    return max(options)[-1]


def wilson(p, n):
    z = 1.959964
    center = p + z * z / (2 * n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    scale = 1 + z * z / n
    return [max(0.0, (center - half) / scale), min(1.0, (center + half) / scale)]


def interval(values):
    valid = values[np.isfinite(values)]
    return {
        "valid_draws": int(valid.size),
        "undefined_draws": int(len(values) - valid.size),
        "bootstrap95": np.percentile(valid, [2.5, 97.5], method="linear").tolist() if valid.size else None,
    }


def estimate(weights, numerator, denominator, indices):
    w = weights[denominator]
    mass = int(w.sum())
    estimate = dict(events=int(numerator.sum()), n=int(denominator.sum()), value=None, effective_n=None, wilson95=None)
    if mass:
        effective = mass * mass / int((w * w).sum())
        point = int(weights[numerator].sum()) / mass
        estimate.update(value=point, effective_n=effective, wilson95=wilson(point, effective))
    if indices is None:
        return estimate, None
    top = (weights * numerator)[indices].sum(axis=1)
    bottom = (weights * denominator)[indices].sum(axis=1)
    values = np.divide(top, bottom, out=np.full(len(indices), np.nan), where=bottom > 0)
    estimate.update(interval(values))
    return estimate, values


def rates(rows, truth, thresholds, *, bootstrap=False):
    """Draw once, preserving the pairing between methods and strata sizes."""
    groups = [[r for r in rows if r["stratum"] == h] for h in STRATA]
    n = len(groups[0])
    if not n or n != len(groups[1]) or n * 2 != len(rows):
        raise ValueError("Expected equal stratum sample sizes")
    ordered = groups[0] + groups[1]
    weights = np.array([r["N_h"] for r in ordered], dtype=np.int64)
    labels = np.array([truth[r["id"]] for r in ordered])
    documents, photos = labels == DOC, labels == PHOTO
    indices = None
    if bootstrap:
        rng = np.random.Generator(np.random.PCG64(SEED))
        indices = np.hstack([rng.integers(0, n, (DRAWS, n)), n + rng.integers(0, n, (DRAWS, n))])
    result = {"consensus": dict(Counter(labels.tolist()))}
    draws = {}
    for method in ("T", "S"):
        flags = np.array([r[method] >= thresholds[method] / 40 for r in ordered])
        result[method] = {"diversions": int(flags.sum())}
        for metric, top, denominator in (
            ("precision", flags & documents, flags),
            ("capture", flags & documents, documents),
            ("photo_false_diversion", flags & photos, photos),
        ):
            result[method][metric], draws[method, metric] = estimate(weights, top, denominator, indices)
    result["S_minus_T"] = {}
    for metric in METRICS:
        s, t = (result[method][metric]["value"] for method in ("S", "T"))
        change = {"value": s - t if None not in (s, t) else None}
        if bootstrap:
            change.update(interval(draws["S", metric] - draws["T", metric]))
        result["S_minus_T"][metric] = change
    return result


def decision(report, ready):
    candidate = report["S"]
    precision = candidate["precision"]
    error = candidate["photo_false_diversion"]
    gain = report["S_minus_T"]["capture"]
    support = {
        "development_both_classes": ready,
        "held_both_classes": min(candidate["capture"]["n"], error["n"]) > 0,
        "at_least_15_diversions": candidate["diversions"] >= 15,
        "valid_draws": min(m["valid_draws"] for m in (precision, error, gain)) >= 9500,
    }
    if not all(support.values()):
        return {"verdict": "UNDERPOWERED", "support": support}
    lower = min(precision["bootstrap95"][0], precision["wilson95"][0])
    upper = max(error["bootstrap95"][1], error["wilson95"][1])
    gates = {
        "precision": lower >= 0.8,
        "photo_false_diversion": upper <= 0.05,
        "capture": candidate["capture"]["value"] >= 0.5,
        "capture_gain": gain["bootstrap95"][0] > 0,
    }
    return {
        "verdict": "ADOPT" if all(gates.values()) else "REJECT",
        "support": support,
        "precision_lower": lower,
        "photo_false_diversion_upper": upper,
        "gates": gates,
    }
