"""Synthetic checks for the exploratory same-sitting study."""

import json

import pytest

import development as study


def fixture():
    flags = [dict(a=f"left{i}", b=f"right{i}", inliers=50, m2=True, b0=False) for i in range(134)]
    # An unreviewed flag connects two eligible observations through shared files.
    flags[-1].update(a="right0", b="left10")
    scores = [dict(r, score=.75, support=.5) for r in flags[:60]]
    key = [dict(a=f"right{i}", b=f"left{i}", id=i, inliers=50,
                group="cand" if i < 60 else "control") for i in range(80)]
    first = [dict(id=i, label="SAME_SITTING" if i < 10 else "DIFFERENT" if i < 17 else "SAME_PRINT")
             for i in range(80)]
    second = [dict(r) for r in first]
    for i in range(17, 24):
        second[i]["label"] = "SAME_SITTING"
    return key, first, second[::-1], flags, scores


def test_matching_exclusion_and_bridges():
    records, excluded = study.sample(*fixture())
    assert excluded == {"SAME_PRINT": 36, "disagreement": 7}
    assert len(records) == 17 and sum(r[1] for r in records) == 10
    assert records[0][0] == records[10][0]
    assert [r[0] for r in records] == [*range(10), 0, *range(10, 16)]
    result = study.summarize(records)
    assert result["components"] == 16 and result["largest_eligible_block"] == 2
    assert result["estimates"]["score"]["component95"] == [.5, .5]
    assert result["estimates"]["score"]["ties"] == 70
    assert "left0" not in json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("error", ["vote", "dup", "direction", "fit", "overlap", "label", "selection"])
def test_bad_frames_fail_closed(error):
    key, a, b, flags, scores = fixture()
    if error == "vote":
        a[0]["id"] = a[1]["id"]
    elif error == "dup":
        flags[-1].update(a=flags[1]["b"], b=flags[1]["a"])
    elif error == "direction":
        scores[2].update(a="right2", b="left2")
    elif error == "fit":
        scores[0]["inliers"] = 51
    elif error == "overlap":
        scores[0]["support"] = float("nan")
    elif error == "label":
        a[0]["label"] = "unknown"
    else:
        a[0]["label"] = "DIFFERENT"
    with pytest.raises(ValueError):
        study.sample(key, a, b, flags, scores)


def test_ties_direction_and_invalid_draws():
    records = [(0, True, 1, .8, .1), (1, False, 3, .4, .1)]
    result = study.summarize(records)
    assert 4700 < result["undefined_draws"] < 5300
    assert result["invalid_omissions"] == 2
    assert result["sparse_uncertainty"]
    assert result["estimates"]["score"]["omit_one_range"] is None
    assert result["estimates"]["score"]["paired_change95"] == [1, 1]
    assert result["estimates"]["inliers"]["auroc"] == 0
    assert result["estimates"]["support"]["auroc"] == .5
    assert result == study.summarize(records)


def test_omission_and_paired_resampling():
    records = [(0, True, 1, .1, .4), (0, False, 2, .2, .4),
               (1, True, 4, .4, .8), (1, False, 3, .3, .8)]
    result = study.summarize(records)
    assert result["valid_draws"] == 10000
    score = result["estimates"]["score"]
    assert score["omit_one_range"] == [0, 1]
    assert score["component95"] == [0, 1]
    assert score["paired_change95"] == [0, 0]
    assert result["estimates"]["support"]["ties"] == 2


def test_exact_priority_boundaries_and_no_secondary_substitution():
    # 14 of 20 wins vs 13 of 20. Floating subtraction can round the gain below .05.
    records = [(0, True, 13.5, .725, 1.)] + [(1, False, i, i / 20, 0.) for i in range(1, 21)]
    assert study.summarize(records)["prioritize_fresh_study"]
    records[0] = (0, True, 13.5, .675, 1.)
    assert not study.summarize(records)["prioritize_fresh_study"]
