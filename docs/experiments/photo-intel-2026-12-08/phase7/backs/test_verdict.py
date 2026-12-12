"""Synthetic fixed queues, controls and paired decisions."""

import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from verdict import LABELS, assess
finally:
    sys.path.pop(0)


MARK = "BACK_WITH_WRITING_OR_STAMP"
BLANK = "BACK_BLANK"
FRONT = "PHOTO_FRONT"
UNSURE = "UNSURE"


def score(*, hits=(), left=None, right=None):
    # One triple, four suffix/blind, four ink/blind and five suffix/ink.
    lists = {
        "suffix": [*range(5), *range(9, 44)],
        "ink": [0, *range(5, 14), *range(44, 74)],
        "blind": [*range(9), *range(74, 105)],
    }
    key = [dict(id=f"study-{i}", group="study", key=i) for i in range(105)]
    key += [dict(id=f"repeat-{i}", group="repeat", key=i) for i in range(5)]
    key += [dict(id=f"{g}-{i}", group=g, variant=i) for g in ("positive", "negative") for i in range(3)]
    first = {row["id"]: MARK if row["group"] == "positive" or row.get("key") in hits else FRONT for row in key}
    second = first.copy()
    for reader, changes in ((first, left or {}), (second, right or {})):
        reader.update(changes)
        for i in range(5):
            if f"repeat-{i}" not in changes:
                reader[f"repeat-{i}"] = reader[f"study-{i}"]
    report = assess(lists, key[::-1], first, second)
    assert "study-" not in json.dumps(report, allow_nan=False)
    return report


def test_zero_resolved_rejects_and_probability_intervals():
    assert len(LABELS) == 7
    report = score()
    assert report["decision"] == "REJECT"
    assert report["recommended"] is None and report["passing"] == []
    assert not report["propose_blind_documentary_year"]
    assert report["union"]["n"] == 105
    for method, size, top in (("suffix", 65, 3), ("blind", 321, 26)):
        arm = report["arms"][method]
        assert arm["n"] == 40 and arm["agreement"] == 40
        for outcome in ("hits", "secure_backs"):
            ci = arm["intervals"][outcome]
            assert ci == {"population": size, "count": [0, top], "fraction": [0, top / size]}
    assert "intervals" not in report["arms"]["ink"]


def test_consensus_and_shared_ambiguities():
    left = {"study-1": MARK, "study-2": UNSURE, "study-3": BLANK, "study-4": "MOUNT_OR_CARD",
            "study-9": "DOCUMENT", "study-10": "OTHER", "study-11": UNSURE}
    right = dict(left, **{"study-1": BLANK, "study-11": "DOCUMENT"})
    report = score(hits=[0, 14, 74], left=left, right=right)
    arm = report["arms"]["suffix"]
    assert arm["agreement"] == 38 and arm["disagreements"] == 2
    assert arm["abstentions"] == {"first": 2, "second": 1}
    assert arm["unresolved"] == 3 and arm["secure_backs"] == 3
    assert arm["hits"] == 2 and arm["yield"] == 2 / 40
    assert arm["consensus"] == {FRONT: 31, MARK: 2, BLANK: 1, "DOCUMENT": 1, "OTHER": 1,
                                "MOUNT_OR_CARD": 1, UNSURE: 1}
    assert arm["bounds"] == {"hits": [2, 5], "secure_backs": [3, 6]}
    assert arm["intervals"]["hits"] != arm["intervals"]["secure_backs"]
    assert report["arms"]["ink"]["bounds"]["hits"] == [1, 2]
    assert report["union"]["hits"] == 3
    assert report["propose_blind_documentary_year"]
    comparison = report["comparisons"]["suffix"]
    assert comparison["shared_hits"] == comparison["candidate_only_hits"] == comparison["blind_only_hits"] == 1
    assert comparison["gain"] == 0 and comparison["bounds"] == [0, 1]


@pytest.mark.parametrize(
    "s,i,missing_blind,missing_suffix,decisions,overall,winner",
    [
        (5, 0, 0, 0, ("ADOPT", "REJECT"), "ADOPT", "suffix"),
        (4, 0, 0, 0, ("REJECT", "REJECT"), "REJECT", None),
        (5, 0, 1, 0, ("INCONCLUSIVE", "REJECT"), "INCONCLUSIVE", None),
        (4, 5, 0, 1, ("INCONCLUSIVE", "ADOPT"), "ADOPT", "ink"),
        (6, 6, 0, 0, ("ADOPT", "ADOPT"), "ADOPT", "suffix"),
        (6, 7, 0, 0, ("ADOPT", "ADOPT"), "ADOPT", "ink"),
    ],
)
def test_thresholds(s, i, missing_blind, missing_suffix, decisions, overall, winner):
    left = {"study-74": UNSURE} if missing_blind else {}
    if missing_suffix:
        left["study-43"] = UNSURE
    report = score(hits=[*range(14, 14+s), *range(44, 44+i)], left=left)
    assert report["decision"] == overall and report["recommended"] == winner
    assert tuple(report["comparisons"][m]["decision"] for m in ("suffix", "ink")) == decisions
    assert report["comparisons"]["suffix"]["gain_fraction"] == s / 40
    assert report["comparisons"]["suffix"]["bounds"] == [s - missing_blind, s + missing_suffix]


def test_passing_tiebreaks_in_order():
    # A shared suffix/blind uncertainty only reduces the ink lower bound.
    report = score(hits=[*range(14, 21), *range(44, 52)], left={"study-1": UNSURE, "study-2": UNSURE})
    assert report["recommended"] == "suffix" and set(report["passing"]) == {"suffix", "ink"}
    report = score(hits=[*range(14, 21), *range(44, 52)], left={"study-1": UNSURE})
    assert report["recommended"] == "ink"


@pytest.mark.parametrize("bad", [{"positive-0": FRONT, "positive-1": BLANK}, {"negative-0": MARK},
                                  {"repeat-0": MARK, "repeat-1": UNSURE}])
@pytest.mark.parametrize("side", ["left", "right"])
def test_control_failure_overrides_both_comparisons(side, bad):
    report = score(hits=range(14, 22), **{side: bad})
    assert not report["controls"]["passed"]
    assert not report["inference_valid"] and not report["propose_blind_documentary_year"]
    assert report["decision"] == "INCONCLUSIVE" and not report["passing"] and report["recommended"] is None
    assert all(c["decision"] == "INCONCLUSIVE" for c in report["comparisons"].values())
    assert report["arms"]["suffix"]["intervals"]["hits"]["count"][0] >= 8


def test_minimum_passing_controls():
    report = score(left={"positive-0": UNSURE, "repeat-0": BLANK, "negative-0": UNSURE})
    assert report["controls"]["passed"]
    assert report["controls"]["first"] == {"positive_hits": 2, "negative_hits": 0, "repeat_matches": 4, "passed": True}


def test_negative_gain_and_blank_only():
    report = score(hits=[0, 74, 75], left={"study-76": UNSURE, "study-14": UNSURE})
    comparison = report["comparisons"]["suffix"]
    assert comparison["gain"] == -2 and comparison["bounds"] == [-3, -1]
    both = {"study-0": BLANK}
    report = score(left=both, right=both)
    assert report["union"]["secure_backs"] == 1
    assert not report["propose_blind_documentary_year"]
    assert report["decision"] == "REJECT"
