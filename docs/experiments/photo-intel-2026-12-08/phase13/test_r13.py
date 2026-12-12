"""Invented scalar costs, missing trials and paired resampling only."""

import numpy as np
import pytest
import rates
import crossing
from oracle import combine
from rate_oracle import measure


@pytest.mark.parametrize("n", [2, 5, 11])
def test_differential(n):
    rng = np.random.default_rng(125 + n)
    views = rng.uniform(0, 400, (n, 6, 2, 1))
    fixed = rng.uniform(500, 800, (n, 1))
    views[0, 0, 0] = np.nan
    if n > 2:
        views[1, 1, 1] = np.nan
        fixed[-1] = np.nan
    base = abs(views[:, [0, 2, 3, 4, 5], :, :] - fixed[:, 0])
    extras = [abs(views[:, [0, 2, 3, 4, 5], :, :, None] - views[:, t, :, 0]) for t in (0, 1)]
    available = np.isfinite(views[:, :2, :, 0]).transpose(0, 2, 1)
    expected = combine(
        np.where(np.isnan(base), None, base).tolist(),
        extras[0].tolist(),
        extras[1].tolist(),
        available.tolist(),
    )
    want = np.asarray(expected, dtype=float).reshape(3, n, 10, n)
    x, usage = crossing.schedule(fixed, views)
    np.testing.assert_allclose(x, want, rtol=1e-15, atol=0, equal_nan=True)
    assert usage["both"] + usage["fallback"] == 2 * usage["references"]
    assert usage["fallback"] == (1 if n == 2 else 2)
    flip, _ = crossing.schedule(fixed, views[:, :, ::-1])
    np.testing.assert_array_equal(x[:, :, ::2], flip[:, :, 1::2])
    assert not np.array_equal(x[1], x[2], equal_nan=True)


def test_no_self_or_same_slot():
    views = np.arange(36, dtype=float).reshape(3, 6, 2, 1)
    fixed = np.full((3, 1), 100.0)
    x, _ = crossing.schedule(fixed, views)
    assert x[0, 0, 2, 1] == 96
    assert x[1, 0, 2, 1] == (96 + abs(4 - 13)) / 2
    assert x[2, 0, 2, 1] == (96 + abs(4 - 15)) / 2
    assert x[1, 0, 0, 0] == (100 + 1) / 2
    views[1, 0, 1] = np.nan
    new, u = crossing.schedule(fixed, views)
    assert new[:, 0, 2, 1].tolist() == [96.0] * 3
    assert u["fallback_positive"] == 5 and u["fallback_negative"] == 10
    assert np.isnan(new[:, 1, 1, :]).all()


@pytest.mark.parametrize("n,k", [(5, 5), (9, 4), (12, 1)])
def test_rates(n, k):
    rng = np.random.default_rng(813 + n)
    x = rng.integers(0, 23, (3, n, k, n)).astype(float)
    if n != 5:
        miss = rng.random((n, k, n)) < 0.13
        miss[:, 0, :] = False
        x[:, miss] = np.nan
    w = rates.draws(rng, n, 51)
    w = w[(w > 0).sum(axis=1) > 1]
    cuts = rates.boundaries(x, w)
    for own in (True, False):
        c = cuts if own else np.tile(np.array([[[2.0, 0.31]], [[4.0, 0.8]], [[9.0, 0.12]]]), (1, len(w), 1))
        for a, b in rates.PAIRS.values():
            vals = rates.evaluate(x[[a, b]], w, c[[a, b]])
            for local, arm in enumerate((a, b)):
                z = np.where(np.isnan(x[arm]), None, x[arm]).tolist()
                for j, row in enumerate(w):
                    record = measure(z, row.tolist(), None if own else tuple(c[arm, j]))
                    assert record["cut"] == tuple(c[arm, j])
                    for field in ("accepts", "false_accepts"):
                        assert abs(record[field] - vals[field][local, j]) < 1e-10
                    for field in ("valid_g", "valid_i", "planned_g", "planned_i"):
                        assert record[field] == vals[field][j]
        r = rates.section(x, w, c, matched=own)
        for field in ("tar", "fmr", "fmp", "fnmr"):
            assert r[field]["T-A"][0] == pytest.approx(r[field]["T-D"][0] + r[field]["D-A"][0])


def test_shift():
    rng = np.random.default_rng(372)
    raw = rng.uniform(0.85, 1.7, (14, 10, 14))
    x = np.stack((raw, raw * 0.95, raw * 0.8))
    w = rates.draws(rng, 14, 96)
    cuts = rates.boundaries(x[:, :, 2:], w)
    child = rates.report(x, w, cuts)["child"]
    for contrast in rates.PAIRS:
        assert child["tar"][contrast] == [0.0] * 3
    assert rates.section(x, w[:1], rates.fixed(1.2))["tar"]["T-A"][0] > 0


def test_gate():
    def cell():
        return dict(
            coverage=[95.0],
            tar={"T-A": [3.0, 0.1, 5.0], "T-D": [2.0, 0.1, 4.0]},
            fmr={
                "A": [0.9],
                "D": [1.0],
                "T": [0.98],
                "T-A": [0.08, -0.2, 0.5],
                "T-D": [-0.02, -0.3, 0.3],
            },
        )

    t = {g: cell() for g in rates.CELLS}
    u = [dict(both=18, references=10)] * 2
    m = cell()
    assert rates.decision(t, t, m, u) == ("DEVELOPMENT GAIN", True)
    m["tar"]["T-D"][0] = 1.9
    assert rates.decision(t, t, m, u) == ("DEVELOPMENT GAIN", False)
    t["child"]["fmr"]["T-A"][2] = 0.51
    assert rates.decision(t, t, m, u) == ("INCONCLUSIVE", False)
    m["tar"]["T-A"] = [0, -1, 2.99]
    assert rates.decision(t, t, m, u) == ("NULL", False)
    t["slot0"]["tar"]["T-A"][0] = -5.1
    assert rates.decision(t, t, m, u) == ("HARM", False)
    u[0]["both"] = 17
    assert rates.decision(t, t, m, u)[0].startswith("INCONCLUSIVE")
