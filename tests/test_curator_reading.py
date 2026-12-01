"""Bound offline reading to its reviewed source and keep repeated runs reversible."""

from types import SimpleNamespace

import pytest

from scripts import curator_reading as reading


def test_question_quotes_are_exact_and_only_permitted_categories_survive():
    wording = "At East pier, August 1932."
    got = reading.quoted_clues(wording, {"clues": [
        {"kind": "place", "quote": "East pier"},
        {"kind": "place", "quote": "East pier."},
        {"kind": "name", "quote": "August"},
    ]})
    assert got == ([("East pier", "place")], 2)
    assert reading.quoted_clues(wording, {"clues": []}) == ([], 0)
    with pytest.raises(ValueError):
        reading.quoted_clues(wording, {"clues": "wrong shape"})


def test_machine_does_not_draft_from_pending_or_superseded_inscription(monkeypatch, tmp_path):
    item = SimpleNamespace(bundle=tmp_path / "packet", photo_id="front")
    current = {"id": "draft", "state": "accepted", "kind": "transcription", "source_photo_id": "back",
               "source_asset_ref": "source", "decision": {"revision": 2, "reviewed_text": "East pier"}}
    versions = [current]
    monkeypatch.setattr(reading.evidence, "list_proposals", lambda *_: list(versions))
    def change_while_reading(text, work):
        assert text == "East pier"
        versions.clear()
        return [("East pier", "place")], 0
    monkeypatch.setattr(reading, "generate_clues", change_while_reading)
    monkeypatch.setattr(reading, "record", lambda *a, **k: pytest.fail("A superseded clue was saved"))
    with pytest.raises(ValueError, match="current human-reviewed"):
        reading.draft_questions(item, "1")
    with pytest.raises(ValueError, match="transcription changed"):
        reading.draft_questions(item, "2")
    versions.append(dict(current, state="pending"))
    with pytest.raises(ValueError, match="current human-reviewed"):
        reading.draft_questions(item, "2")


def test_ocr_retries_bind_source_locator_and_method(monkeypatch, tmp_path):
    item = SimpleNamespace(photo_id="front", bundle=tmp_path / "bundle")
    source = SimpleNamespace(photo_id="back")
    monkeypatch.setattr(reading.CuratorWorkspace, "original", lambda *_: tmp_path / "synthetic.png")
    monkeypatch.setattr(reading, "recognize_lines", lambda *a: ("Local fixture, English", [("Aug 1932", "line 1")]))
    calls = []
    monkeypatch.setattr(reading.evidence, "propose", lambda *a, **k: calls.append(k))
    for _ in range(2):
        assert reading.read_scan(item, source, "verso-ref").startswith("1 of 1")
    assert calls[0] == calls[1]
    assert calls[0]["source_photo_id"] == "back" and calls[0]["source_asset_ref"] == "verso-ref"
    assert calls[0]["interpretation"] == "" and calls[0]["confidence"] == "uncertain"
    monkeypatch.setattr(reading.CuratorWorkspace, "original", lambda *_: None)
    with pytest.raises(ValueError, match="digest"):
        reading.read_scan(item, source, "verso-ref")


def test_question_narrows_a_mixed_location_and_date_to_an_exact_date():
    words = "East pier, August 1932"
    assert reading.quoted_clues(words, {"clues": [{"quote": words, "kind": "date"}]}) == ([("August 1932", "date")], 0)
    span = "May 1932 to June 1934"
    assert reading.quoted_clues(span, {"clues": [{"quote": span, "kind": "date"}]})[0] == [(span, "date")]


def test_draft_translation_rejects_a_new_year_and_preserves_source_uncertainty():
    text = "Au port, août 1932 [mot illisible]."
    assert reading.translated_wording(text, {"translation": "At the port, August 1932 [illegible word]."}).endswith("[illegible word].")
    with pytest.raises(ValueError, match="number absent"):
        reading.translated_wording(text, {"translation": "At the port in 1933."})
    assert reading.translated_wording(text, {"translation": ""}) == ""
    with pytest.raises(ValueError, match="uncertainty marker"):
        reading.translated_wording("Leon [?]anviller (?)", {"translation": "Leonanviller (?)"})
    with pytest.raises(ValueError, match="original number"):
        reading.translated_wording("Été 1888", {"translation": "Summer"})
