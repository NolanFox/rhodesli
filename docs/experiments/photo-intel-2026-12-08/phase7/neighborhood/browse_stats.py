"""Aggregate browse statistics for the caller's validated direct-edge frame."""

import numpy as np

FILES = 636
COMPONENTS = 65
PRIMARY = 20
RADII = (1, 5, 10, 20, 40)
POSITIVE = ("SAME_PRINT", "SAME_SITTING")
STATUSES = (*POSITIVE, "DIFFERENT", "UNRESOLVED")
METHODS = ("ordinary", "embedded")


def _memberships(row, radius):
    ordinary = row["ordinary"] <= radius
    embedded = row["embedded"] <= radius
    yield "all"
    if ordinary:
        yield "ordinary"
    if embedded:
        yield "embedded"
    if ordinary and embedded:
        yield "shared"
    elif ordinary:
        yield "ordinary_only"
    elif embedded:
        yield "embedded_only"
    else:
        yield "neither"


def _paired(left, right):
    return dict(ordinary=len(left), embedded=len(right), shared=len(left & right), union=len(left | right))


def _wins(rows, radius, statuses):
    ordinary, embedded = set(), set()
    for r in rows:
        if r["status"] in statuses:
            if r["ordinary"] <= radius < r["embedded"]:
                ordinary.add(r["component"])
            if r["embedded"] <= radius < r["ordinary"]:
                embedded.add(r["component"])
    return ordinary, embedded


def _gains(rows, radius, statuses):
    # Edge indices count direct observations once. Component sets collapse repeated links.
    inside = [{i for i, r in enumerate(rows) if r["status"] in statuses and r[method] <= radius}
              for method in METHODS]
    edges = _paired(*inside)
    reached = _paired(*({rows[i]["component"] for i in group} for group in inside))
    ordinary, embedded = _wins(rows, radius, statuses)
    possible_ordinary, possible_embedded = _wins(rows, radius, ("UNRESOLVED",))
    lost = len(possible_ordinary - ordinary)
    extra = len(possible_embedded - embedded)
    difference = len(embedded) - len(ordinary)
    return dict(
        edges=edges, reached=reached, edge_gain=edges["embedded"] - edges["ordinary"],
        reached_gain=reached["embedded"] - reached["ordinary"],
        wins=dict(ordinary=len(ordinary), embedded=len(embedded)),
        support=len(ordinary) + len(embedded), D=difference,
        unresolved_only=dict(ordinary=lost, embedded=extra),
        bounds=[difference - lost, difference + extra],
    )


def _window(rows, radius):
    windows = ("all", *METHODS, "shared", "ordinary_only", "embedded_only", "neither")
    counts = {wave: {name: dict.fromkeys(STATUSES, 0) for name in windows}
              for wave in ("all", "early", "late")}
    for r in rows:
        for name in _memberships(r, radius):
            for wave in ("all", r["wave"]):
                counts[wave][name][r["status"]] += 1
    comparisons = sum(FILES - gap for gap in range(1, radius + 1))
    return dict(comparisons=comparisons, counts=counts, combined=_gains(rows, radius, POSITIVE),
                **{status: _gains(rows, radius, (status,)) for status in POSITIVE})


def _decision(combined):
    low, high = combined["bounds"]
    if combined["support"] < 8:
        return "INCONCLUSIVE"
    if low >= 5:
        return "ADOPT"
    return "REJECT" if high < 5 else "INCONCLUSIVE"


def _uncertainty(rows):
    ordinary, embedded = _wins(rows, PRIMARY, POSITIVE)
    signs = np.array([int(i in embedded) - int(i in ordinary) for i in range(COMPONENTS)])
    rng = np.random.Generator(np.random.PCG64(2026123101))
    indices = rng.integers(0, COMPONENTS, size=(10000, COMPONENTS))
    samples = signs[indices].sum(axis=1)
    omitted = signs.sum() - signs
    return dict(bootstrap=np.percentile(samples, [2.5, 97.5], method="linear").tolist(),
                leave_one_out=[int(omitted.min()), int(omitted.max())])


def _controls(rows):
    confirmed = [r for r in rows if r["status"] in POSITIVE]
    endpoints = np.array([(r["a"], r["b"]) for r in confirmed], dtype=int).reshape(-1, 2)
    a, b = endpoints.T
    rng = np.random.Generator(np.random.PCG64(2026123102))
    totals = np.empty(10000, dtype=int)
    for i in range(len(totals)):
        ranks = rng.permutation(FILES)
        totals[i] = np.count_nonzero(np.abs(ranks[a] - ranks[b]) <= PRIMARY)
    median, upper = np.percentile(totals, [50, 95], method="linear").tolist()
    observed = {m: sum(r[m] <= PRIMARY for r in confirmed) for m in METHODS}
    reversed_rank = np.arange(FILES - 1, -1, -1)
    # Embedded inputs supply a gap, not endpoints. Check reversal for every
    # possible placement of each observed gap, including both ends of the order.
    same = all(abs(reversed_rank[r["a"]] - reversed_rank[r["b"]]) == r["ordinary"] for r in rows)
    for gap in {r["embedded"] for r in rows}:
        same = same and bool(np.all(np.abs(reversed_rank[gap:] - reversed_rank[:-gap]) == gap))
    return dict(permutation=dict(median=median, p95=upper), observed=observed, reversal_equal=same)


def assess(rows):
    """Return aggregate results for validated rows, without reading or writing files."""
    rows = list(rows)
    radii = {str(d): _window(rows, d) for d in RADII}
    primary = radii[str(PRIMARY)]["combined"]
    return dict(decision=_decision(primary), primary_radius=PRIMARY, radii=radii,
                uncertainty=_uncertainty(rows), controls=_controls(rows))
