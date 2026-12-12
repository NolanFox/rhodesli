"""Direct enumeration for small synthetic draws."""

from math import fsum


def measure(x, w, cut=None):
    """Expand cluster copies and score acquired trials at a shared cutoff."""
    n = len(x)
    if (
        not isinstance(w, list)
        or len(w) != n
        or any(type(k) is not int or k < 0 for k in w)
        or sum(w) != n
    ):
        raise ValueError("expected n nonnegative integer weights totaling n")

    copies = [i for i, k in enumerate(w) for _ in range(k)]
    positives = []
    negatives = []
    planned_g = planned_i = 0
    for i in copies:
        for slot in x[i]:
            planned_g += 1
            if slot[i] is not None:
                positives.append(slot[i])
            for j in copies:
                if i == j:
                    continue
                planned_i += 1
                if slot[j] is not None:
                    negatives.append(slot[j])

    if not positives or not negatives:
        raise ValueError("both classes require acquired trials")

    if cut is None:
        # Integer hundredths keep exact budgets on the first reaching block.
        negatives.sort()
        budget = len(negatives)
        boundary = negatives[(budget - 1) // 100]
        below = sum(d < boundary for d in negatives)
        tied = negatives.count(boundary)
        fraction = (budget - 100 * below) / (100 * tied)
    else:
        boundary, fraction = cut

    def expected(values):
        return fsum(fraction if d == boundary else float(d < boundary) for d in values)

    return dict(
        cut=(boundary, fraction),
        planned_g=planned_g,
        valid_g=len(positives),
        planned_i=planned_i,
        valid_i=len(negatives),
        accepts=expected(positives),
        false_accepts=expected(negatives),
    )
