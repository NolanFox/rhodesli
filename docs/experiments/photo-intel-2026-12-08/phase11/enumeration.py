"""Small synthetic bootstrap oracle, enumerating ordered trials."""

import numpy as np


def summarize(x, w):
    """Return draw-by-method rates. Undefined ratios remain NaN."""
    if type(x) is not np.ndarray or x.dtype != np.int8 or x.ndim != 4:
        raise ValueError("x must be a four-dimensional int8 array")
    methods, n, slots, references = x.shape
    if references != n or min(methods, n, slots) == 0:
        raise ValueError("x requires nonempty axes and equal cluster axes")
    if np.any((x < -1) | (x > 1)):
        raise ValueError("invalid outcome code")
    if np.any((x == -1) != (x[0] == -1)):
        raise ValueError("methods must share missing trials")
    if type(w) is not np.ndarray or w.ndim != 2 or w.dtype.kind not in "iu":
        raise ValueError("w must be a two-dimensional integer array")
    if w.shape[1] != n or not len(w):
        raise ValueError("w requires at least one draw and one column per cluster")
    if np.any(w < 0) or any(sum(map(int, row)) != n for row in w):
        raise ValueError("multiplicities must be nonnegative and sum to n")

    rates = {key: np.full((len(w), methods), np.nan) for key in ("tar", "coverage", "fnmr", "fmr", "fmp")}
    for draw, row in enumerate(w):
        copies = [i for i, count in enumerate(row) for _ in range(int(count))]
        for method in range(methods):
            genuine = impostors = 0
            ga = gr = ia = ir = 0
            for i in copies:
                for slot in range(slots):
                    genuine += 1
                    outcome = int(x[method, i, slot, i])
                    ga += outcome == 1
                    gr += outcome == 0
                    for j in copies:
                        if i == j:
                            continue
                        impostors += 1
                        outcome = int(x[method, i, slot, j])
                        ia += outcome == 1
                        ir += outcome == 0

            for key, numerator, denominator in (
                ("tar", ga, genuine),
                ("coverage", ga + gr, genuine),
                ("fnmr", gr, ga + gr),
                ("fmr", ia, ia + ir),
                ("fmp", ia, impostors),
            ):
                if denominator:
                    rates[key][draw, method] = numerator / denominator
    return rates
