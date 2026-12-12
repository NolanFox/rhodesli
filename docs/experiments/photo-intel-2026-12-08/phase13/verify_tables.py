"""Standard-library R13 decision replay. No access to private trials or scores."""

import csv
import math
from pathlib import Path

import parity

ARMS = ("A", "D", "T")
PAIRS = ("T-A", "D-A", "T-D")
CELLS = (*parity.GROUPS, "child", "slot0", "slot12")
DENOMS = ("planned_g", "valid_g", "planned_i", "valid_i")
RATES = ("tar", "fnmr", "fmr", "fmp")
CHANGE = ("gains", "losses", "new_false", "removed_false")
SETTINGS = ("calibration", "transfer", "cal_1", "cal_01", "assess_1", "assess_01")


def require(ok, note):
    if not ok:
        raise ValueError(note)


def equal(x, y):
    require(abs(x - y) < 1e-6, "totals disagree")


def interval(values, n, truth, lower=0, upper=100):
    require(
        len(values) == n and all(math.isfinite(v) and lower - 1e-8 <= v <= upper + 1e-8 for v in values),
        "interval",
    )
    equal(values[0], truth)
    if n == 3:
        require(values[1] <= values[2], "bound order")


def load(folder):
    tables = {s: {g: {"counts": {}, "changes": {}} for g in CELLS} for s in SETTINGS}
    tables["matched"] = {"child": {"counts": {}, "changes": {}}}
    seen = set()
    for labels, filename in ((ARMS, "rates.csv"), (PAIRS, "contrasts.csv")):
        with (folder / filename).open(newline="") as f:
            for r in csv.DictReader(f):
                name, g, label = r["setting"], r["target"], r["arm"]
                key = name, g, label
                require(key not in seen and label in labels, "duplicate or wrong arm")
                seen.add(key)
                out = tables[name][g]

                def triplet(k):
                    return [float(r[k + s]) for s in ("", "_lo", "_hi") if r[k + s] != ""]

                if labels == ARMS:
                    c = out["counts"]
                    for k in DENOMS:
                        require(
                            c.setdefault(k, int(r[k])) == int(r[k]),
                            "acquisition mismatch",
                        )
                    for k in ("coverage", "negative_coverage"):
                        require(
                            out.setdefault(k, triplet(k)) == triplet(k),
                            "coverage mismatch",
                        )
                    c[label] = [float(r["accepts"]), float(r["false_accepts"])]
                else:
                    out["changes"][label] = {k: triplet(k) for k in CHANGE}
                for k in RATES:
                    out.setdefault(k, {})[label] = triplet(k)
    require(len(seen) == 294, "missing cells")
    with (folder / "availability.csv").open(newline="") as f:
        use = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]
    return tables, use


def check_cell(c, n, g, k):
    count = c["counts"]
    pg, vg, pi, vi = [count[f] for f in DENOMS]
    slots = {"child": 8, "slot0": 4, "slot12": 4}.get(g, 2)
    require(
        pg == slots * n and pi == pg * (n - 1) and 0 < vg <= pg and 0 < vi <= pi,
        "schedule",
    )
    interval(c["coverage"], k, 100 * vg / pg)
    interval(c["negative_coverage"], k, 100 * vi / pi)
    for arm in ARMS:
        a, f = count[arm]
        require(0 <= a <= vg and 0 <= f <= vi, "invalid accepts")
        truth = (100 * a / pg, 100 * (vg - a) / vg, 100 * f / vi, 100 * f / pi)
        for field, num in zip(RATES, truth):
            interval(c[field][arm], k, num)
    for key in PAIRS:
        a, b = key.split("-")
        for field in RATES:
            interval(c[field][key], k, c[field][a][0] - c[field][b][0], -100)
        ch = c["changes"][key]
        for i, (up, down, valid, planned) in enumerate(
            [("gains", "losses", vg, pg), ("new_false", "removed_false", vi, pi)]
        ):
            after, before = count[a][i], count[b][i]
            inc, dec = ch[up][0], ch[down][0]
            require(
                inc <= min(after, valid - before) + 1e-7 and dec <= min(before, valid - after) + 1e-7,
                "transition",
            )
            interval(ch[up], k, inc, 0, planned)
            interval(ch[down], k, dec, 0, planned)
            equal(after - before, inc - dec)


