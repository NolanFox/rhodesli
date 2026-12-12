"""Standalone R12 aggregate audit. No images or inference dependencies."""

import math

ARMS = ("native", "pooled")
BASE = ("adult", "G0", "G1", "G2", "G3", "G4")
KEYS = (*BASE, "child", "slot0", "slot12")
D = ("planned_g", "valid_g", "planned_i", "valid_i")
CHANGES = ("gains", "losses", "new_false", "removed_false")
RATES = ("tar", "fnmr", "fmr", "fmp")
NAMES = (*D, "accepts", "false_accepts", *CHANGES)


def require(cond, key):
    if not cond:
        raise ValueError(key)


def equal(x, y):
    require(math.isclose(x, y, rel_tol=1e-11, abs_tol=1e-8), "arithmetic mismatch")


def check_interval(interval, truth, k, a=0, b=100):
    require(
        len(interval) == k
        and all(math.isfinite(v) and a - 1e-9 <= v <= b + 1e-9 for v in interval),
        "invalid interval",
    )
    equal(interval[0], truth)
    if k == 3:
        require(interval[1] <= interval[2], "reversed bounds")


def check_cell(cell, n, group, k=3):
    slots = {"child": 10, "slot0": 5, "slot12": 5}.get(group, 2)
    c = cell["counts"]
    require(set(c) == set(NAMES), "counts")
    pg, vg, pi, vi = [c[key] for key in D]
    require(
        pg == n * slots and pi == pg * (n - 1) and 0 < vg <= pg and 0 < vi <= pi,
        "schedule",
    )
    check_interval(cell["coverage"], 100 * vg / pg, k)
    check_interval(cell["negative_coverage"], 100 * vi / pi, k)
    point = {}
    for j, arm in enumerate(ARMS):
        g = c["accepts"][j]
        f = c["false_accepts"][j]
        require(0 <= g <= vg and 0 <= f <= vi, "impossible count")
        point[arm] = dict(
            tar=100 * g / pg,
            fnmr=100 * (vg - g) / vg,
            fmr=100 * f / vi,
            fmp=100 * f / pi,
        )
        for key, truth in point[arm].items():
            check_interval(cell[key][arm], truth, k)
    for r in RATES:
        check_interval(
            cell[r]["delta"], point["pooled"][r] - point["native"][r], k, -100
        )
    for kind, increase, decrease, valid, planned in [
        ("accepts", "gains", "losses", vg, pg),
        ("false_accepts", "new_false", "removed_false", vi, pi),
    ]:
        a, b = c[kind]
        equal(b - a, c[increase] - c[decrease])
        require(
            c[increase] <= min(b, valid - a) + 1e-8
            and c[decrease] <= min(a, valid - b) + 1e-8,
            "impossible transitions",
        )
        for key in (increase, decrease):
            check_interval(cell["transitions"][key], c[key], k, 0, planned)


def vector(c):
    return [
        v for key in NAMES for v in (c[key] if isinstance(c[key], list) else [c[key]])
    ]


def check_partition(table, n, k=3):
    require(set(table) == set(KEYS), "incomplete partition")
    for g in KEYS:
        check_cell(table[g], n, g, k)
    for labels in (BASE[1:], ("slot0", "slot12")):
        pieces = [vector(table[g]["counts"]) for g in labels]
        for total, parts in zip(vector(table["child"]["counts"]), zip(*pieces)):
            equal(total, sum(parts))


def audit(d):
    cal, ev, roc = d["calibration"], d["transfer"], d["matched"]
    for i, table in enumerate((cal, ev)):
        n = (34, 68)[i]
        check_partition(table, n)
        a = d["acquisition"][i]
        full = [table[key]["counts"] for key in ("child", "adult")]
        require(
            sum(r["valid_g"] + r["valid_i"] for r in full)
            == a["probes"] * a["references"],
            "missing comparison",
        )
        for arm in d["secondary"][i]:
            check_partition(arm, n, 1)
            for g in KEYS:
                require(
                    all(arm[g]["counts"][key] == table[g]["counts"][key] for key in D),
                    "coverage changed",
                )
        for g in KEYS:
            loose, strict = [x[g]["counts"] for x in d["secondary"][i]]
            for field in ("accepts", "false_accepts"):
                require(
                    all(0 <= a <= b for a, b in zip(strict[field], loose[field])),
                    "nested cutoffs",
                )
    for k, expected in enumerate(
        ([201, 183, 171, 159, 129, 83], [201, 132, 117, 94, 68, 38])
    ):
        for group, count in zip(BASE, expected):
            rows = [part[k][group]["counts"] for part in d["secondary"]]
            equal(sum(x["accepts"][0] for x in rows), count)
            equal(sum(x["valid_g"] for x in rows), 201 if group == "adult" else 202)
    check_cell(roc, 68, "child")
    for key in D:
        equal(roc["counts"][key], ev["child"]["counts"][key])
    for entry in (roc, cal["child"]):
        for m in ARMS:
            for z in entry["fmr"][m]:
                equal(z, 1)
    c = ev["child"]
    matched, lower, upper = roc["tar"]["delta"]
    min_cov = min(t[g]["coverage"][0] for t in (cal, ev) for g in BASE)
    harm = (
        upper < 0
        or min(ev[g]["tar"]["delta"][0] for g in ("child", "adult")) < -2
        or min(ev[g]["tar"]["delta"][0] for g in BASE[1:]) < -5
        or max(ev[g]["fmr"]["delta"][0] for g in ("child", "adult")) > 0.30
    )
    gain = (
        matched >= 3
        and lower > 0
        and min(c["tar"]["delta"][:2]) > 0
        and all(0.5 <= c["fmr"][m][0] <= 1.5 for m in ARMS)
        and c["fmr"]["delta"][2] <= 0.5
    )
    if min_cov < 90:
        outcome = "INCONCLUSIVE: coverage"
    elif harm:
        outcome = "HARM"
    elif gain:
        outcome = "DEVELOPMENT GAIN"
    elif upper < 3:
        outcome = "NULL"
    else:
        outcome = "INCONCLUSIVE"
    return outcome
