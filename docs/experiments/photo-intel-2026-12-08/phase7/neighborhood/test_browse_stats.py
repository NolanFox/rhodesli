"""Invented edge lists for the fixed-radius browse comparison."""

from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import browse_stats as stats
finally:
    sys.path.pop(0)


def edge(group, ordinary, embedded, status="SAME_PRINT", wave="early"):
    a = group * 4
    return dict(a=a, b=a + ordinary, ordinary=ordinary, embedded=embedded,
                component=group, status=status, wave=wave)


def test_shared_link_does_not_erase_exclusive_win_and_repeats_count_once():
    rows = [
        edge(0, 20, 1), edge(0, 21, 20), edge(0, 25, 4, "SAME_SITTING", "late"),
        edge(0, 26, 2, "UNRESOLVED"), edge(1, 11, 4, "DIFFERENT", "late"),
        edge(2, 10, 21, "SAME_SITTING"), edge(3, 8, 22, "UNRESOLVED"),
        edge(4, 31, 20, "UNRESOLVED"), edge(5, 21, 21, "SAME_PRINT"),
    ]
    primary = stats._window(rows, 20)
    assert primary["comparisons"] == 12510
    assert primary["counts"]["all"]["all"] == {
        "SAME_PRINT": 3, "SAME_SITTING": 2, "DIFFERENT": 1, "UNRESOLVED": 3,
    }
    assert primary["counts"]["late"]["ordinary"]["DIFFERENT"] == 1
    assert primary["counts"]["early"]["neither"]["SAME_PRINT"] == 1
    assert primary["counts"]["late"]["embedded_only"]["SAME_SITTING"] == 1
    assert primary["counts"]["all"]["shared"]["SAME_PRINT"] == 1
    result = primary["combined"]
    assert result["edges"] == {"ordinary": 2, "embedded": 3, "shared": 1, "union": 4}
    assert result["reached"] == {"ordinary": 2, "embedded": 1, "shared": 1, "union": 2}
    assert result["wins"] == {"ordinary": 1, "embedded": 1}
    assert result["unresolved_only"] == {"ordinary": 1, "embedded": 1}
    assert result["D"] == 0 and result["bounds"] == [-1, 1]
    assert result["edge_gain"] == 1 and result["reached_gain"] == -1
    assert primary["SAME_PRINT"]["D"] == 1
    assert primary["SAME_SITTING"]["D"] == 0
    assert primary["SAME_SITTING"]["edge_gain"] == 0


@pytest.mark.parametrize("candidate,baseline,unknown_candidate,unknown_baseline,decision", [
    (7, 0, 0, 0, "INCONCLUSIVE"),
    (0, 7, 0, 0, "INCONCLUSIVE"),
    (7, 2, 0, 0, "ADOPT"),
    (7, 2, 0, 1, "INCONCLUSIVE"),
    (7, 1, 0, 1, "ADOPT"),
    (6, 2, 0, 0, "REJECT"),
    (6, 2, 1, 0, "INCONCLUSIVE"),
    (0, 8, 0, 0, "REJECT"),
])
def test_only_exclusive_wins_determine_decision(candidate, baseline, unknown_candidate, unknown_baseline, decision):
    rows = []
    for n, a, b, status in [(candidate, 21, 20, "SAME_PRINT"), (baseline, 20, 21, "SAME_SITTING"),
                             (unknown_candidate, 21, 20, "UNRESOLVED"), (unknown_baseline, 20, 21, "UNRESOLVED")]:
        for _ in range(n):
            rows.append(edge(len(rows), a, b, status))
    rows += [edge(i, 1, 1) for i in range(35, 65)]
    assert stats._decision(stats._window(rows, 20)["combined"]) == decision


def test_replay_controls_and_sampling():
    rows = [edge(i, 21, 20) for i in range(7)]
    rows += [edge(7, 20, 21), edge(7, 15, 22), edge(8, 2, 2, "DIFFERENT"),
             edge(9, 5, 5, "UNRESOLVED"), edge(10, 635 - 40, 635, "SAME_SITTING")]
    report = stats.assess(rows)
    assert report["primary_radius"] == 20 and report["decision"] == "ADOPT"
    assert list(report["radii"]) == ["1", "5", "10", "20", "40"]
    assert report["radii"]["1"]["combined"]["edges"]["union"] == 0
    assert report["radii"]["40"]["combined"]["D"] == 0
    control = report["controls"]
    assert control["observed"] == {"ordinary": 2, "embedded": 7}
    assert control["reversal_equal"]
    rng = np.random.Generator(np.random.PCG64(2026123102))
    totals = []
    for _ in range(10000):
        perm = rng.permutation(636)
        totals.append(sum(abs(perm[r["b"]] - perm[r["a"]]) <= 20 for r in rows
                          if r["status"] in ("SAME_PRINT", "SAME_SITTING")))
    assert control["permutation"] == {"median": float(np.median(totals)), "p95": float(np.percentile(totals, 95))}
    sample = np.random.Generator(np.random.PCG64(2026123101)).integers(0, 65, size=(10000, 65))
    scores = (sample < 7).sum(axis=1) - (sample == 7).sum(axis=1)
    assert report["uncertainty"]["bootstrap"] == np.percentile(scores, [2.5, 97.5]).tolist()
    assert report["uncertainty"]["leave_one_out"] == [5, 7]