def vector(r):
    c = r["counts"]
    return (
        [c[k] for k in DENOMS]
        + [v for arm in ARMS for v in c[arm]]
        + [r["changes"][p][k][0] for p in PAIRS for k in CHANGE]
    )


def audit(tables, use):
    require(len(use) == 2 and set(tables) == set(SETTINGS) | {"matched"}, "partitions")
    for i, (tag, prefix, n) in enumerate((("calibration", "cal", 34), ("transfer", "assess", 68))):
        u = use[i]
        ref = 2 * u["references"]
        require(
            0 < u["both"] <= ref and u["both"] == u["adult_extra"] and u["teen_extra"] == ref,
            "paired extras",
        )
        require(u["fallback"] == ref - u["both"], "fallback")
        require(
            u["fallback_positive"] == 5 * u["fallback"] and u["fallback_negative"] == 5 * (n - 1) * u["fallback"],
            "fallback schedule",
        )
        fixed = [tables[prefix + "_1"], tables[prefix + "_01"]]
        parity.check(("calibration", "assessment")[i], fixed, u)
        for block in [tables[tag], *fixed]:
            require(set(block) == set(CELLS), "strata")
            for group, r in block.items():
                check_cell(r, n, group, 3 if block is tables[tag] else 1)
                require(vector(r)[:4] == vector(tables[tag][group])[:4], "coverage changed")
            for labels in (parity.GROUPS[1:], ("slot0", "slot12")):
                for total, parts in zip(vector(block["child"]), zip(*(vector(block[g]) for g in labels))):
                    equal(total, sum(parts))
            all_valid = sum(block[g]["counts"][k] for g in ("child", "adult") for k in ("valid_g", "valid_i"))
            equal(all_valid, (u["probes"] - u["g0_acquired"]) * u["references"])
        for group in CELLS:
            for arm in ARMS:
                require(
                    all(
                        a >= b
                        for a, b in zip(
                            fixed[0][group]["counts"][arm],
                            fixed[1][group]["counts"][arm],
                        )
                    ),
                    "non-nested control",
                )
    roc = tables["matched"]["child"]
    check_cell(roc, 68, "child", 3)
    ev = tables["transfer"]
    c = ev["child"]
    require(vector(c)[:4] == vector(roc)[:4], "ROC denominator")
    for cell in (roc, tables["calibration"]["child"]):
        for arm in ARMS:
            for f in cell["fmr"][arm]:
                equal(f, 1)
    d, lo, hi = roc["tar"]["T-A"]
    coverage = min(tables[t][g]["coverage"][0] for t in ("calibration", "transfer") for g in parity.GROUPS)
    harm = (
        hi < 0
        or min(ev[g]["tar"]["T-A"][0] for g in ("child", "adult")) < -2
        or min(ev[g]["tar"]["T-A"][0] for g in (*parity.GROUPS[1:], "slot0", "slot12")) < -5
        or max(ev[g]["fmr"]["T-A"][0] for g in ("child", "adult")) > 0.30
    )

    def transfer_ok(pair):
        return (
            min(c["tar"][pair][:2]) > 0
            and c["fmr"][pair][2] <= 0.50
            and all(0.50 <= c["fmr"][arm][0] <= 1.50 for arm in pair.split("-"))
        )

    if coverage < 90 or min(u["both"] / (2 * u["references"]) for u in use) < 0.9:
        return "INCONCLUSIVE: coverage", False
    if harm:
        return "HARM", False
    if d >= 3 and lo > 0 and transfer_ok("T-A"):
        spec = roc["tar"]["T-D"]
        return "DEVELOPMENT GAIN", spec[0] >= 2 and spec[1] > 0 and transfer_ok("T-D")
    return ("NULL" if hi < 3 else "INCONCLUSIVE"), False


if __name__ == "__main__":
    decision, specific = audit(*load(Path(__file__).resolve().parent))
    print("R13 aggregate decision", decision)
    print("Teenage-specific advantage", specific)
