"""Counter, clock and paired decision checks on invented records."""
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location("sequence", Path(__file__).with_name("sequence.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
EPOCH = datetime(2010, 1, 1)


def test_global_lexical_order_and_reversed_counter():
    p = s.predict(["z1001.jpg", "a1002_x.jpg", "q1004.jpg"])
    assert p["z1001.jpg"] == dict(lexical=None, counter="a1002_x.jpg", reverse=None)
    assert p["a1002_x.jpg"] == dict(lexical="q1004.jpg", counter=None, reverse="z1001.jpg")
    assert p["q1004.jpg"]["reverse"] is None


def test_ambiguous_missing_overflow_no_wrap():
    p = s.predict(["x1000.jpg", "y1000.jpg", "x1001.jpg", "x1002_ab.jpg", "x11002.jpg",
                   "missing.jpg", "x9999.jpg", "x0000.jpg"])
    assert all(r["counter"] is None and r["reverse"] is None for r in p.values())
    with pytest.raises(ValueError):
        s.predict(["a", "a"])


@pytest.mark.parametrize("value", ["2010:01:01 00:00:00", "2010/01/01 00-00-00", "2010-01-01T00:00:00"])
def test_clock(value):
    assert s.parse(value) == EPOCH


@pytest.mark.parametrize("value", [None, "2010:02:29 00:00:00", "2010:01:01", "2010:01:01 00:00:00+01:00"])
def test_bad_clock(value):
    assert s.parse(value) is None


def test_continuation_ties_and_common_support():
    times = {name: EPOCH + timedelta(seconds=t) for name, t in
             zip("abcdefgh", [0, 120, 241, 242, 242, 86399, 86401, 86500])}
    times["i"] = None
    pred = {name: dict.fromkeys(s.METHODS) for name in times}
    pred["g"]["reverse"] = "i"
    actual, counts = s.anchors(pred, times)
    assert actual == {"a": "b", "b": None, "f": None, "h": None}
    assert counts["exclusions"] == dict(tied=2, next_tied=1, unknown_or_tied_prediction=1,
                                        unparsed_or_missing=1)


def test_block_union_external_bridge():
    dates = {name: EPOCH + timedelta(days=i) for i, name in enumerate("abc")}
    parents = s.union_labels([("a", "other"), ("other", "c")])
    days = s.blocks(dates, parents)
    assert days["a"] == days["c"] < days["b"]


def test_wrong_continuation_and_break():
    p = s.predict(["a0002.jpg", "b0001.jpg", "c0003.jpg"])
    times = {name: EPOCH + timedelta(seconds=t) for name, t in zip(p, [1, 0, 400])}
    report = s.evaluate(p, times, {})
    main = report["main"]
    assert main["continuations"] == 1 and main["breaks"] == 2
    assert main["methods"]["lexical"] == dict(suggested=2, correct=0, wrong=2, wrong_at_break=1,
                                              abstain=1, missed=1)
    assert main["methods"]["counter"]["correct"] == 1
    assert report["paired"] == dict(gained=1, lost=0, wrong_avoided=1, wrong_added=0)
    assert report["without_largest"]["rates"]["counter_recovery"] is None
    assert report["bootstrap"]["recovery_delta"]["interval"] == [1, 1]


def test_empty_reference_and_missing_ratios():
    r = s.evaluate(s.predict(["a.jpg"]), {"a.jpg": None}, {})
    assert r["main"]["rates"]["counter_precision"] is None and r["blocks"] == 0
    assert s.decide({"modified": r})[0] == "INCONCLUSIVE"
    json.dumps(r, allow_nan=False)


def test_shuffle_and_draws_reproducible():
    names = [f"item{i:04d}.jpg" for i in range(20)]
    times = {name: EPOCH + timedelta(days=i//5, seconds=i) for i, name in enumerate(names)}
    pred = s.predict(names)
    r = s.evaluate(pred, times, {}, True)
    assert r == s.evaluate(pred, dict(reversed(list(times.items()))), {}, True)
    assert r["bootstrap"]["wrong_saved"] == dict(valid=10000, interval=[0, 0])
    assert r["shuffled_correct_p95"] < 16
    matrix = s.aggregate(s.anchors(pred, times)[0], pred, s.blocks(times, {}))
    draws = np.random.Generator(np.random.PCG64(2026122701)).integers(4, size=(10000, 4))
    vals = s.rates(matrix[draws].sum(axis=1).T)["lexical_precision"]
    assert np.percentile(vals, [2.5, 97.5]).tolist() == r["bootstrap"]["lexical_precision"]["interval"]


def test_decision_ceiling_and_guardrails():
    # Ten invented day blocks, each with 30 anchors, 25 continuations.
    matrix = np.tile([30, 25, 30, 23, 5, 26, 25, 1, 26, 0, 4], (10, 1))
    main = s.point(matrix.sum(axis=0))
    ref = dict(main=main, blocks=10, bootstrap=s.bootstrap(matrix), shuffled_correct_p95=2)
    empty = dict(main=s.point(np.zeros(11, dtype=int)))
    reports = dict(modified=ref, original=empty, digitized=empty)
    assert s.decide(reports)[0] == "ADOPT"
    reports["original"] = dict(main=s.point(np.array([45, 40, 40, 40, 0, 40, 35, 0, 40, 0, 5])))
    assert s.decide(reports) == ("REJECT", "original")
    ref["blocks"] = 4
    assert s.decide(reports)[0] == "INCONCLUSIVE"
    main["methods"]["lexical"]["wrong"] = 5
    assert "ceiling" in s.decide(reports)[1]
    main["rates"]["counter_precision"] = 1
    assert "deterministic" in s.decide(reports)[1]
