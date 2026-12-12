"""Paired aggregate ROC and calibration transfer. In-memory anonymous arrays only."""

import numpy as np


ARMS = ("A", "D", "T")
PAIRS = {"T-A": (0, 2), "D-A": (0, 1), "T-D": (1, 2)}
GROUPS = ("adult", "G1", "G2", "G3", "G4")
CELLS = {g: slice(2 * i, 2 * i + 2) for i, g in enumerate(GROUPS)}
CELLS.update(child=slice(2, None), slot0=slice(2, None, 2), slot12=slice(3, None, 2))


def require(cond, why):
    if not cond:
        raise ValueError(why)


def draws(rng, n, count=5000):
    sample = rng.integers(n, size=(count, n), dtype=np.int64)
    w = np.zeros_like(sample)
    np.add.at(w, (np.arange(count)[:, None], sample), 1)
    return np.vstack((np.ones(n, dtype=np.int64), w))


def validate(x, w):
    require(x.ndim == 4 and w.ndim == 2 and x.shape[0] in (2, 3), "shape")
    _, n, k, m = x.shape
    require(n == m == w.shape[1] and n >= 2 and k > 0 and len(w) > 0, "dimensions")
    require(
        w.dtype.kind == "i" and (w >= 0).all() and (w <= n).all() and (w.sum(axis=1) == n).all(),
        "weights",
    )
    require((np.isnan(x) == np.isnan(x[0])).all(), "acquisition changed")
    require(not np.isinf(x).any() and not (x < 0).any(), "distance")


def support(x, w):
    validate(x, w)
    _, n, k, _ = x.shape
    valid = np.isfinite(x[0]).sum(axis=1)
    vg = w @ np.diag(valid)
    np.fill_diagonal(valid, 0)
    vi = ((w @ valid) * w).sum(axis=1)
    pg = np.full(len(w), n * k)
    pi = (n * n - (w * w).sum(axis=1)) * k
    require(
        (vg > 0).all() and (vi > 0).all() and (vg <= pg).all() and (vi <= pi).all(),
        "denominator",
    )
    return dict(planned_g=pg, valid_g=vg, planned_i=pi, valid_i=vi)


def boundaries(x, w):
    """1% negative acceptance exactly, with fractional credit for boundary ties.

    Sort the pooled anonymous distances. Whole blocks, including ties with
    zero multiplicity, are treated together. No subject retrieval or listing.
    """
    vi = support(x, w)["valid_i"]
    mask = np.isfinite(x[0])
    idx = np.arange(x.shape[1])
    mask[idx, :, idx] = False
    i, _, j = np.where(mask)
    out = np.empty((len(x), len(w), 2))
    for a, arm in enumerate(x):
        values = arm[mask]
        order = values.argsort(kind="stable")
        u, v = i[order], j[order]
        values = values[order]
        starts = np.r_[0, np.flatnonzero(np.diff(values)) + 1]
        levels = values[starts]
        for b in range(0, len(w), 48):
            sl = slice(b, b + 48)
            part = w[sl]
            weights = part[:, u] * part[:, v]
            blocks = np.add.reduceat(weights, starts, axis=1)
            sums = blocks.cumsum(axis=1)
            require(np.array_equal(sums[:, -1], vi[sl]), "negative weights")
            cols = np.argmax(sums * 100 >= vi[sl, None], axis=1)
            at = (np.arange(len(part)), cols)
            mass = blocks[at]
            require((mass > 0).all(), "empty boundary")
            below = sums[at] - mass
            out[a, sl, 0] = levels[cols]
            out[a, sl, 1] = (vi[sl] - 100 * below) / (100 * mass)
    require(
        np.isfinite(out).all() and (out[:, :, 1] > 0).all() and (out[:, :, 1] <= 1).all(),
        "cutoff",
    )
    return out


def fixed(value):
    return np.array([[[value, 0.0]]] * 3)


