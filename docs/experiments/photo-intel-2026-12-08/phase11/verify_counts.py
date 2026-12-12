"""Audit published aggregate cells from integer totals. No model or data dependencies."""

import math

METHODS = ("native", "selective", "smooth")
PAIRS = ((1, 0), (2, 0), (1, 2))
TARGETS = tuple(f"G{i}" for i in range(5))
CELLS = ("adult", "child", *TARGETS, "slot0", "slot12")
RATES = ("tar", "coverage", "fnmr", "fmr", "fmp")
CHANGES = ("gains", "losses", "new_false", "removed_false")
CONTRASTS = tuple(METHODS[a] + "-" + METHODS[b] for a, b in PAIRS)
COUNTS = ("planned_g", "valid_g", "planned_i", "valid_i", "accepts", "false_accepts")
ENDPOINTS = ("primary", "secondary")
SCENES = ("clean", "print")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def integer(v, high):
    require(type(v) is int and 0 <= v <= high, "count outside support")


def check_rate(values, truth, signed):
    point, low, high = values
    require(all(math.isfinite(x) for x in values), "nonfinite")
    require(abs(point - truth) < 0.000002, "point estimate inconsistent with totals")
    require((-100 if signed else 0) <= low <= high <= 100, "invalid interval")


def counts(cell):
    return cell["counts"]


def rates(c, arm):
    pg, vg, pi, vi, accepts, false = [c[k] for k in COUNTS]
    a, f = accepts[arm], false[arm]
    integer(a, vg)
    integer(f, vi)
    return (
        100 * a / pg,
        100 * vg / pg,
        100 * (vg - a) / vg,
        100 * f / vi,
        100 * f / pi,
    )


def check_cell(name, cell):
    c = counts(cell)
    pg, vg, pi, vi = [c[k] for k in COUNTS[:4]]
    require(
        pg == {"child": 1020, "slot0": 510, "slot12": 510}.get(name, 204) and pi == 101 * pg,
        "schedule",
    )
    integer(vg, pg)
    integer(vi, pi)
    require(
        min(vg, vi) > 0 and len(c["accepts"]) == len(c["false_accepts"]) == 3,
        "denominators",
    )
    est = [rates(c, j) for j in range(3)]
    for j, arm in enumerate(METHODS):
        for k, truth in zip(RATES, est[j]):
            check_rate(cell[arm][k], truth, False)
    for (a, b), pair in zip(PAIRS, CONTRASTS):
        entry = cell[pair]
        for i, k in enumerate(RATES):
            check_rate(entry[k], est[a][i] - est[b][i], True)
        for total, key, add, sub in (
            (vg, "accepts", "gains", "losses"),
            (vi, "false_accepts", "new_false", "removed_false"),
        ):
            first, second = c[key][a], c[key][b]
            integer(entry[add], min(first, total - second))
            integer(entry[sub], min(second, total - first))
            require(entry[add] - entry[sub] == first - second, "discordance mismatch")


def check_partition(pool, parts):
    for key in COUNTS:
        v = counts(pool)[key]
        rows = [counts(s)[key] for s in parts]
        total = list(map(sum, zip(*rows))) if isinstance(v, list) else sum(rows)
        require(total == v, "stratum totals disagree")
    for pair in CONTRASTS:
        for key in CHANGES:
            require(
                pool[pair][key] == sum(s[pair][key] for s in parts),
                "stratum discordances disagree",
            )


def recompute_decision(main):
    p = main["print"]["child"]
    tag = "selective-native"
    primary = p[tag]["tar"]
    fmr = p[tag]["fmr"]
    if any(
        counts(c)["valid_g"] * 10 < counts(c)["planned_g"] * 7
        for cells in main.values()
        for k, c in cells.items()
        if not k.startswith("slot")
    ):
        return "INCONCLUSIVE: coverage"
    adverse = (main["clean"]["child"], main["clean"]["adult"], main["print"]["adult"])
    if (
        fmr[0] > 0.30
        or primary[2] < 0
        or min(x[tag]["tar"][0] for x in adverse) < -2
        or min(main["print"][k][tag]["tar"][0] for k in TARGETS) < -5
    ):
        return "HARM"
    if primary[0] >= 5 and primary[1] > 0 and fmr[2] <= 0.50 and p["selective"]["fmr"][0] <= 1:
        return "DEVELOPMENT GAIN"
    if primary[2] < 5:
        return "NULL"
    return "INCONCLUSIVE"


def audit(metrics):
    require(set(metrics) == set(ENDPOINTS), "operating points")
    for endpoint, table in metrics.items():
        require(set(table) == set(SCENES), "conditions")
        for group, cells in table.items():
            require(set(cells) == set(CELLS), "missing stratum")
            for label, cell in cells.items():
                check_cell(label, cell)
                base = counts(metrics["primary"][group][label])
                val = counts(cell)
                for key in COUNTS[:4]:
                    require(
                        val[key] == base[key],
                        "different denominator at stricter cutoff",
                    )
                for key in COUNTS[4:]:
                    require(
                        all(x <= y for x, y in zip(val[key], base[key])),
                        "non-nested accepts",
                    )
            check_partition(cells["child"], [cells[k] for k in TARGETS])
            check_partition(cells["child"], [cells["slot0"], cells["slot12"]])
        clean = [counts(table["clean"][g]) for g in ("adult", *TARGETS)]
        require(
            [r["valid_g"] for r in clean] == [201] + [202] * 5,
            "clean genuine denominators",
        )
        require(
            [r["valid_i"] for r in clean] == [20302] + [20402] * 5,
            "clean impostor denominators",
        )
        expected = [201, 183, 171, 159, 129, 83] if endpoint == "primary" else [201, 132, 117, 94, 68, 38]
        require([r["accepts"][0] for r in clean] == expected, "clean reference parity")
    gain, lower, _ = metrics["primary"]["print"]["child"]["selective-smooth"]["tar"]
    return recompute_decision(metrics["primary"]), gain >= 2 and lower > 0


def load_tables(directory):
    import csv

    result = {k: {s: {} for s in SCENES} for k in ENDPOINTS}
    for file, methods, extra in (
        ("rates.csv", METHODS, COUNTS),
        ("paired.csv", CONTRASTS, CHANGES),
    ):
        with (directory / file).open(newline="", encoding="ascii") as source:
            reader = csv.DictReader(source)
            for r in reader:
                label = r["arm"]
                require(label in methods, "invalid arm")
                cell = result[r["cutoff"]][r["condition"]].setdefault(r["group"], {})
                require(label not in cell, "duplicate cell")
                cell[label] = {rate: [float(r[rate + suffix]) for suffix in ("", "_lo", "_hi")] for rate in RATES}
                if methods == METHODS:
                    denominators = {k: int(r[k]) for k in COUNTS[:4]}
                    c = cell.setdefault(
                        "counts",
                        dict(**denominators, accepts=[None] * 3, false_accepts=[None] * 3),
                    )
                    require(
                        all(c[k] == v for k, v in denominators.items()),
                        "inconsistent denominators",
                    )
                    for key in extra[4:]:
                        c[key][methods.index(label)] = int(r[key])
                else:
                    cell[label].update({k: int(r[k]) for k in extra})
    return result


if __name__ == "__main__":
    from pathlib import Path

    verdict, advantage = audit(load_tables(Path(__file__).resolve().parent))
    print("All aggregate checks passed.")
    print("Primary development decision", verdict)
    print("Numerical contrast vs smoothing only. Does not override the primary decision.", advantage)
