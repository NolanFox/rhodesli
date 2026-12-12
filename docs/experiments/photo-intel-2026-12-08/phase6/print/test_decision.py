import pytest

from baseline import m3
from decision import choose, labels


def test_first_cut_preserving_all_positives_after_removing_one_negative():
    data = [(.80, True)] * 19 + [(.10, False), (.40, False)]
    result = choose(data)
    assert result["kept"] == 19 and result["threshold"] == .425 and not result["fallback"]


def test_precision_exactly_on_boundary_and_equal_scores_stay_together():
    result = choose([(.65, True)] * 19 + [(.65, False)])
    assert result["threshold"] == .05 and not result["fallback"]
    assert result["kept"] == 20


def test_fallback_f1_and_minimum_count():
    result = choose([(.95, True)] * 14 + [(.35, False)] * 8)
    assert result["fallback"] and result["threshold"] == .375
    assert choose([(.8, False)])["threshold"] == .05


def test_stricter_geometry_requires_retrieval():
    assert not m3(None)
    assert not m3(dict(m2=False, inliers=300, hamming=3))
    assert m3(dict(m2=True, inliers=250, hamming=14))
    assert not m3(dict(m2=True, inliers=249, hamming=14))


def test_duplicate_missing_and_extra_votes_fail():
    one = {"id": "a", "label": "UNSURE"}
    assert labels([one], {"a"}) == {"a": "UNSURE"}
    for rows in ([], [one, one], [dict(one, id="b")], [dict(one, label="other")]):
        with pytest.raises(ValueError):
            labels(rows, {"a"})
