"""Date selection and persistence with synthetic rows only, without starting a batch."""

import json
from unittest.mock import Mock

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient
from scripts import batch_gemini_for_person as batch


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    store = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: store)
    return store


def _cache(tmp_path, entries):
    path = tmp_path / "rhodesli_ml" / "data" / "date_labels.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"labels": entries}))


def test_selection_ignores_capture_only_rows_and_stale_cache(client, tmp_path):
    capture = {"date_taken": "1931", "date_taken_source": "human"}
    client.store.rows("date_labels").extend(
        [
            {"photo_id": "capture", "data": {"_photo_date": capture}},
            {"photo_id": "mixed", "data": {"_photo_date": capture, "best_year_estimate": 1940}},
            {"photo_id": "enriched", "data": {"estimated_decade": 1950, "gedcom_context_sent": True}},
            {"photo_id": "metadata", "data": {"photo_id": "metadata", "best_year_estimate": None}},
        ]
    )
    _cache(tmp_path, [{"photo_id": "capture", "best_year_estimate": 1960}])

    assert batch.load_existing_estimates() == {"mixed", "enriched"}
    assert batch.load_existing_estimates(local_inventory=False, without_gedcom=True) == {"mixed"}


@pytest.mark.parametrize("without_gedcom", [False, True])
def test_unavailable_estimates_do_not_select_from_json(client, tmp_path, monkeypatch, without_gedcom):
    _cache(tmp_path, [{"photo_id": "stale", "estimated_decade": 1950}])
    monkeypatch.setattr(db, "load_date_labels_from_supabase", lambda: None)
    with pytest.raises(RuntimeError, match="verify existing"):
        batch.load_existing_estimates(local_inventory=False, without_gedcom=without_gedcom)


def test_offline_inventory_is_separate_from_batch_selection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("RHODESLI_FIXTURE_DIR", raising=False)
    monkeypatch.setattr(db, "get_supabase_client", lambda: None)
    _cache(
        tmp_path,
        [
            {"photo_id": "capture", "_photo_date": {"date_taken": "1931"}},
            {"photo_id": "local", "estimated_decade": 1940},
        ],
    )
    assert batch.load_existing_estimates() == {"local"}
    with pytest.raises(RuntimeError, match="verify existing"):
        batch.load_existing_estimates(local_inventory=False)


def test_capture_survives_first_estimate_and_reestimate(client):
    capture = {"date_taken": "1931", "date_taken_source": "human", "exif_datetime": "2010:01:02 03:04:05"}
    client.store.rows("date_labels").append({"photo_id": "sample", "data": {"_photo_date": capture.copy()}})
    assert batch.load_existing_estimates(local_inventory=False) == set()

    for year in (1960, 1950):
        label = {"photo_id": "sample", "best_year_estimate": year, "_photo_date": {"date_taken": "2000"}}
        cached = batch._save_date_estimate(client, "sample", label)
        assert cached == {"photo_id": "sample", "best_year_estimate": year}
        assert db.load_photo_dates(client) == {"sample": capture}
        assert db.load_date_labels_from_supabase() == {"sample": cached}
        assert batch.load_existing_estimates(local_inventory=False) == {"sample"}


def test_guard_receives_only_new_fields_even_if_capture_changes(client, monkeypatch):
    human = {"source": "human", "place": "fixture"}
    stored = {
        "_photo_date": {"date_taken": "1931"},
        "location_estimate": human,
        "date_refinement_history": [1920],
        "human_date_correction": 1920,
        "human_location_correction": "fixture",
    }
    client.store.rows("date_labels").append({"photo_id": "sample", "data": stored})
    merge = db.merge_date_estimate

    def interleave(active_client, photo_id, fields):
        assert active_client is client
        assert photo_id == "sample"
        assert fields == {"best_year_estimate": 1960}
        stored["_photo_date"] = {"date_taken": "1932", "date_taken_source": "human"}
        return merge(active_client, photo_id, fields)

    monkeypatch.setattr(db, "merge_date_estimate", interleave)
    cached = batch._save_date_estimate(
        client,
        "sample",
        {
            "best_year_estimate": 1960,
            "location_estimate": "model",
            "human_date_correction": None,
            "date_refinement_history": [],
            "_photo_date": None,
        },
    )
    assert db.load_photo_dates(client)["sample"]["date_taken"] == "1932"
    assert cached["location_estimate"] == human
    assert cached["human_date_correction"] == 1920
    assert cached["date_refinement_history"] == [1920]
    assert cached["human_location_correction"] == "fixture"
    assert db.load_date_labels_from_supabase()["sample"] == cached


def test_interrupted_read_never_calls_writer(client, monkeypatch):
    def interrupted(*args):
        yield "sample", {"best_year_estimate": 1920}
        raise ConnectionError("incomplete scan")

    merge = Mock()
    monkeypatch.setattr(db, "_date_documents", interrupted)
    monkeypatch.setattr(db, "merge_date_estimate", merge)
    with pytest.raises(ConnectionError, match="incomplete scan"):
        batch._save_date_estimate(client, "sample", {"best_year_estimate": 1960})
    merge.assert_not_called()


@pytest.mark.parametrize("result", [False, None, ConnectionError("conflict")])
def test_merge_failure_never_returns_a_cache_entry(client, monkeypatch, result):
    merge = Mock(side_effect=result) if isinstance(result, Exception) else Mock(return_value=result)
    monkeypatch.setattr(db, "merge_date_estimate", merge)
    fields = {"best_year_estimate": 1960}
    with pytest.raises((RuntimeError, ConnectionError), match="not confirmed|conflict"):
        batch._save_date_estimate(client, "sample", fields)
    merge.assert_called_once_with(client, "sample", fields)
    assert client.store.rows("date_labels") == []
