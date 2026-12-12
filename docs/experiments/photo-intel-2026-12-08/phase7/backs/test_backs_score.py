"""Strict vote handling on generated identifiers only."""
import json
from pathlib import Path
import sys

import pytest

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(str(Path(__file__).parent))
    import backs_score as scorer


def test_order_and_schema(tmp_path):
    a = dict(id="one", label="DOCUMENT")
    b = dict(id="two", label="UNSURE")
    key = [dict(id="one"), dict(id="two")]
    file = tmp_path / "responses"
    file.write_text(json.dumps([a, b]))
    assert scorer.responses(file, key) == {"one": "DOCUMENT", "two": "UNSURE"}
    for obj in ([b, a], [a], [a, b, b], [a, a], [a, dict(b, text="")],
                [a, dict(b, label="OTHERWISE")], [dict(id="one"), b], {"one": a, "two": b}):
        file.write_text(json.dumps(obj))
        with pytest.raises(ValueError):
            scorer.responses(file, key)
    file.write_text('[{"id":"one","id":"one","label":"DOCUMENT"},{"id":"two","label":"UNSURE"}]')
    with pytest.raises(ValueError, match="Duplicate"):
        scorer.responses(file, key)
    with pytest.raises(ValueError, match="separate"):
        scorer.run(tmp_path, file, file, tmp_path)


def test_commitment_checked_before_reading(tmp_path, monkeypatch):
    a, b = tmp_path / "first", tmp_path / "second"
    a.touch()
    b.touch()
    monkeypatch.setattr(scorer, "prepare", lambda folder: {"changed": True})
    monkeypatch.setattr(scorer, "load", lambda path: {"changed": False})
    with pytest.raises(ValueError, match="commitment"):
        scorer.run(tmp_path, a, b, tmp_path)
