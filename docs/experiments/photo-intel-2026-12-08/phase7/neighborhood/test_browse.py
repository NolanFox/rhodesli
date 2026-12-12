"""Synthetic order and packet checks."""
import sys
from pathlib import Path

import pytest

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(str(Path(__file__).parent))
    import browse as b


def test_ranks_and_marker():
    a, c = "00002_X0001_A.jpg", "00001_X0950.jpg"
    assert b.ranks([a, c]) == [{c: 0, a: 1}, {a: 0, c: 1}]
    for bad in ("00001_X0022.jpg", "00003_X0950_Z.jpg", "00002_X003.jpg", "00002_X0001_AB.jpg"):
        with pytest.raises(ValueError):
            b.ranks([c, bad])


def test_join_is_wave_specific_and_requires_exact_consensus():
    items = [dict(wave=w, id="a") for w in ("early", "late")]
    keys = [[dict(id="a")]]*2
    panels = [[dict(id="a", label=l)] for l in ("SAME_PRINT", "SAME_PRINT", "SAME_PRINT", "SAME_SITTING")]
    out = b.join(items, keys, panels)
    assert [r["status"] for r in out] == ["SAME_PRINT", "UNRESOLVED"]
    panels = [[dict(id="a", label=l)] for l in ("UNSURE", "UNSURE", "DIFFERENT", "DIFFERENT")]
    assert [r["status"] for r in b.join(items, keys, panels)] == ["UNRESOLVED", "DIFFERENT"]


def test_no_partial_or_repeated_votes():
    keys = [dict(id=k) for k in "ab"]
    a = dict(id="a", label="SAME_SITTING")
    for records in ([a], [a, a], [a, dict(a, id="z")], [a, dict(a, id="b", label="UNKNOWN")]):
        with pytest.raises(ValueError):
            b.labels(records, keys)


def test_private_only(tmp_path):
    (tmp_path / ".git").touch()
    with pytest.raises(ValueError, match="Private"):
        b.lock(tmp_path, [], True)
