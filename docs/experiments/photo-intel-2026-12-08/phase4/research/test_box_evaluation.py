"""Synthetic checks. No photographic inputs or services."""

import pytest

from box_evaluation import measure, match, summarize, SYSTEMS


def example(group, detected=True):
    def reader(box):
        return {"faces": [{"kind": "real", "level": "clear", "box": box}]}

    box = [0, 0, 10, 10]
    systems = {s: [box] for s in SYSTEMS}
    if not detected:
        systems["A0"] = []
    return dict(id=group, stratum=group, long_side=640, A=reader(box), B_reader=reader(box), systems=systems)


def test_weight_on_counts_and_paired_bootstrap():
    rows = [example("HE", False), example("HM"), example("H0")]
    result = summarize(rows, 100)
    assert result["C2_gain"]["weighted"] == pytest.approx([8 / 125] * 3)
    assert result["C2_gain"]["pooled"] == pytest.approx([1 / 3] * 3)
    assert result["agreement"] == [1.0] * 3


def test_second_pass_and_one_to_one():
    small = [4, 4, 6, 6]
    box = [0, 0, 10, 10]
    assert match([small], [box], 0.3) == []
    assert match([small], [box], "center") == [(0, 0)]
    original = match([small, box], [box], 0.3)
    assert match([small, box], [box], "center", original) == [(1, 0)]
    row = example("HE")
    row["B_reader"]["faces"][0]["box"] = small
    assert measure(row, False)[0]["consensus"] == 0
    assert measure(row)[0]["consensus"] == 1


def test_ignore_art_and_detector_only_do_not_add_truth():
    row = example("H0")
    row["B_reader"]["faces"] = []
    region = [12, 12, 22, 22]
    row["A"]["ignore_regions"] = [region]
    row["systems"]["C2"] += [region, [24, 24, 34, 34]]
    row["decisions"] = {"single-0-0": "face-hard", "C2-2": "face-clear"}
    counts, unknown = measure(row)
    assert counts["consensus"] == 0 and counts["extended"] == 1
    assert set(unknown) == {"single-0-0", "C2-2"}
    assert counts["C2_unmatched"] == 1 and counts["C2_false"] == 0
    row["A"]["faces"][0]["kind"] = "art"
    assert measure(row)[0]["extended"] == 0
