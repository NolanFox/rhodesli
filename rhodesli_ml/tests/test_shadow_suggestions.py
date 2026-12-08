"""Shadow suggestions: banding, ambiguity, anchor-only galleries."""

import numpy as np

from rhodesli_ml.shadow_suggestions import Bands, suggest, summarize


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_bands_follow_measured_operating_points():
    b = Bands()
    assert [b.label(x) for x in (0.5, 1.0, 1.2, 1.4)] == ["strong", "plausible", "weak", "none"]


def test_runner_up_shown_only_when_close():
    emb = np.stack([unit([1, 0, 0]), unit([1, 0.02, 0]), unit([0, 1, 0])])
    labels = np.array(["A", "B", "C"], dtype=object)
    q = unit([1, 0.01, 0])
    r = suggest(q, emb, labels, np.arange(3))
    assert r["ambiguous"] and [p["identity_id"] for p in r["proposals"]][:2] in (["A", "B"], ["B", "A"])
    r2 = suggest(unit([0, 1, 0.01]), emb, labels, np.arange(3))
    assert not r2["ambiguous"] and len(r2["proposals"]) == 1 and r2["proposals"][0]["identity_id"] == "C"


def test_nothing_shown_beyond_tier2_and_exclusions_respected():
    emb = np.stack([unit([1, 0, 0]), unit([0, 1, 0])])
    labels = np.array(["A", "B"], dtype=object)
    far = unit([0, 0, 1])  # distance sqrt(2) ~ 1.41 to both
    r = suggest(far, emb, labels, np.arange(2))
    assert r["best_band"] == "none" and r["proposals"] == []
    r2 = suggest(unit([1, 0, 0]), emb, labels, np.arange(2), exclude_rows=np.array([0]))
    assert r2["all_ranked"][0]["identity_id"] == "B"


def test_summarize_counts():
    s = summarize([{"best_band": "strong", "ambiguous": False}, {"best_band": "weak", "ambiguous": True},
                   {"best_band": "none", "ambiguous": False}])
    assert s == {"n": 3, "any_suggestion_under_tier2": 2, "strong": 1, "plausible": 0, "weak_only": 1,
                 "ambiguous_with_runner_up": 1}


def test_never_more_than_two_cards():
    emb = np.stack([unit([1, 0, 0]), unit([1, 0.02, 0]), unit([1, 0.04, 0])])
    labels = np.array(["A", "B", "C"], dtype=object)
    r = suggest(unit([1, 0.01, 0]), emb, labels, np.arange(3))
    assert len(r["proposals"]) <= 2
