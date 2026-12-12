"""Tests on invented arrays. No development inputs or model sessions."""

import numpy as np
import pytest
from enumeration import summarize as enumerated
import aggregate as agg
import screen


@pytest.mark.parametrize("n", [2, 3, 7, 11])
def test_oracle(n):
    rng = np.random.default_rng(8239 + n)
    for k in (1, 2, 10):
        x = rng.integers(0, 2, (3, n, k, n), dtype=np.int8)
        x[:, rng.random((n, k, n)) < 0.24] = -1
        w = agg.draws(n, 40)
        w[1] = 0
        w[1, 0] = n
        expected = enumerated(x, w)
        actual = agg.summarize(x, w)
        for r in expected:
            np.testing.assert_allclose(actual[r], expected[r], equal_nan=True, rtol=0, atol=0)


def test_no_false_gate():
    flat = np.full((256, 256, 3), 125, dtype=np.uint8)
    a, b, on = screen.treatments(flat)
    assert not on and a is flat and b is flat
    with pytest.raises(ValueError):
        screen.treatments(flat[:128])
    lines = np.repeat((125 + 30 * np.cos(2 * np.pi * screen.X / 5))[:, :, None], 3, axis=2).astype(np.uint8)
    assert not screen.treatments(lines)[2]


def test_periodic():
    tone = 128 + 20 * np.cos(2 * np.pi * screen.X * 0.1875) + 10 * np.cos(2 * np.pi * screen.Y * 0.1875)
    image = np.repeat(tone[:, :, None], 3, axis=2).astype(np.uint8)
    a, b, on = screen.treatments(image)
    assert on and a.std() < b.std() < image.std()
    flat = np.full_like(image, 125)
    layer = screen.screened(flat, "example", 0)
    assert np.array_equal(layer, screen.screened(flat, "example", 0))
    assert not np.array_equal(layer, screen.screened(flat, "example", 12))
    assert abs(layer.mean() - 125) < 2
    assert screen.treatments(layer)[2]


def test_veto():
    def cell():
        return {
            "native": {"coverage": [90]},
            "selective": {"fmr": [0.2]},
            "selective-native": {"tar": [5, 1, 9], "fmr": [0.1, -0.3, 0.5]},
        }

    main = {k: {g: cell() for g in ["adult", "child", "G0", "G1", "G2", "G3", "G4"]} for k in ["clean", "print"]}
    assert agg.decision(main) == "DEVELOPMENT GAIN"
    d = main["print"]["child"]["selective-native"]
    d["fmr"][-1] = 0.51
    assert agg.decision(main) == "INCONCLUSIVE"
    d["tar"] = [1, -2, 3]
    assert agg.decision(main) == "NULL"
    main["print"]["G4"]["selective-native"]["tar"][0] = -5.1
    assert agg.decision(main) == "HARM"
    main["clean"]["adult"]["native"]["coverage"][0] = 69
    assert agg.decision(main).startswith("INCONCLUSIVE")


def test_totals():
    n = 12
    x = np.zeros((3, n, 12, n), np.int8)
    x[1, 2, 2, 2] = 1
    x[1, 2, 3, 3] = 1
    x[0, 3, 4, 3] = 1
    x[0, 3, 5, 4] = 1
    x[:, 1, 2:4, :] = -1
    report = agg.report(x, agg.draws(n, 100))
    r = report["child"]
    assert r["counts"] == dict(
        planned_g=120,
        valid_g=118,
        accepts=[1, 1, 0],
        planned_i=1320,
        valid_i=1298,
        false_accepts=[1, 1, 0],
    )
    assert all(r["selective-native"][t] == 1 for t in ("gains", "losses", "new_false", "removed_false"))
    assert report["slot0"]["counts"]["false_accepts"] == [0, 0, 0]
    assert report["slot12"]["counts"]["false_accepts"] == [1, 1, 0]
    x[1, 1, 2, 0] = 0
    with pytest.raises(ValueError):
        agg.summarize(x, agg.draws(n, 1))


def test_committed_tables():
    from pathlib import Path
    import verify_counts as v

    tables = v.load_tables(Path(__file__).parent)
    verdict, advantage = v.audit(tables)
    assert verdict == agg.decision(tables["primary"])
    assert isinstance(advantage, bool)
    example = tables["primary"]["print"]["child"]
    example["selective-native"]["gains"] += 1
    with pytest.raises(ValueError):
        v.audit(tables)


def test_chord_synthetic():
    from fractions import Fraction
    from operating_points import chord

    common = dict(planned_g=100, valid_g=95, planned_i=500, valid_i=400)
    strict = dict(**common, accepts=[41, 50], false_accepts=[1, 2])
    loose = dict(**common, accepts=[61, 80], false_accepts=[4, 8])
    result = chord(strict, loose, 1)
    assert result["loose_weight"] == Fraction(1, 3)
    assert result["tar_pct"] == 60 and result["delta_pp"] == -1
    assert (result["min_delta_pp"], result["max_delta_pp"]) == (-11, 19)
    with pytest.raises(ValueError):
        chord({**strict, "valid_i": 399}, loose, 1)
    with pytest.raises(ValueError):
        chord(strict, {**loose, "false_accepts": [9, 8]}, 1)
    with pytest.raises(ValueError):
        chord(strict, {**loose, "false_accepts": [2, 2]}, 1)
