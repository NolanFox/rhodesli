"""Arithmetic for a crossed two-slot cost schedule."""


def _copy_schedule(base):
    # Repeated rows in a list-built input may share storage.
    return [[[row.copy() for row in slots] for slots in categories] for categories in base]


def combine(base, other, mid, present):
    """Return independent base, other-mean and mid-mean schedules."""
    unchanged = _copy_schedule(base)
    other_mean = _copy_schedule(base)
    mid_mean = _copy_schedule(base)
    for i, categories in enumerate(base):
        for g, slots in enumerate(categories):
            for s, costs in enumerate(slots):
                t = 1 - s
                for j, cost in enumerate(costs):
                    if cost is None or not all(present[j][t]):
                        continue
                    other_mean[i][g][s][j] = (cost + other[i][g][s][j][t]) / 2
                    mid_mean[i][g][s][j] = (cost + mid[i][g][s][j][t]) / 2
    return unchanged, other_mean, mid_mean
