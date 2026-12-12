"""Synthetic review graphs, band boundaries and custody checks."""

from collections import Counter
import json

import pytest

import workload as w


def row(a, b, score=0.275, split="development", vote="SAME_PRINT"):
    return dict(a=a, b=b, score=str(score), band=w.band(score), split=split,
                primary_consensus=vote, review_status="PENDING_HUMAN_REVIEW")


def test_chain_is_not_a_clique_and_middle_review_counts_once():
    rows = [row("a", "b"), row("c", "b", vote="SPLIT"), row("c", "d", vote="DIFFERENT"),
            row("e", "f", vote="SAME_SITTING")]
    result = w.report(rows)["splits"]["development"]["all_bands"]
    assert result == dict(comparisons=4, distinct_files=6, reviews_sharing_files=3, components=2,
                          positive=1, without_positive_consensus=3, reader_disagreement=1,
                          agreed_other=2, largest_component=dict(files=4, comparisons=3))


def test_equal_size_components_prefer_more_observed_edges():
    rows = [row("a", "b"), row("b", "c"), row("x", "y"), row("y", "z"), row("z", "x")]
    assert w.graph_counts(rows)["largest_component"] == dict(files=3, comparisons=3)
    assert w.report(rows) == w.report(rows[::-1])
    with pytest.raises(ValueError):
        w.report(rows + [row("b", "a")])


def test_cross_band_sharing_is_separate_from_within_band_and_other_splits():
    data = [row("a", "b"), row("b", "c", 0.5), row("c", "d", 0.5),
            row("d", "e", 0.75, split="held")]
    groups = w.report(data)["splits"]
    low, mid, high = (groups["development"]["bands"][k] for k in w.BANDS)
    assert low["reviews_sharing_files"] == 0
    assert mid["reviews_sharing_files"] == 2
    assert low["reviews_sharing_with_other_bands"] == mid["reviews_sharing_with_other_bands"] == 1
    assert high["components"] == high["comparisons"] == 0
    assert high["largest_component"] == dict(files=0, comparisons=0)
    assert groups["development"]["all_bands"]["distinct_files"] == 4
    assert groups["held"]["all_bands"]["reviews_sharing_files"] == 0
    assert groups["held"]["bands"][w.BANDS[2]]["reviews_sharing_with_other_bands"] == 0


def test_packet_counts_join_by_id_without_using_order():
    a = [dict(id=str(i), label="DIFFERENT" if i else "SAME_PRINT") for i in range(90)]
    b = list(reversed(a))
    b[0] = dict(id="89", label="UNSURE")
    assert w.packet_capacity(a, b) == Counter(DIFFERENT=88, SAME_PRINT=1, SPLIT=1)
    with pytest.raises(ValueError):
        w.packet_capacity(a, b[:-1])
    with pytest.raises(ValueError):
        w.packet_capacity(a + a[:1], b)


def test_validation_and_aggregate_only(monkeypatch):
    monkeypatch.setattr(w, "SIZES", {"development": (2, 1), "held": (1, 1)})
    a = row("synthetic_left", "synthetic_right")
    b = row("private_alpha", "private_beta", .75, "held", "SPLIT")
    scores = {"development": [dict(a, score=.275), dict(a="x", b="y", score=.27499)],
              "held": [dict(b, score=.75)]}
    dev = {w.pair(a): "SAME_PRINT"}
    capacity = Counter(SPLIT=1)
    w.validate([a, b], scores, dev, capacity)
    serialized = json.dumps(w.report([a, b]))
    assert all(r[x] not in serialized for r in (a, b) for x in ("a", "b"))
    for bad in [dict(a, band=w.BANDS[2]), dict(a, score=".3"), dict(a, primary_consensus="SPLIT"),
                dict(a, split="held"), dict(a, a=a["b"], b=a["a"]), dict(a, review_status="edited")]:
        with pytest.raises(ValueError):
            w.validate([bad, b], scores, dev, capacity)
    with pytest.raises(ValueError):
        w.validate([a], scores, dev, capacity)
    with pytest.raises(ValueError):
        w.validate([a, b], scores, dev, Counter(SAME_PRINT=1))
