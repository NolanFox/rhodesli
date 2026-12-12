"""Fabricated arrays only."""

import numpy as np
import pytest
import rates
from oracle import measure


@pytest.mark.parametrize("n,k", [(5, 5), (8, 2), (10, 10), (12, 1)])
def test_oracle(n, k):
    rng = np.random.default_rng(n * 789 + k)
    x = rng.integers(0, 18, (2, n, k, n)).astype(float)
    if n != 5:
        missing = rng.random((n, k, n)) < 0.09
        missing[:, 0, :] = False
        x[:, missing] = np.nan
    w = rates.draws(rng, n, 61)
    w = w[(w > 0).sum(axis=1) > 1]
    cuts = rates.boundaries(x, w)
    if n == 5:
        assert cuts[0, 0, 1] > 0
    for transfer in (False, True):
        c = (
            cuts
            if not transfer
            else np.tile(np.array([[[5.0, 0.37]], [[2.0, 0.0]]]), (1, len(w), 1))
        )
        vals = rates.evaluate(x, w, c)
        for a in range(2):
            z = np.where(np.isnan(x[a]), None, x[a]).tolist()
            for d, row in enumerate(w):
                result = measure(z, row.tolist(), tuple(c[a, d]) if transfer else None)
                assert tuple(c[a, d]) == result["cut"]
                for label, num in result.items():
                    if label != "cut":
                        actual = (
                            vals[label][a, d]
                            if label in ("accepts", "false_accepts")
                            else vals[label][d]
                        )
                        assert abs(actual - num) < 1e-10


def test_integral_first_and_tied_positive():
    x = np.full((2, 5, 5, 5), 8.0)
    x[:, :, 0, 1] = 4.0
    x[:, 0, 0, 1] = 1.0
    x[:, 0, 0, 0] = 1.0
    x[:, 1, 0, 1] = 1.6
    w = np.ones((1, 5), dtype=np.int64)
    c = rates.boundaries(x, w)
    assert c.tolist() == [[[1.0, 1.0]], [[1.0, 1.0]]]
    v = rates.evaluate(x, w, c)
    assert v["accepts"][0, 0] == v["false_accepts"][0, 0] == 1
    f = rates.evaluate(x, w, rates.fixed(1))
    assert f["accepts"][0, 0] == f["false_accepts"][0, 0] == 0


def test_global_shift():
    rng = np.random.default_rng(33)
    x = rng.uniform(0.9, 1.85, (13, 10, 13))
    y = np.stack((x, x * 0.8))
    w = rates.draws(rng, 13, 111)
    result = rates.section(y, w, rates.boundaries(y, w), matched=True)
    assert result["tar"]["delta"] == [0.0, 0.0, 0.0]
    z = rates.section(y, w[:1], rates.fixed(1.2))
    assert z["tar"]["delta"][0] > 0 and z["fmr"]["delta"][0] > 0


def test_repeated_and_missing():
    x = np.full((2, 4, 2, 4), 5.0)
    w = np.array([[1, 1, 1, 1], [0, 2, 2, 0]])
    x[:, 1, 0, :] = np.nan
    s = rates.section(x, w, rates.boundaries(x, w), True)
    assert np.isclose(s["tar"]["native"][0], 0.875)
    assert s["counts"]["valid_i"] == 21 and s["counts"]["planned_i"] == 24
    with pytest.raises(ValueError):
        rates.boundaries(x, np.array([[0, 0, 4, 0]]))
    x[0, 0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        rates.boundaries(x, w)


def test_gate():
    def cell():
        return dict(
            coverage=[96.0],
            tar={"delta": [4.0, 1.0, 9.0]},
            fmr={"native": [0.91], "pooled": [1.0], "delta": [0.09, -0.4, 0.49]},
        )

    t = {g: cell() for g in rates.CELLS}
    m = cell()
    assert rates.decision(t, t, m) == "DEVELOPMENT GAIN"
    t["child"]["fmr"]["delta"][2] = 0.51
    assert rates.decision(t, t, m) == "INCONCLUSIVE"
    m["tar"]["delta"] = [1.0, 0.0, 2.9]
    assert rates.decision(t, t, m) == "NULL"
    t["G4"]["tar"]["delta"][0] = -6.0
    assert rates.decision(t, t, m) == "HARM"
    t["G3"]["coverage"] = [89.0]
    assert rates.decision(t, t, m) == "INCONCLUSIVE: coverage"


def test_totals_and_bad_rate():
    from pathlib import Path
    from verify_tables import load, replay
    from check_aggregates import check_partition

    root = Path(__file__).resolve().parent
    assert replay(root) == "NULL"
    t = load(root)["transfer"]
    t["child"]["counts"]["accepts"][1] += 1
    with pytest.raises(ValueError):
        check_partition(t, 68)
