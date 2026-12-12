"""Aggregate receipt regression and independent finite partition checks."""

from itertools import product

import pytest

import reconcile


def test_partition_extremes():
    for k in range(1, 5):
        for total in range(k, 10):
            sums = [
                sum(x * x for x in allocation)
                for allocation in product(range(1, total + 1), repeat=k)
                if sum(allocation) == total
            ]
            assert reconcile.squares(total, k) == (min(sums), max(sums))
    assert reconcile.squares(0, 0) == (0, 0)
    assert reconcile.balanced(1, 3) == 1


def test_reject_incompatible_inputs():
    with pytest.raises(ValueError):
        reconcile.count(0.32, 3)
    with pytest.raises(ValueError):
        reconcile.restricted_squares(150, 9, 72821)
    with pytest.raises(ValueError):
        reconcile.squares(2, 3)


def test_aggregate_cross_check():
    report = reconcile.replay()
    rows = list(report["slices"].values())
    assert [s["correct"] for s in rows] == [546, 499, 405, 187]
    assert [s["top5"] for s in rows] == [554, 511, 466, 281]
    assert [s["min_losses_vs_ordinary"] for s in rows] == [0, 2, 59, 100]
    assert [s["leading_error_pair"] for s in rows[1:]] == [8, 64, 102]
    assert [s["min_leading_losses"] for s in rows[1:]] == [0, 49, 87]
    assert rows[-1]["max_gain_without_fixing_leader"] == 13 / 302
    assert rows[-2]["max_gain_without_fixing_leader"] == 10 / 479
    assert report["correct_wrong_abstain_false_withheld"] == {
        "tier1": [409, 2, 150, 0, 63],
        "tier2": [546, 15, 0, 63, 0],
    }
    assert report["accepted_genuine"] == {"1e-3": 1833, "1e-2": 12263}
    bounds = [(71351, 72821), (57746, 72742), (51323, 72579), (12856, 61004)]
    for row, (low, high) in zip(rows, bounds):
        sq = row["queries"] ** 2
        assert row["weight_equivalents"] == [sq / high, sq / low]


def test_receipt_drift(tmp_path, monkeypatch):
    file = tmp_path / "aggregate.json"
    file.write_text("{}")
    monkeypatch.setattr(reconcile, "RECEIPT", file)
    with pytest.raises(ValueError, match="receipt changed"):
        reconcile.replay()
