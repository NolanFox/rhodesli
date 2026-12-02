"""Private OCR descendants track the exact accepted inscription revision."""

import io
import json
import sqlite3
from urllib.parse import urlencode
from zipfile import ZipFile

import pytest

from scripts import curator_evidence as evidence
from scripts import curator_reading as reading
from tests.test_curator_evidence_exchange import _HEADERS, _approval, _caption, _values, archive


def _inscription(front, back, words):
    draft = evidence.propose(
        front.bundle,
        front.photo_id,
        source_photo_id=back.photo_id,
        kind="transcription",
        locator="Verso, line 1",
        verbatim=words,
        interpretation="",
        provenance="human",
        author="Fixture transcriber",
    )
    return _decide(front, draft, text=words)


def _decide(item, row, *, text="", outcome="accepted"):
    current = row.get("decision")
    return evidence.decide(
        item.bundle,
        row["id"],
        outcome=outcome,
        reviewer="Fixture reader",
        reviewed_text=text,
        reason="Earlier interpretation was mistaken" if outcome == "rejected" else "",
        prior_revision=current["revision"] if current else None,
    )


def _reading_tools(monkeypatch):
    def fake_model(words, *_args):
        return {"translation": f"At the old harbour in August {words.split()[-1]}."}

    def fake_clues(words, _path):
        return ([(words.split()[-1], "date")], 0)

    monkeypatch.setattr(reading, "run_text_model", fake_model)
    monkeypatch.setattr(reading, "generate_clues", fake_clues)


def _proposals(item):
    return {row["id"]: row for row in evidence.list_proposals(item.bundle, item.photo_id)}


def _search(operator, wording):
    return operator.get("/?" + urlencode({"q": wording}))


def test_1932_correction_retires_accepted_translation_and_pending_question(archive, monkeypatch):
    app, operator, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    first = _inscription(front, back, "Au vieux port, août 1932")
    old_revision = first["decision"]["revision"]
    _reading_tools(monkeypatch)
    reading.draft_translation(front, str(old_revision))
    reading.draft_questions(front, str(old_revision))
    reading.draft_translation(front, str(old_revision))
    active = _proposals(front)
    assert len(active) == 3
    old_translation = next(row for row in active.values() if row["kind"] == "translation")
    old_question = next(row for row in active.values() if row["kind"] == "question")
    assert old_translation["parent_proposal_id"] == old_question["parent_proposal_id"] == first["id"]
    assert old_translation["parent_revision"] == old_question["parent_revision"] == old_revision
    assert old_translation["source_sha256"] == back.primary["sha256"]
    old_translation = _decide(front, old_translation, text=old_translation["interpretation"])
    assert "No scans match these filters" not in _search(operator, "old harbour in August 1932").text
    independent_caption = _caption(front, back)
    handoff = _approval(app, front, purpose="private_handoff", caption_id=independent_caption["id"])

    corrected = _decide(front, first, text="Au vieux port, août 1933")
    corrected_revision = corrected["decision"]["revision"]
    rows = _proposals(front)
    assert rows[old_translation["id"]]["state"] == rows[old_question["id"]]["state"] == "stale"
    assert rows[old_translation["id"]]["decision"] == old_translation["decision"]
    assert rows[old_question["id"]]["decision"] is None
    assert "No scans match these filters" in _search(operator, "old harbour in August 1932").text
    rebound = operator.post(
        "/curator-evidence/review",
        headers=_HEADERS,
        data=_values(
            app,
            front,
            proposal=old_translation["id"],
            revision=old_translation["decision"]["revision"],
            outcome="accepted",
            reviewer="Fixture reader",
            reviewed_text="Forcing an outdated translation",
        ),
    )
    assert rebound.status_code == 400 and "inscription changed" in rebound.text
    with pytest.raises(ValueError, match="inscription changed"):
        _decide(front, old_question, text="Accepting the previous pending question")
    page = operator.get("/?" + urlencode({"b": front.batch_id, "p": front.photo_id}))
    assert "Translation · Stale" in page.text and "Question for the custodian · Stale" in page.text
    assert "Previous draft and review" in page.text and "Previously accepted wording" in page.text
    assert "At the old harbour in August 1932." in page.text  # Kept as visible-on-demand history.
    assert f'name="proposal" value="{old_translation["id"]}"' not in page.text

    reading.draft_translation(front, str(corrected_revision))
    reading.draft_questions(front, str(corrected_revision))
    fresh = next(
        row
        for row in _proposals(front).values()
        if row["kind"] == "translation" and row["parent_revision"] == corrected_revision
    )
    _decide(front, fresh, text=fresh["interpretation"])
    assert "No scans match these filters" not in _search(operator, "old harbour in August 1933").text
    assert "No scans match these filters" in _search(operator, "old harbour in August 1932").text
    restored = _decide(front, corrected, outcome="undo")
    assert restored["decision"]["reviewed_text"] == first["decision"]["reviewed_text"]
    assert restored["decision"]["revision"] not in {old_revision, corrected_revision}
    assert all(row["state"] == "stale" for row in _proposals(front).values() if row["parent_proposal_id"])
    _decide(front, restored, outcome="rejected")
    with pytest.raises(ValueError, match="current human-reviewed"):
        reading.draft_translation(front, str(restored["decision"]["revision"]))

    response = operator.post(
        "/curator-evidence/export",
        headers=_HEADERS,
        data=_values(
            app,
            front,
            destination="Private genealogy staging",
            selected=[handoff],
        ),
    )
    assert response.status_code == 200
    with ZipFile(io.BytesIO(response.content)) as packet:
        receipt = packet.read("receipt.json").decode()
    assert json.loads(receipt)["assets"][0]["approved_caption"] == independent_caption["decision"]["reviewed_text"]
    assert "harbour" not in receipt


