"""Synthetic interleavings at the read and write boundaries of date documents."""

from unittest.mock import Mock

import pytest

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery
from core.photo_registry import PhotoRegistry


@pytest.fixture
def store(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    return client


@pytest.mark.parametrize("writer", ["app", "batch", "estimate"])
@pytest.mark.parametrize("exists", [True, False])
def test_concurrent_capture_survives_label_write(store, monkeypatch, writer, exists):
    pid = "print"
    rows = store.store.rows("date_labels")
    old = {"date_taken": "1904"}
    new = {"date_taken": "June 1924", "date_taken_source": "human"}
    if exists:
        rows.append({"photo_id": pid, "data": {"_photo_date": old}, "updated_at": "2026-01-01T00:00:00+00:00"})
    execute = FixtureQuery.execute
    writes = []

    def interleave(query):
        if query._table == "date_labels" and query._op != "select":
            if not writes:
                rows[:] = [{
                    "photo_id": pid, "data": {"_photo_date": new, "other": True},
                    "updated_at": "2026-01-02T00:00:00+00:00",
                }]
            result = execute(query)
            writes.append((query._op, len(result.data)))
            return result
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    fields = {"photo_id": pid, "best_year_estimate": 1911, "_photo_date": old}
    if writer == "app":
        db.sync_date_label(pid, fields)
    elif writer == "batch":
        assert db.sync_date_labels_batch([fields]) == 1
    else:
        assert db.merge_date_estimate(store, pid, fields)
    assert writes == [("update" if exists else "upsert", 0), ("update", 1)]
    assert rows[0]["data"] == {**fields, "_photo_date": new, "other": True}


def test_insert_has_representation_and_human_estimate_is_protected(store):
    assert db.merge_date_estimate(store, "single", {"best_year_estimate": 1911})
    row, = store.store.rows("date_labels")
    assert row["updated_at"] and row["data"]["best_year_estimate"] == 1911
    row["data"].update(source="human", best_year_estimate=1900)
    with pytest.raises(ValueError, match="human"):
        db.merge_date_estimate(store, "single", {"best_year_estimate": 1911})
    assert row["data"]["best_year_estimate"] == 1900


def test_absent_projection_data_fails_closed(monkeypatch):
    query = Mock()
    query.table.return_value = query.select.return_value = query.order.return_value = query.range.return_value = query
    query.execute.return_value.data = [{"photo_id": "print"}]
    with pytest.raises(ValueError, match="Incomplete"):
        db.load_photo_dates(query)


def test_read_failure_before_second_batch_never_publishes_first(store, monkeypatch, tmp_path):
    reg = PhotoRegistry()
    for i in range(101):
        pid = f"p{i:03}"
        reg.register_face(pid, pid + ".jpg", f"f{i}")
        reg.set_metadata(pid, {"date_taken": "1921"})
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "_photo_registry_cache", reg)
    execute = FixtureQuery.execute
    count = 0

    def fail(query):
        nonlocal count
        if query._table == "date_labels" and query._op == "select":
            count += 1
            if count == 2:
                raise ConnectionError("read failed")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", fail)
    with pytest.raises(ConnectionError, match="read failed"):
        main.save_photo_registry(reg)
    assert not any(store.store.rows(t) for t in ("photos", "photo_faces", "date_labels"))
    assert main._photo_registry_cache is None and not (tmp_path / "photo_index.json").exists()
    main.save_photo_registry(reg)
    assert all(len(store.store.rows(t)) == 101 for t in ("photos", "photo_faces", "date_labels"))


def test_postgres_projection_keeps_documented_month_and_file_clock(store):
    fields = {"date_taken": "June 1924", "date_taken_source": "human", "exif_datetime": "2011-04-25 13:41:00"}
    store.store.rows("photos").append({"photo_id": "p", "path": "p.jpg", "other": "hidden", **fields})
    loaded = PhotoRegistry.load_from_postgres()._photos["p"]
    assert {k: loaded[k] for k in fields} == fields and "other" not in loaded