def evaluate(x, w, cuts):
    """Counts by draw. Common boundary randomization couples paired transitions."""
    counts = support(x, w)
    require(cuts.shape == (2, len(w), 2) and np.isfinite(cuts).all(), "cutoff shape")
    require(np.all((cuts[:, :, 1] >= 0) & (cuts[:, :, 1] <= 1)), "tie weight")
    keep = (x <= cuts[:, :, 0].max(axis=1)[:, None, None, None]).any(axis=0)
    i, k, j = np.where(keep)
    values = x[:, i, k, j]
    same = i == j
    for positive, field, gain, loss in (
        (True, "accepts", "gains", "losses"),
        (False, "false_accepts", "new_false", "removed_false"),
    ):
        take = same == positive
        u, v = i[take], j[take]
        d = values[:, take]
        accepts = np.zeros((2, len(w)))
        up, down = np.zeros(len(w)), np.zeros(len(w))
        for b in range(0, len(w), 128):
            sl = slice(b, b + 128)
            weights = w[sl][:, u]
            if not positive:
                weights = weights * w[sl][:, v]
            c = cuts[:, sl, 0, None]
            frac = cuts[:, sl, 1, None]
            accepted = np.where(d[:, None] == c, frac, d[:, None] < c)
            accepts[:, sl] = np.einsum("abi,bi->ab", accepted, weights)
            diff = accepted[1] - accepted[0]
            up[sl] = (np.maximum(diff, 0) * weights).sum(axis=1)
            down[sl] = (np.maximum(-diff, 0) * weights).sum(axis=1)
        require(
            np.allclose(accepts[1] - accepts[0], up - down, atol=1e-9, rtol=0),
            "transitions",
        )
        counts.update({field: accepts, gain: up, loss: down})
    return counts


def summary(values, scale=1):
    require(np.isfinite(values).all(), "nonfinite statistic")
    a = [values[0]]
    if len(values) > 1:
        a.extend(np.quantile(values[1:], [0.025, 0.975], method="linear"))
    return [float(t * scale) for t in a]


def section(x, w, cuts, matched=False):
    """Three arms on exactly the same lineage draws, with all paired differences."""
    require(len(x) == 3 and len(cuts) == 3, "three arms")
    totals = support(x, w)
    result = {
        "counts": {k: int(v[0]) for k, v in totals.items()},
        "coverage": summary(totals["valid_g"] / totals["planned_g"], 100),
        "negative_coverage": summary(totals["valid_i"] / totals["planned_i"], 100),
        "changes": {},
    }
    result.update({k: {} for k in ("tar", "fmr", "fnmr", "fmp")})
    for pair, (a, b) in PAIRS.items():
        s = evaluate(x[[a, b]], w, cuts[[a, b]])
        g, i = s["accepts"], s["false_accepts"]
        if matched:
            require(np.allclose(i / s["valid_i"], 0.01, rtol=0, atol=1e-12), "FMR")
        for j, label in enumerate((ARMS[a], ARMS[b])):
            values = [float(g[j, 0]), float(i[j, 0])]
            require(
                np.allclose(
                    result["counts"].setdefault(label, values),
                    values,
                    atol=1e-10,
                    rtol=0,
                ),
                "inconsistent counts",
            )
        result["changes"][pair] = {k: summary(s[k]) for k in ("gains", "losses", "new_false", "removed_false")}
        for key, arr in {
            "tar": g / s["planned_g"],
            "fmr": i / s["valid_i"],
            "fnmr": 1 - g / s["valid_g"],
            "fmp": i / s["planned_i"],
        }.items():
            result[key][ARMS[a]] = summary(arr[0], 100)
            result[key][ARMS[b]] = summary(arr[1], 100)
            result[key][pair] = summary(arr[1] - arr[0], 100)
    return result


def report(x, w, cuts):
    return {g: section(x[:, :, s, :], w, cuts) for g, s in CELLS.items()}


def decision(cal, ev, roc, usage):
    if any(t[g]["coverage"][0] < 90 for t in (cal, ev) for g in GROUPS) or any(
        u["both"] < 0.90 * (2 * u["references"]) for u in usage
    ):
        return "INCONCLUSIVE: coverage", False
    c = ev["child"]
    point, lo, hi = roc["tar"]["T-A"]
    if (
        hi < 0
        or any(ev[g]["tar"]["T-A"][0] < -2 or ev[g]["fmr"]["T-A"][0] > 0.30 for g in ("child", "adult"))
        or any(ev[g]["tar"]["T-A"][0] < -5 for g in (*GROUPS[1:], "slot0", "slot12"))
    ):
        return "HARM", False
    if (
        point >= 3
        and lo > 0
        and min(c["tar"]["T-A"][:2]) > 0
        and all(0.5 <= c["fmr"][a][0] <= 1.5 for a in ("A", "T"))
        and c["fmr"]["T-A"][2] <= 0.5
    ):
        specific = (
            roc["tar"]["T-D"][0] >= 2
            and roc["tar"]["T-D"][1] > 0
            and c["tar"]["T-D"][1] > 0
            and 0.5 <= c["fmr"]["D"][0] <= 1.5
            and c["fmr"]["T-D"][2] <= 0.5
        )
        return "DEVELOPMENT GAIN", specific
    return ("NULL" if hi < 3 else "INCONCLUSIVE"), False