def test_structured_validation_runs_at_save_and_requires_the_same_original(archive, monkeypatch):
    _, _, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    original = _inscription(front, back, "Au vieux port, août 1932")
    rev = original["decision"]["revision"]
    params = dict(
        kind="translation",
        locator="Printed legend",
        source_photo_id=front.photo_id,
        verbatim=original["decision"]["reviewed_text"],
        interpretation="English rendering",
        provenance="local_tool",
        author="Fixture engine",
        method="Fixture translator",
        parent_proposal_id=original["id"],
        parent_revision=rev,
    )
    with pytest.raises(ValueError, match="inscription changed"):
        evidence.propose(front.bundle, front.photo_id, **params)
    with pytest.raises(ValueError, match="inscription changed"):
        evidence.propose(
            front.bundle, front.photo_id, **(params | {"source_photo_id": back.photo_id, "verbatim": "Unknown wording"})
        )
    _reading_tools(monkeypatch)
    prior_verify = reading.verify_version

    def supersede_after_check(item, revision):
        prior_verify(item, revision)
        _decide(front, original, text="Au vieux port, août 1933")

    monkeypatch.setattr(reading, "verify_version", supersede_after_check)
    with pytest.raises(ValueError, match="inscription changed"):
        reading.draft_translation(front, str(rev))
    assert len(_proposals(front)) == 1


def test_legacy_exact_locators_backfill_without_copying_pending_manual_drafts(archive, monkeypatch):
    _, _, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    first = _inscription(front, back, "Au vieux port, août 1932")
    rev = first["decision"]["revision"]
    _reading_tools(monkeypatch)
    reading.draft_translation(front, str(rev))
    reading.draft_questions(front, str(rev))
    manual = evidence.propose(
        front.bundle,
        front.photo_id,
        source_photo_id=back.photo_id,
        kind="question",
        locator=f"Reviewed transcription {first['id']}, revision {rev}",
        verbatim="1932",
        interpretation="A human's independent question",
        provenance="human",
        author="Fixture reader",
    )
    parents_before = {row["id"]: row["parent_proposal_id"] for row in _proposals(front).values()}
    with sqlite3.connect(front.bundle / "curator-evidence.sqlite3") as connection:
        connection.execute("ALTER TABLE proposal DROP COLUMN parent_proposal_id")
        connection.execute("ALTER TABLE proposal DROP COLUMN parent_revision")
        connection.execute("PRAGMA user_version = 3")
    replay = _proposals(front)
    assert {row["id"]: row["parent_proposal_id"] for row in replay.values()} == parents_before
    assert all(row["parent_revision"] == rev for row in replay.values() if row["parent_proposal_id"])
    reading.draft_translation(front, str(rev))
    assert len(_proposals(front)) == 4
    _decide(front, first, outcome="undo")
    rows = _proposals(front)
    assert all(row["state"] == "stale" for row in rows.values() if row["parent_proposal_id"])
    assert rows[manual["id"]]["state"] == "pending" and rows[manual["id"]]["parent_revision"] is None


def test_curator_can_ask_about_a_reviewed_line_and_reopen_its_source(archive):
    from bs4 import BeautifulSoup
    from scripts.curator_evidence_ui import context_panel

    app, operator, items = archive
    front, back = items["postcard-front.jpg"], items["postcard-back.jpg"]
    original = _inscription(front, back, "Subscribe to the Victory Liberty Loan")
    html = BeautifulSoup(context_panel(front, app.state.csrf, "/"), "html.parser")
    form = html.find("summary", string="Ask about this wording").find_next("form")
    fields = {tag["name"]: tag.get("value", "") for tag in form.select("input[name]")}
    fields.update(author="Curator", verbatim="Victory Liberty Loan", interpretation="Which campaign was this?")
    for _ in range(2):
        saved = operator.post(form["action"], data=fields, headers=_HEADERS)
        assert saved.status_code == 303, saved.text
    question, = [r for r in _proposals(front).values() if r["kind"] == "question"]
    assert question["parent_proposal_id"] == original["id"]
    assert question["parent_revision"] == original["decision"]["revision"]
    assert question["provenance"] == "human" and question["source_photo_id"] == back.photo_id
    assert question["state"] == "pending"
    with pytest.raises(ValueError, match="inscription changed"):
        evidence.propose(front.bundle, front.photo_id, source_photo_id=back.photo_id, kind="question",
                         locator="Unrelated corner", verbatim="Loan", interpretation="What loan?", provenance="human",
                         author="Curator", parent_proposal_id=original["id"], parent_revision=question["parent_revision"])
    _decide(front, question, text="Which campaign was this?")
    assert "Which campaign was this?" not in str(evidence.accepted_readings(front.bundle))
    assert f'#evidence-{original["id"]}' in context_panel(front, app.state.csrf, "/")
    _decide(front, original, text="A different inscription")
    assert _proposals(front)[question["id"]]["state"] == "stale"
    assert operator.post(form["action"], data=fields, headers=_HEADERS).status_code == 400
