"""Synthetic checks for literal suffixes and component selection."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("backs_suffix", Path(__file__).with_name("suffix.py"))
rule = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rule)


@pytest.mark.parametrize("name", ["123_A.jpg", "dir/123_x.PNG", "123_Z"])
def test_literal_letter(name):
    assert rule.suffix(name) is True
    assert rule.family(name) == "123"


@pytest.mark.parametrize(
    "stem",
    ["123", "123A", "123-A", "123_aa", "123_1", "123_ä", "１２３_A", "abc_A", "123_A.edit", "123_A_A", "123_A\n"],
)
def test_other_stems_are_unchanged(stem):
    name = f"dir/1_B/{stem}.jpg"
    assert rule.suffix(name) is False
    assert rule.family(name) == stem


def row(base, sha, component, *, target=True, present=True):
    return dict(base=base, sha=sha, component=component, target=target, present=present)


def test_representatives_filter_then_minimize_and_sort_independently_of_suffix():
    catalog = {
        "first": row("1_a.jpg", "d", "one"),
        "third": row("3.jpg", "c", "two"),
        "second": row("2.jpg", "d", "one"),
        "fourth": row("4_x.jpg", "a", "two"),
        "fifth": row("5.jpg", "b", "one"),
        "sixth": row("6.jpg", "a", "three"),
        "absent": row("0.jpg", None, "one", present=False),
        "other": row("0_A.jpg", "0", "two", target=False),
    }
    for frame in (catalog, dict(reversed(catalog.items()))):
        assert rule.representatives(frame) == ["fourth", "sixth", "fifth"]
    assert rule.representatives({k: catalog[k] for k in ("first", "second")}) == ["first"]
    assert rule.representatives({k: catalog[k] for k in ("absent", "other")}) == []


@pytest.mark.parametrize("field", ["target", "present"])
def test_explicit_boolean_membership(field):
    item = row("1.jpg", "a", "one")
    item[field] = "false"
    with pytest.raises(ValueError):
        rule.representatives({"k": item})
    del item[field]
    with pytest.raises(ValueError):
        rule.representatives({"k": item})
