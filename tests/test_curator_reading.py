"""Bound offline reading to its reviewed source and keep repeated runs reversible."""

from types import SimpleNamespace

import pytest

from scripts import curator_reading as reading
from tests.test_curator_evidence_exchange import archive
from tests.test_curator_evidence_lineage import _decide, _inscription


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


def test_ambiguous_categories_produce_one_open_question():
    wording = "May"
    proposals = [{"quote": wording, "kind": kind} for kind in ("event", "date", "place")]
    clues, omitted = reading.quoted_clues(wording, {"clues": proposals})
    assert clues == [(wording, "event")]
    assert omitted == 2
    assert reading.question_for_quote(wording) == "What might “May” refer to? Which other source could help you check?"


@pytest.mark.parametrize("quote", ["Louis Barnet Capitaine en retraite", "Victory Liberty Loan", "Box 1888", "1932 / 1934"])
def test_rank_campaign_catalog_number_and_year_pair_preserve_the_reference(quote):
    assert reading.question_for_quote(quote) == f"What might “{quote}” refer to? Which other source could help you check?"


@pytest.mark.parametrize("quote", ["August 1932", "See reverse / August 1932", "See reverse\nAugust 1932"])
def test_one_separate_date_is_asked_about_conditionally(quote):
    assert reading.question_for_quote(quote) == "If “August 1932” is a date, what might it refer to here?"


def test_drafted_questions_keep_the_source_words_and_reviewed_revision(monkeypatch, tmp_path):
    words = "À Neuilly / 1888"
    row = {"id": "transcription-1", "state": "accepted", "kind": "transcription",
           "source_photo_id": "back", "source_asset_ref": "verso",
           "decision": {"revision": 2, "reviewed_text": words}}
    item = SimpleNamespace(bundle=tmp_path / "bundle", photo_id="front")
    monkeypatch.setattr(reading.evidence, "list_proposals", lambda *_: [row])
    monkeypatch.setattr(reading, "run_text_model", lambda *_: {"clues": [
        {"quote": "À Neuilly", "kind": "place"}, {"quote": words, "kind": "date"},
    ]})
    calls = []
    monkeypatch.setattr(reading.evidence, "propose", lambda *a, **k: calls.append(k))
    for _ in range(2):
        assert reading.draft_questions(item, "2").startswith("2 source-quoted questions")
    assert calls[:2] == calls[2:]
    place, date = calls[:2]
    assert place["verbatim"] == "À Neuilly" and "What might “À Neuilly” refer to?" in place["interpretation"]
    assert date["verbatim"] == words and date["interpretation"] == "If “1888” is a date, what might it refer to here?"
    assert place["parent_proposal_id"] == row["id"] and place["parent_revision"] == 2
    assert date["provenance"] == "local_tool" and date["confidence"] == "uncertain"
    assert date["source_photo_id"] == "back" and date["source_asset_ref"] == "verso"
    assert "question wording 2" in date["method"]


def test_new_question_keeps_previous_review_and_method(archive, monkeypatch):
    _, _, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    words = "Retired captain"
    parent = _inscription(front, back, words)
    revision = parent["decision"]["revision"]
    previous = reading.record(
        front, source_photo_id=parent["source_photo_id"], source_asset_ref=parent["source_asset_ref"],
        kind="question", locator=f"Reviewed transcription {parent['id']}, revision {revision}", verbatim=words,
        interpretation=f"What occasion did the writer mean by “{words}”?", method="Previous clue prompt and filter",
        parent_proposal_id=parent["id"], parent_revision=revision,
    )
    reviewed = _decide(front, previous, outcome="rejected")
    monkeypatch.setattr(reading, "run_text_model", lambda *_: {"clues": [{"quote": words, "kind": "event"}]})
    for _ in range(2):
        reading.draft_questions(front, str(revision))
    rows = [row for row in reading.evidence.list_proposals(front.bundle, front.photo_id) if row["kind"] == "question"]
    assert len(rows) == 2 and reviewed in rows
    new = next(row for row in rows if row["id"] != reviewed["id"])
    assert new["state"] == "pending" and new["source_sha256"] == reviewed["source_sha256"]
    assert new["parent_revision"] == revision and new["interpretation"] == reading.question_for_quote(words)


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
