"""Synthetic date label edits at the conditional write boundary."""

from copy import deepcopy

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery
from scripts.batch_gemini_for_person import _save_date_estimate


@pytest.fixture
def client(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    return client


def _interleave(client, monkeypatch, *changes):
    """Commit a new revision just before each of the first writes."""
    execute = FixtureQuery.execute
    attempts = []

    def run(query):
        if query._store is not client.store or query._table != "date_labels" or query._op == "select":
            return execute(query)
        if len(attempts) < len(changes):
            row, = client.store.rows("date_labels")
            change = changes[len(attempts)]
            row.update({**change, "data": {**row["data"], **change["data"]}})
            row["updated_at"] = f"2024-03-0{len(attempts) + 1}T00:00:00+00:00"
        result = execute(query)
        attempts.append(deepcopy(result.data))
        return result

    monkeypatch.setattr(FixtureQuery, "execute", run)
    return attempts


@pytest.mark.parametrize("batch", [False, True])
@pytest.mark.parametrize("source", [None, "model", "human"])
def test_review_during_retry_keeps_evidence_and_columns(client, monkeypatch, batch, source):
    rows = client.store.rows("date_labels")
    rows.append({"photo_id": "print", "data": {"best_year_estimate": 1903}})
    review = {
        "source": "HuMan", "best_year_estimate": 1946, "estimated_decade": 1940,
        "probable_range": [1944, 1948], "confidence": "high", "model": "prior",
        "evidence": {"detail": "reviewed"}, "human_date_correction": 1946,
        "date_refinement_history": [1945], "location_estimate": {"source": "human", "place": "studio"},
    }
    columns = {
        "best_year_estimate": 1946, "estimated_decade": 1940, "confidence": "high",
        "year_range_start": 1944, "year_range_end": 1948, "model": "prior",
        "location_evidence": review["location_estimate"],
    }
    other = {"_photo_date": {"date_taken": "1947"}, "anchor_comparisons": [{"gap": 2}]}
    attempts = _interleave(client, monkeypatch, {"data": review, **columns}, {"data": other})
    estimate = {
        "best_year_estimate": 1912, "estimated_decade": 1910, "probable_range": [1910, 1914],
        "confidence": "low", "model": "new", "evidence": {"detail": "new"},
    }
    label = {
        **estimate, "photo_id": "print", "scene_description": "garden", "location_estimate": "outdoors",
        "date_refinement_history": [], "human_date_correction": None, "anchor_comparisons": [], "_photo_date": {},
    }
    if source is not None:
        label["source"] = source
    before = deepcopy(label)
    if batch:
        assert db.sync_date_labels_batch([label]) == 1
    else:
        db.sync_date_label("print", label)
    saved, = rows
    assert attempts == [[], [], [saved]]
    assert label == before
    assert {k: saved[k] for k in columns} == columns
    assert saved["scene_description"] == "garden"
    proposal = {**estimate, "source": "model"} if source == "model" else estimate
    assert saved["data"] == {
        **review, **other, "photo_id": "print", "scene_description": "garden", "model_date_proposal": proposal,
    }


def test_review_import_and_unreviewed_updates_share_a_batch(client):
    reviewed = {"photo_id": "first", "source": "human", "best_year_estimate": 1958}
    other = {"photo_id": "second", "best_year_estimate": 1935}
    assert db.sync_date_labels_batch([reviewed, other]) == 2
    assert db.load_date_labels_from_supabase() == {"first": reviewed, "second": other}
    assert db.sync_date_labels_batch([{"photo_id": key, "best_year_estimate": 1963} for key in ("first", "second")]) == 2
    first, second = client.store.rows("date_labels")
    assert first["best_year_estimate"] == first["data"]["best_year_estimate"] == 1958
    assert first["data"]["model_date_proposal"] == {"best_year_estimate": 1963}
    assert second["best_year_estimate"] == second["data"]["best_year_estimate"] == 1963


def test_cache_uses_acknowledgement_after_two_conflicts(client, monkeypatch):
    rows = client.store.rows("date_labels")
    rows.append({"photo_id": "print", "data": {"event_context": {"kind": "old"}}})
    event = {
        "event_context": {"kind": "new"}, "event_context_source": "fixture",
        "event_context_created_at": "2024-02-29T10:00:00+00:00", "_photo_date": {"date_taken": "1937"},
    }
    latest = {"anchor_comparisons": [{"gap": 4}], "location_estimate": {"source": "human", "place": "studio"}}
    attempts = _interleave(client, monkeypatch, {"data": event}, {"data": latest})
    execute = FixtureQuery.execute

    def later_edit(query):
        result = execute(query)
        if query._store is client.store and query._op == "update" and result.data:
            # An additional read would see a different revision from the acknowledged one.
            rows[0]["data"]["event_context"] = {"kind": "later"}
        return result

    monkeypatch.setattr(FixtureQuery, "execute", later_edit)
    label = {"photo_id": "print", "best_year_estimate": 1938, "location_estimate": "outside"}
    cached = _save_date_estimate(client, "print", label)
    assert [len(result) for result in attempts] == [0, 0, 1]
    committed = attempts[-1][0]["data"]
    assert committed == {**label, **event, **latest}
    assert cached == {k: v for k, v in committed.items() if k != "_photo_date"}


@pytest.mark.parametrize("echo", [{}, {"data": None}, {"data": []}])
def test_missing_committed_document_cannot_populate_cache(client, monkeypatch, echo):
    execute = FixtureQuery.execute

    def incomplete(query):
        result = execute(query)
        if query._store is client.store and query._op == "upsert":
            result.data = [{"photo_id": "print", **echo}]
        return result

    monkeypatch.setattr(FixtureQuery, "execute", incomplete)
    with pytest.raises(RuntimeError, match="not confirmed"):
        _save_date_estimate(client, "print", {"best_year_estimate": 1941})
