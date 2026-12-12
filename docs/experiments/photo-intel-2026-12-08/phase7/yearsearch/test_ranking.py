"""Synthetic eligibility, extraction and sensitivity guardrails."""
from pathlib import Path
import importlib.util
from itertools import product

from PIL import Image
import pytest


def module(name):
    path = Path(__file__).with_name(name + ".py")
    spec = importlib.util.spec_from_file_location("test_year_" + name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


ranking, power = module("ranking"), module("power")


def test_numeric_boundaries():
    assert ranking.YEAR.findall("A1900 1900X _1912 20190 1231912 1800. (1911) 2099") == ["1800", "1911", "2099"]
    assert not ranking.YEAR.findall("1799/2100 19?1")


def test_duplicate_bridges_album_overlap_and_abstention(tmp_path):
    rows, items = {}, []
    for i in range(7):
        key = str(i)
        rows[key] = dict(collection=key, source=key, path=key+".jpg")
        items.append(dict(key=key, target=i == 0, status="abstain" if i == 0 else "screened"))
        (tmp_path / (key+".jpg")).write_bytes(bytes([i if i != 4 else 3]))
    for key in ("2", "3"):
        rows[key]["album_id"] = "one"
    rows["5"]["source"] = "6"
    pairs = [dict(a=name, b="external.jpg", m2=True) for name in ("0.jpg", "1.jpg", "2.jpg")]
    result = ranking.representatives(rows, tmp_path, pairs, "0", items)
    # An abstention can connect components but cannot be their chosen representative.
    assert [[r["key"] for r in block] for block in result] == [["1", "3"], ["5", "6"]]
    with pytest.raises(ValueError):
        ranking.representatives(rows, tmp_path, pairs, "0", items[:-1])


def test_real_layout_execution_no_original_writes(tmp_path):
    path = tmp_path / "test.png"
    Image.new("RGB", (25, 30), "white").save(path)
    before = ranking.digest(path)
    row = dict(name=path.name, sha=before)
    ranking.measure([[row]], tmp_path, ranking.layout())
    assert row["layout"] == pytest.approx(.25)
    assert ranking.digest(path) == before
    row["sha"] = "changed"
    with pytest.raises(ValueError):
        ranking.measure([[row]], tmp_path, ranking.layout())


def test_budget_overlap_and_zero_nominations():
    group = [dict(key=i, name=str(i), sha=str(5-i), years=["1901"] if i < 2 else [], layout=1 if i == 0 else 0)
             for i in range(4)]
    assert power.allocations([group, [group[-1]]]) == [(2, 1)]
    assert power.plan([group])["exclusive_per_arm"] == 1
    assert power.probability([2, 2], 1, 0) == 0
    assert power.probability([3, 2], 1, 0) == 1


def test_distribution_against_independent_enumeration():
    p, q = .61, .22
    total = 0
    for a, b, c, d in product((0, 1), repeat=4):
        if a > b and c > d:
            total += p**(a+c)*(1-p)**(2-a-c)*q**(b+d)*(1-q)**(2-b-d)
    assert power.probability([1, 1], p, q, margin=1) == pytest.approx(total)
