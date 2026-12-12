"""Private packet decisions on generated records only."""
import importlib.util
from pathlib import Path
import sys

import pytest

folder = Path(__file__).resolve().parent
sys.path.insert(0, str(folder))
spec = importlib.util.spec_from_file_location("year_packet", folder / "packet.py")
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)
sys.path.pop(0)


def test_deterministic_manifest_and_controls():
    index = {str(i): dict(sha=str(i)) for i in range(20)}
    keys = list(index)
    lists = dict(blocks=[dict(gemini=keys[:8], blind=keys[4:10], layout=keys[3:10])], target=keys[10:])
    rows = study.draw(lists, index)
    assert len({r["id"] for r in rows}) == len(rows) == 30
    assert rows == study.draw(lists, index)
    assert all(len(r["id"]) == 8 and set(r["id"]) <= set(study.ALPHABET) for r in rows)
    assert {r["key"] for r in rows if r["group"] == "repeat"} <= set(keys[:10])
    assert sum(r["group"] == "serial" for r in rows) == 3
    for i in range(3):
        assert study.control("blank", i).getextrema()[0][0] > 200
        assert study.control("serial", i).getextrema()[0][0] == 0


def test_guard_and_missing_or_changed_custody(tmp_path):
    (tmp_path / ".git").touch()
    with pytest.raises(ValueError):
        study.guard(tmp_path)
    (tmp_path / "PROTOCOL.sha256").write_text("wrong PROTOCOL.md")
    with pytest.raises(ValueError):
        study.frozen(tmp_path)
