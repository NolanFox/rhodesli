"""Exact equal-tail confidence limits for simple random sampling without replacement."""

from math import comb


def interval(hits: int, draws: int, population: int) -> list[int]:
    """Return inclusive 95% limits for the count of successes in the population.

    Retain candidate counts for which both inclusive hypergeometric tails
    are at least 1/40. Discreteness can make coverage exceed 95%.
    """
    if any(type(value) is not int for value in (hits, draws, population)):
        raise ValueError("Counts must be integers")
    if population < 1 or not 0 <= hits <= draws <= population:
        raise ValueError("Require positive population and 0 <= hits <= draws <= population")

    total = comb(population, draws)

    def lower(observed):
        # The probability of observing at least this many successes increases
        # with their population count. Search only the feasible count range.
        lo, hi = observed, population - draws + observed
        while lo < hi:
            count = (lo + hi) // 2
            tail = sum(
                comb(count, k) * comb(population - count, draws - k)
                for k in range(observed, min(draws, count) + 1)
            )
            if 40 * tail >= total:
                hi = count
            else:
                lo = count + 1
        return lo

    # The lower limit on failures gives the upper limit on successes.
    return [lower(hits), population - lower(draws - hits)]
