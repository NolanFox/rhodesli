"""Membership and design checks using invented fixtures only."""
from pathlib import Path
import sys

import pytest

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(str(Path(__file__).parent))
    import selection as study


def test_unindexed_bridges_and_prior_hashes():
    frame = {name: dict(component=component, base=name, sha=name*2)
             for name, component in zip("abcde", "01123")}
    edges = [dict(a=a, b=b) for a, b in (("a", "bridge"), ("bridge", "b"), ("c", "other"))]
    assert study.blocked(frame, edges, {"other"}, {"dd"}) == {"0", "1", "2"}


def test_draw_ignores_input_order_and_breaks_score_ties():
    rows = {str(i): dict(base=str(i) + ("_a" if i % 2 else "") + ".jpg", sha=f"{i:03d}") for i in range(100)}
    scores = {k: 0 for k in rows}
    lists = study.draw(rows, scores)
    assert study.draw(dict(reversed(list(rows.items()))), scores) == lists
    assert lists["ink"] == list(map(str, range(40)))
    assert all(int(k) % 2 for k in lists["suffix"])
    assert all(len(set(arm)) == 40 for arm in lists.values())
    scores["2"] = float("nan")
    with pytest.raises(ValueError):
        study.draw(rows, scores)


def test_power_and_unequal_budgets():
    assert study.gain_probability(4, 1, 0) == 0
    assert study.gain_probability(5, .5, .5) == .5**10
    assert study.gain_probability(35, .25, .05) == pytest.approx(.808739818)
    with pytest.raises(ValueError):
        study.planning(dict(ink=[1]*40, suffix=range(40), blind=range(40)))


def test_private_paths_and_no_clobber(tmp_path):
    folder = tmp_path / "local"
    folder.mkdir()
    assert study.guard(folder).samefile(folder)
    path = folder / "example"
    study.save(path, {"example": 1})
    with pytest.raises(FileExistsError):
        study.save(path, {})
    assert study.load(path) == {"example": 1}
    (tmp_path / ".git").touch()
    with pytest.raises(ValueError):
        study.guard(folder)
    with pytest.raises(ValueError):
        study.source(folder, "../.git")
