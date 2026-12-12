"""Synthetic checks and regression against the aggregate development release."""

from itertools import combinations, product

import pytest

import b2_mechanism as audit


def test_all_single_transitions():
    for clean, combined in product(range(3), repeat=2):
        t = [0] * 9
        t[clean * 3 + combined] = 1
        r = audit.partition(t)
        expected = int(clean == 0) - int(combined == 0)
        assert r["loss"] == r["crossings"] + r["acquisition"] == expected
        assert r["common"] == (2 not in (clean, combined))
        assert r["crossings"] == expected * r["common"]


def test_common_subset_limits_attained():
    for cr, rc, same in product(range(4), repeat=3):
        t = (same, cr, 1, rc, 0, 2, 3, 0, 4)
        values = [1] * cr + [-1] * rc + [0] * same
        for keep in range(len(values) + 1):
            sums = list(map(sum, combinations(values, keep)))
            assert audit.subset_bounds(t, keep) == (min(sums), max(sums))


def test_resampling_envelope_on_clustered_and_mixed_signs():
    # Both arrangements have identical marginal counts and different dependence.
    for groups in (((1, 1), (1, 1), (0, 0), (0, 0), (-1, -1)), ((1, -1), (0, 1), (0, -1), (1, 0), (1, 0))):
        low, high = audit.envelope(4, 2, 10, 5)
        outcomes = [10 * sum(draw) for draw in product(list(map(sum, groups)), repeat=5)]
        assert sum(x < low for x in outcomes) <= len(outcomes) / 40
        assert sum(x > high for x in outcomes) <= len(outcomes) / 40
    assert audit.envelope(0, 0, 102) == (0, 0)
    assert audit.envelope(102, 0, 102) == (100, 100)
    assert audit.envelope(0, 102, 102) == (-100, -100)


def test_invalid_aggregates():
    for t in ([0] * 8, [1] * 8 + [-1], [0] * 8 + [True]):
        with pytest.raises(ValueError):
            audit.partition(t)
    with pytest.raises(ValueError):
        audit.subset_bounds(audit.TABLES["Adult"], 196)
    with pytest.raises(ValueError):
        audit.envelope(1, 2, 103)
    with pytest.raises(ValueError):
        audit.envelope(90, 13, 102)
    with pytest.raises(ValueError):
        audit.age_envelope(205, 101, 204)


def test_development_counts_and_bounds(capsys):
    rows = list(audit.TABLES.values())
    adult = audit.partition(rows[0])
    assert (adult["clean"], adult["combined"], adult["common"]) == (201, 196, 195)
    assert adult["loss"] == adult["acquisition"] == 5
    kids = tuple(map(sum, zip(*rows[1:])))
    assert kids == (471, 238, 16, 4, 280, 1, 0, 0, 10)
    r = audit.partition(kids)
    assert r == dict(
        planned=1020,
        clean=725,
        combined=475,
        clean_missing=10,
        combined_missing=27,
        common=993,
        crossings=234,
        acquisition=16,
        loss=250,
    )
    assert audit.subset_bounds(kids, 950) == (191, 238)
    assert audit.age_envelope(980, 475, 1020) == (33.72, 64.45)
    audit.replay()
    output = capsys.readouterr().out
    assert "[27.45, 49.51, 22.06]" in output
    assert "crossing envelope (12.04, 35.02)" in output
    assert "loss envelope (13.32, 36.81)" in output
