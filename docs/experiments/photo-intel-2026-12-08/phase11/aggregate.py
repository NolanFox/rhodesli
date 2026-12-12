"""All-trial and conditional performance under paired whole-lineage resampling."""

import numpy as np

METHODS = ("native", "selective", "smooth")
RATES = ("tar", "coverage", "fnmr", "fmr", "fmp")


def draws(n, count=10000):
    idx = np.random.Generator(np.random.PCG64(110612)).integers(0, n, size=(count, n), dtype=np.int64)
    w = np.zeros_like(idx)
    np.add.at(w, (np.arange(count)[:, None], idx), 1)
    return np.vstack((np.ones(n, dtype=np.int64), w))


def check(x, w):
    if x.dtype != np.int8 or x.ndim != 4 or w.ndim != 2:
        raise ValueError("invalid trial arrays")
    m, n, slots, refs = x.shape
    if min(m, slots, len(w)) < 1 or n < 2 or refs != n or w.shape[1] != n:
        raise ValueError("invalid dimensions")
    if (x < -1).any() or (x > 1).any() or not np.all((x == -1) == (x[0] == -1)):
        raise ValueError("invalid code or changing coverage")
    if w.dtype.kind not in "iu" or (w < 0).any() or not np.all(w.sum(axis=1) == n):
        raise ValueError("invalid draws")


def ratio(a, b):
    return np.divide(a, b, out=np.full_like(a, np.nan, dtype=np.float64), where=b > 0)


def ordered(matrix, w):
    # For each off-diagonal pair the weight is copies of the probe times copies of the reference.
    matrix = matrix.copy()
    np.fill_diagonal(matrix, 0)
    return np.einsum("ij,ij->i", w @ matrix, w)


def components(x, weights):
    check(x, weights)
    w = weights.astype(np.float64, copy=False)
    m, n, slots, _ = x.shape
    own = np.diagonal(x, axis1=1, axis2=3)
    gp = n * slots
    ip = (n * n - np.square(w).sum(axis=1, keepdims=True)) * slots
    g = w @ (own[0] >= 0).sum(axis=0)[:, None]
    ga = w @ (own == 1).sum(axis=1).T
    e = ordered((x[0] >= 0).sum(axis=1), w)[:, None]
    ia = np.column_stack([ordered((u == 1).sum(axis=1), w) for u in x])
    rates = dict(
        tar=ga / gp,
        coverage=np.broadcast_to(g / gp, ga.shape),
        fnmr=ratio(g - ga, g),
        fmr=ratio(ia, e),
        fmp=ratio(ia, ip),
    )
    counts = dict(
        planned_g=gp,
        valid_g=int(g[0, 0]),
        accepts=ga[0].astype(int).tolist(),
        planned_i=int(ip[0, 0]),
        valid_i=int(e[0, 0]),
        false_accepts=ia[0].astype(int).tolist(),
    )
    return rates, counts, own


def summarize(x, w):
    return components(x, w)[0]


def bounds(values):
    if not np.all(np.isfinite(values)):
        raise ValueError("undefined denominator, inconclusive")
    lo, hi = np.quantile(values[1:], [0.025, 0.975], method="linear")
    return [float(100 * v) for v in (values[0], lo, hi)]


def section(x, w):
    rates, totals, own = components(x, w)
    result = {"counts": totals}
    for j, method in enumerate(METHODS):
        result[method] = {r: bounds(v[:, j]) for r, v in rates.items()}
    for a, b in ((1, 0), (2, 0), (1, 2)):
        cell = {r: bounds(v[:, a] - v[:, b]) for r, v in rates.items()}
        cell.update(
            gains=int(((own[a] == 1) & (own[b] == 0)).sum()),
            losses=int(((own[a] == 0) & (own[b] == 1)).sum()),
        )
        change = (x[a] == 1).astype(np.int8) - (x[b] == 1).astype(np.int8)
        index = np.arange(x.shape[1])
        change[index, :, index] = 0
        cell.update(new_false=int((change > 0).sum()), removed_false=int((change < 0).sum()))
        result[METHODS[a] + "-" + METHODS[b]] = cell
    return result


def report(x, w):
    cells = {
        "adult": slice(2),
        "child": slice(2, None),
        "slot0": slice(2, None, 2),
        "slot12": slice(3, None, 2),
    }
    cells.update({f"G{i}": slice(2 + 2 * i, 4 + 2 * i) for i in range(5)})
    return {name: section(x[:, :, s, :], w) for name, s in cells.items()}


def decision(main):
    delta = "selective-native"
    p = main["print"]["child"]
    d, lo, hi = p[delta]["tar"]
    f, _, fu = p[delta]["fmr"]
    if any(
        c["native"]["coverage"][0] < 70
        for sets in main.values()
        for tag, c in sets.items()
        if not tag.startswith("slot")
    ):
        return "INCONCLUSIVE: coverage"
    if (
        f > 0.30
        or hi < 0
        or any(
            main[arm][key][delta]["tar"][0] < -2
            for arm, key in [("clean", "child"), ("clean", "adult"), ("print", "adult")]
        )
        or any(main["print"][f"G{i}"][delta]["tar"][0] < -5 for i in range(5))
    ):
        return "HARM"
    if d >= 5 and lo > 0 and fu <= 0.50 and p["selective"]["fmr"][0] <= 1:
        return "DEVELOPMENT GAIN"
    return "NULL" if hi < 5 else "INCONCLUSIVE"
