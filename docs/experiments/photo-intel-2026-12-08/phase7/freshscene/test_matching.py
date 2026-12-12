"""Invented ranks and catalog keys for the two-order matching design."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import matching
finally:
    sys.path.pop(0)


def test_equal_gaps_and_exclusive_boundaries():
    ordinary = [0, 10, 11, 1, 21, 29]
    embedded = [0, 11, 10, 1, 3, 4]
    candidates = matching._candidates(ordinary, embedded, 10)
    assert [t for t in candidates if t[0] == 0] == [(0, 1, 2, 10)]
    assert candidates == sorted(candidates)
    for a, o, e, gap in candidates:
        assert len({a, o, e}) == 3
        assert abs(ordinary[a] - ordinary[o]) == abs(embedded[a] - embedded[e]) == gap <= 10
        assert abs(ordinary[a] - ordinary[e]) > 10 and abs(embedded[a] - embedded[o]) > 10


def test_packing_avoids_greedy_conflict_and_certifies_only_feasible_solution():
    triples = [(0, 1, 2, 1), (0, 3, 4, 2), (1, 5, 6, 2)]
    assert matching._pack(triples, 7, 2) == triples[1:]
    with pytest.raises(ValueError, match="Infeasible"):
        matching._pack(triples[:2], 7, 2)


def test_gap_priority_then_seeded_repeatability():
    options = [(0, 1, 2, 3), (0, 2, 3, 2), (1, 3, 4, 2), (5, 6, 7, 1)]
    selected = matching._pack(options, 8, 2)
    assert sum(t[3] for t in selected) == 3
    assert selected == matching._pack(options, 8, 2)


def test_distant_must_clear_both_windows_without_reuse():
    chosen = [(0, 1, 2, 1), (3, 4, 5, 1)]
    ordinary = [0, 1, 2, 30, 31, 32, 40, 11]
    embedded = [0, 2, 1, 30, 32, 31, 11, 10]
    assert matching._assign(chosen, ordinary, embedded, 10) == {0: 6, 3: 7}
    with pytest.raises(ValueError, match="No perfect"):
        matching._assign(chosen, ordinary, embedded, 11)


def test_full_source_ranks_before_exclusions():
    frame = {
        i: dict(base=f"{i:05}_sample_{635-i:04}_X.jpg", target=True, present=True, sha=f"{i:064x}", component=i)
        for i in range(636)
    }
    eligible = {k: dict(base=r["base"], sha=r["sha"]) for k, r in frame.items() if k < 321}
    prior = {"one": list(range(0, 210, 2))}
    keys, ordinary, embedded = matching._ranks(frame, eligible, prior)
    assert len(keys) == 216
    assert ordinary[:3] == [1, 3, 5] and embedded[:3] == [634, 632, 630]
    assert matching._ranks(dict(reversed(frame.items())), eligible, prior) == (keys, ordinary, embedded)
    frame[3]["component"] = 1
    with pytest.raises(ValueError, match="Repeated component"):
        matching._ranks(frame, eligible, prior)
