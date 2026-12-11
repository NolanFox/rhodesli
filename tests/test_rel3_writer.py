"""Exercise the two label writers with synthetic rows and no model calls."""

from copy import deepcopy
from datetime import datetime

import pytest

from app.estimate_routes import _save_anchor_comparison
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from scripts.batch_event_context import _save_event_context


PHOTO = "synthetic"
BEFORE = "2026-01-01T00:00:00+00:00"
AFTER = "2026-01-02T00:00:00+00:00"
CAPTURE = {"date_taken": "June 1924", "date_taken_source": "human", "exif_datetime": "2011-04-25 13:41:00"}
ENTRY = {"comparison_result": "same_era", "review_status": "pending"}
RESULT = {
    "event_context": {"event_type": "outdoors"},
    "relationship_inference": {"couple_pairs": []},
    "date_estimation": {"year": 1930},
    "location": "estimate",
    "objects": ["tree"],
    "_photo_date": {"date_taken": "1942"},
    "unrelated": "ignore",
}


def _row(data, version=BEFORE):
    return {"photo_id": PHOTO, "data": deepcopy(data), "updated_at": version}


def _intercept_writes(monkeypatch, client, handle):
    execute = FixtureQuery.execute

    def run(query):
        if query._store is client.store and query._table == "date_labels" and query._op != "select":
            return handle(query, lambda: execute(query))
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", run)


def _write(client, writer):
    if writer == "anchor":
        assert _save_anchor_comparison(client, PHOTO, ENTRY)
    else:
        _save_event_context(client, PHOTO, RESULT)


@pytest.mark.parametrize("writer,exists", [("anchor", True), ("events", True), ("events", False)])
def test_concurrent_capture_and_metadata_survive_retry(tmp_path, monkeypatch, writer, exists):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("date_labels")
    if exists:
        rows.append(_row({"anchor_comparisons": [], "unrelated": "old"}))
    latest = {
        "_photo_date": CAPTURE,
        "best_year_estimate": 1910,
        "date_estimation": {"source": "human", "text": "June 1924"},
        "location": None,
        "anchor_comparisons": [{"review_status": "approved"}],
        "unrelated": {"flags": [True, False]},
    }
    writes = []

    def race(query, execute):
        if not writes:
            rows[:] = [_row(latest, AFTER)]
        response = execute()
        writes.append((query._op, len(response.data)))
        return response

    _intercept_writes(monkeypatch, client, race)
    _write(client, writer)
    assert writes == [("update" if exists else "upsert", 0), ("update", 1)]
    assert len(rows) == 1
    assert datetime.fromisoformat(rows[0]["updated_at"]) > datetime.fromisoformat(AFTER)
    saved = deepcopy(rows[0]["data"])
    if writer == "anchor":
        assert saved.pop("anchor_comparisons") == [*latest["anchor_comparisons"], ENTRY]
        latest.pop("anchor_comparisons")
    else:
        assert saved.pop("event_context") == RESULT["event_context"]
        assert saved.pop("relationship_inference") == RESULT["relationship_inference"]
        assert saved.pop("objects") == ["tree"]
        assert saved.pop("event_context_source") == "gemini_batch_identification"
        assert datetime.fromisoformat(saved.pop("event_context_created_at")).tzinfo is not None
    assert saved == latest


@pytest.mark.parametrize("writer", ["anchor", "events"])
def test_unconfirmed_writes_raise_without_mutating_history(tmp_path, monkeypatch, writer):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("date_labels")
    original = _row({"_photo_date": CAPTURE, "anchor_comparisons": []})
    rows.append(deepcopy(original))
    _intercept_writes(monkeypatch, client, lambda *_: FixtureResult([]))
    with pytest.raises(ConnectionError):
        _write(client, writer)
    assert rows == [original]


def test_only_event_writer_can_create_a_label(tmp_path):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("date_labels")
    assert _save_anchor_comparison(client, PHOTO, ENTRY) is False
    assert not rows
    _save_event_context(client, PHOTO, RESULT)
    assert len(rows) == 1
    saved = rows[0]["data"]
    assert saved["date_estimation"] == RESULT["date_estimation"]
    assert saved["event_context"] == RESULT["event_context"]
    assert "_photo_date" not in saved and "unrelated" not in saved


def test_unrecognized_result_cannot_create_an_empty_label(tmp_path):
    client = FixtureClient(tmp_path)
    with pytest.raises(ValueError, match="No event extraction fields"):
        _save_event_context(client, PHOTO, {"_photo_date": CAPTURE, "unrelated": True})
    assert not client.store.rows("date_labels")


def test_invalid_history_is_not_replaced(tmp_path):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("date_labels")
    original = _row({"anchor_comparisons": {"unexpected": True}})
    rows.append(deepcopy(original))
    with pytest.raises(ValueError, match="history"):
        _save_anchor_comparison(client, PHOTO, ENTRY)
    assert rows == [original]


def test_event_refresh_preserves_omitted_and_human_fields(tmp_path):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("date_labels")
    reviewed = {"source": "human", "reviewed": True}
    rows.append(_row({"relationship_inference": reviewed, "event_context": {"event_type": "old"}}))
    _save_event_context(client, PHOTO, {"event_context": RESULT["event_context"]})
    assert rows[0]["data"]["relationship_inference"] == reviewed
    assert rows[0]["data"]["event_context"] == RESULT["event_context"]
    before = deepcopy(rows)
    with pytest.raises(ValueError, match="human"):
        _save_event_context(client, PHOTO, RESULT)
    assert rows == before
