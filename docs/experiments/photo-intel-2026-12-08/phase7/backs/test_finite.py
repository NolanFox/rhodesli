"""Synthetic checks using full enumeration of small samples without replacement."""

from collections import Counter
import importlib.util
from itertools import combinations
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("backs_finite", Path(__file__).with_name("finite.py"))
finite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finite)
interval = finite.interval


def test_census_and_no_draws():
    for hits in range(8):
        assert interval(hits, 7, 7) == [hits, hits]
    assert interval(0, 0, 7) == [0, 7]


def test_zero_all_and_mixed_samples():
    assert interval(0, 5, 10) == [0, 3]
    assert interval(5, 5, 10) == [7, 10]
    assert interval(2, 4, 10) == [2, 8]


def test_includes_exact_tail_boundary():
    assert interval(1, 1, 40) == [1, 40]
    assert interval(0, 1, 40) == [0, 39]
    assert interval(1, 1, 41) == [2, 41]
    assert interval(0, 1, 41) == [0, 39]


@pytest.mark.parametrize(
    "args",
    [(-1, 3, 5), (4, 3, 5), (0, -1, 5), (0, 5, 4), (0, 0, 0), (True, 1, 2), (1, 2.0, 3), (1, 2, "3")],
)
def test_invalid_inputs(args):
    with pytest.raises(ValueError):
        interval(*args)


def test_exhaustive_tail_inversion_and_coverage():
    for population in range(1, 11):
        for draws in range(population + 1):
            limits = [interval(h, draws, population) for h in range(draws + 1)]
            for true_count in range(population + 1):
                urn = [1] * true_count + [0] * (population - true_count)
                counts = Counter(map(sum, combinations(urn, draws)))
                total = sum(counts.values())
                covered = 0
                for h, (low, high) in enumerate(limits):
                    left = sum(counts[k] for k in range(h + 1))
                    right = sum(counts[k] for k in range(h, draws + 1))
                    accepted = low <= true_count <= high
                    assert accepted == (40 * min(left, right) >= total)
                    if accepted:
                        covered += counts[h]
                assert 20 * covered >= 19 * total
