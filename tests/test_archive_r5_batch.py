"""Synthetic controls for scoped, in-memory write groups."""

from contextvars import Context

import pytest

from app.archive_batch import atomic_group
from app.fixture_supabase import FixtureClient, FixtureConfigError, FixtureQuery


@pytest.mark.parametrize("table", ["notifications", "photos"])
def test_second_update_aborts_group(tmp_path, monkeypatch, table):
    db = FixtureClient(tmp_path)
    ids = ("a", "b")
    rows = db.store.rows(table)
    if table == "notifications":
        rows.extend(dict(id=k, user_id="recipient", is_read=False) for k in ids)
        monkeypatch.setattr("app.supabase_data.load_photos_for_community", lambda archive: ["p"])
    else:
        rows.extend(dict(photo_id=k, source="old") for k in ids)

    execute = FixtureQuery.execute
    attempts = []

    def fail_second(q):
        if q._op == "update":
            attempts.append(q._table)
            if len(attempts) == 2:
                raise ConnectionError("second update")
        return execute(q)

    monkeypatch.setattr(FixtureQuery, "execute", fail_second)

    def publish():
        with atomic_group(db, table, ids) as group:
            for k in ids:
                if table == "notifications":
                    params = dict(p_archive="scope", p_members=["p"], p_expected=dict(id=k, user_id="recipient"))
                    query = group.rpc("archive_mark_read", params)
                else:
                    query = group.table(table).update({"source": "new"}).eq("photo_id", k)
                assert len(query.execute().data) == 1

    before = db.table(table).select("*").execute().data
    with pytest.raises(ConnectionError, match="second update"):
        publish()
    assert attempts == [table, table] and db.store.rows(table) == before
    publish()
    assert rows is db.store.rows(table) and len(rows) == 2
    assert all(row["is_read"] is True if table == "notifications" else row["source"] == "new" for row in rows)


@pytest.mark.parametrize("competing_key", ["a", "other"])
def test_interleaved_write_survives_commit_or_conflict(tmp_path, competing_key):
    db = FixtureClient(tmp_path)
    rows = db.store.rows("photos")
    rows.extend(dict(photo_id=k, source="old") for k in ("a", "other"))

    def publish():
        with atomic_group(db, "photos", ["a", "b"]) as group:
            group.table("photos").update({"source": "new"}).eq("photo_id", "a").execute()
            group.table("photos").upsert({"photo_id": "b", "source": "new"}).execute()
            assert [row["source"] for row in rows] == ["old", "old"]
            # A different request using the same fixture client.
            write = db.table("photos").update({"source": "winner"}).eq("photo_id", competing_key)
            Context().run(write.execute)

    if competing_key == "a":
        with pytest.raises(FixtureConfigError, match="conflict"):
            publish()
        assert rows == [dict(photo_id="a", source="winner"), dict(photo_id="other", source="old")]
    else:
        publish()
        assert {r["photo_id"]: r["source"] for r in rows} == {"a": "new", "b": "new", "other": "winner"}


def test_conflict_preserves_changed_flag_type_and_other_receipt(tmp_path):
    db = FixtureClient(tmp_path)
    rows = db.store.rows("notifications")
    rows.extend(dict(id=k, is_read=False) for k in ("a", "b"))
    with pytest.raises(FixtureConfigError, match="conflict"):
        with atomic_group(db, "notifications", ["a", "b"]):
            db.table("notifications").update({"is_read": True}).execute()
            rows[1]["is_read"] = 0
    assert rows[0]["is_read"] is False and type(rows[1]["is_read"]) is int


def test_replaced_backing_fails_before_update(tmp_path):
    db = FixtureClient(tmp_path)
    with pytest.raises(FixtureConfigError, match="replaced"):
        with atomic_group(db, "photos", ["a", "b"]):
            db.store._tables["photos"] = [{"photo_id": "a"}]
            db.table("photos").update({"source": "new"}).execute()
    assert db.store.rows("photos") == [{"photo_id": "a"}]


def test_unsupported_store_rejects_before_entry_but_single_passes_through():
    client = object()
    with pytest.raises(RuntimeError, match="multi-row"):
        with atomic_group(client, "photos", ["a", "b"]):
            pytest.fail("entered unsupported group")
    with atomic_group(client, "photos", ["a"]) as single:
        assert single is client
