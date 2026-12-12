"""Paired aggregate ROC and calibration transfer. In-memory anonymous arrays only."""

import numpy as np


ARMS = ("native", "pooled")
GROUPS = ("adult", "G0", "G1", "G2", "G3", "G4")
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
    require(x.ndim == 4 and w.ndim == 2 and x.shape[0] == 2, "shape")
    _, n, k, m = x.shape
    require(n == m == w.shape[1] and n >= 2 and k > 0 and len(w) > 0, "dimensions")
    require(
        w.dtype.kind == "i"
        and (w >= 0).all()
        and (w <= n).all()
        and (w.sum(axis=1) == n).all(),
        "weights",
    )
    require(np.array_equal(np.isnan(x[0]), np.isnan(x[1])), "acquisition changed")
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
    out = np.empty((2, len(w), 2))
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
        np.isfinite(out).all()
        and (out[:, :, 1] > 0).all()
        and (out[:, :, 1] <= 1).all(),
        "cutoff",
    )
    return out


def fixed(value):
    return np.array([[[value, 0.0]], [[value, 0.0]]])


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
    t = evaluate(x, w, cuts)
    g, i = t["accepts"], t["false_accepts"]
    pg, vg, pi, vi = [t[k] for k in ("planned_g", "valid_g", "planned_i", "valid_i")]
    if matched:
        require(np.allclose(i / vi, 0.01, atol=1e-12, rtol=0), "unmatched FMR")
    result = {
        "counts": {
            k: (
                int(v[0])
                if v.ndim == 1 and v.dtype.kind == "i"
                else v[:, 0].tolist()
                if v.ndim == 2
                else float(v[0])
            )
            for k, v in t.items()
        }
    }
    result["coverage"] = summary(vg / pg, 100)
    result["negative_coverage"] = summary(vi / pi, 100)
    result["transitions"] = {
        k: summary(t[k]) for k in ("gains", "losses", "new_false", "removed_false")
    }
    for field, values in dict(
        tar=g / pg, fnmr=(vg - g) / vg, fmr=i / vi, fmp=i / pi
    ).items():
        result[field] = {m: summary(values[a], 100) for a, m in enumerate(ARMS)}
        result[field]["delta"] = summary(values[1] - values[0], 100)
    return result


def report(x, w, cuts):
    return {label: section(x[:, :, s, :], w, cuts) for label, s in CELLS.items()}


def decision(calibration, transfer, matched):
    if any(t[g]["coverage"][0] < 90 for t in (calibration, transfer) for g in GROUPS):
        return "INCONCLUSIVE: coverage"
    child = transfer["child"]
    d, lo, hi = matched["tar"]["delta"]
    if (
        hi < 0
        or any(
            transfer[g]["tar"]["delta"][0] < -2 or transfer[g]["fmr"]["delta"][0] > 0.30
            for g in ("child", "adult")
        )
        or any(transfer[g]["tar"]["delta"][0] < -5 for g in GROUPS[1:])
    ):
        return "HARM"
    if (
        d >= 3
        and lo > 0
        and child["tar"]["delta"][0] > 0
        and child["tar"]["delta"][1] > 0
        and all(0.5 <= child["fmr"][a][0] <= 1.5 for a in ARMS)
        and child["fmr"]["delta"][2] <= 0.50
    ):
        return "DEVELOPMENT GAIN"
    return "NULL" if hi < 3 else "INCONCLUSIVE"
