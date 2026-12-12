"""Synthetic archive edits at the storage boundary, without routes or caches."""

from copy import deepcopy

import pytest

from app import supabase_data as storage
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_registry import PhotoRegistry
from core.registry import IdentityMetadataEdit, project_identity_metadata


@pytest.fixture
def db(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(storage, "get_supabase_client", lambda: client)
    client.store.rows("photos").append(
        {"photo_id": "item", "path": "item.jpg", "source": "old", "caption": None, "updated_at": "v0"}
    )
    client.store.rows("identities").append({
        "identity_id": "item", "name": "original", "version_id": 0, "updated_at": "v0",
        "metadata": {"bio": "old", "extension": [{"flag": 1}]},
    })
    return client.store


def identity_edit(db, **fields):
    before = deepcopy(db.rows("identities")[0])
    project_identity_metadata(before)
    edit = IdentityMetadataEdit(before, {**before, **fields, "updated_at": "v1"})
    # Supply the adapter's input independently of the shared registry lifecycle.
    edit.before = before
    return edit


def save_photo(registry, *keys):
    changes = {pid: registry.metadata_patch(pid) for pid in keys or ("item",)}
    storage.write_photo_metadata_batch(changes)
    registry.finish_metadata_edits(changes, committed=True)


@pytest.mark.parametrize("moment", ["before_select", "before_update"])
@pytest.mark.parametrize("field", ["name", "bio", "caption"])
def test_same_revision_competing_edit(db, monkeypatch, field, moment):
    if field == "caption":
        row = db.rows("photos")[0]
        registry = PhotoRegistry.load_from_postgres()
        registry.set_metadata("item", {"caption": "pending"})
    else:
        row = db.rows("identities")[0]
        edit = identity_edit(db, **{field: "pending"})
    target = row["metadata"] if field == "bio" else row
    execute = FixtureQuery.execute

    def interleave(query):
        if query._op == "update":
            target[field] = "winner"
        return execute(query)

    if moment == "before_select":
        target[field] = "winner"
    else:
        monkeypatch.setattr(FixtureQuery, "execute", interleave)
    with pytest.raises(RuntimeError):
        if field == "caption":
            save_photo(registry)
        else:
            storage.write_scoped_identity("item", edit)
    assert (row["metadata"] if field == "bio" else row)[field] == "winner"
    assert row["updated_at"] == "v0"


def test_stale_noop_cannot_acknowledge_another_value(db):
    edit = identity_edit(db, bio="old")
    row = db.rows("identities")[0]
    row["metadata"]["bio"] = "winner"
    row["version_id"] += 1
    with pytest.raises(RuntimeError):
        storage.write_scoped_identity("item", edit)
    assert row["metadata"]["bio"] == "winner"


def test_note_cannot_replace_a_late_json_change_even_at_the_same_version(db, monkeypatch):
    edit = identity_edit(db, notes=[{"text": "pending"}])
    row = db.rows("identities")[0]
    execute = FixtureQuery.execute

    def interleave(query):
        if query._op == "update":
            row["metadata"]["external"] = "keep"
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    with pytest.raises(RuntimeError):
        storage.write_scoped_identity("item", edit)
    assert row["metadata"]["external"] == "keep" and "notes" not in row["metadata"]


def test_disjoint_edits_merge_and_photo_baseline_advances(db):
    edit = identity_edit(db, bio="edited")
    identity = db.rows("identities")[0]
    identity["metadata"]["external"] = "keep"
    identity["version_id"] = 4
    saved = storage.write_scoped_identity("item", edit)
    assert saved["bio"] == "edited" and saved["version_id"] == 5
    assert saved["metadata"]["external"] == "keep"

    registry = PhotoRegistry.load_from_postgres()
    registry.set_metadata("item", {"caption": "first"})
    photo = db.rows("photos")[0]
    photo.update(source="keep", updated_at="v2")
    save_photo(registry)
    assert registry.get_source("item") == "keep"
    registry.set_metadata("item", {"caption": "second"})
    save_photo(registry)
    assert photo["caption"] == "second" and photo["source"] == "keep"


@pytest.mark.parametrize("path,caption", [("moved.jpg", None), ("item.jpg", "winner")])
def test_registration_cannot_rebind_or_replace_an_edit(db, path, caption):
    registry = PhotoRegistry()
    registry.register_photo("item", "item.jpg")
    registry.set_metadata("item", {"caption": "pending"})
    db.rows("photos")[0].update(path=path, caption=caption)
    original = deepcopy(db.rows("photos"))
    with pytest.raises(RuntimeError):
        save_photo(registry)
    assert db.rows("photos") == original


def test_insert_race_cannot_fall_back_to_upsert(db, monkeypatch):
    registry = PhotoRegistry()
    registry.register_photo("new", "new.jpg")
    registry.set_source("new", "pending")
    execute = FixtureQuery.execute
    winner = {"photo_id": "new", "path": "winner.jpg", "source": "winner"}

    def insert_collision(query):
        if query._op != "select":
            db.rows("photos").append(winner)
            # The local fixture has no primary-key enforcement.
            if query._op == "insert":
                raise RuntimeError("duplicate key")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", insert_collision)
    with pytest.raises(RuntimeError, match="duplicate key"):
        save_photo(registry, "new")
    assert db.rows("photos")[-1]["path"] == "winner.jpg"


@pytest.mark.parametrize("change", ["stale", "version_type", "nested_type", "duplicate", "envelope"])
def test_identity_requires_typed_ack_of_the_entire_delta(db, monkeypatch, change):
    edit = identity_edit(db, name="changed", bio="edited")
    execute = FixtureQuery.execute

    def bad_receipt(query):
        if query._op == "select":
            return execute(query)
        row = {**deepcopy(db.rows("identities")[0]), **deepcopy(query._payload)}
        if change == "stale":
            row["name"] = "original"
        elif change == "version_type":
            row["version_id"] = True  # True == 1 in Python.
        elif change == "nested_type":
            row["metadata"]["extension"][0]["flag"] = True
        elif change == "duplicate":
            return FixtureResult([row, row])
        else:
            return FixtureResult(row)
        return FixtureResult([row])

    monkeypatch.setattr(FixtureQuery, "execute", bad_receipt)
    with pytest.raises(RuntimeError):
        storage.write_scoped_identity("item", edit)


@pytest.mark.parametrize("receipt", [True, {"ok": True}, [{"photo_id": "new", "path": "new.jpg", "source": 1}]])
def test_registration_requires_returned_fields_even_without_caption(db, monkeypatch, receipt):
    registry = PhotoRegistry()
    registry.register_photo("new", "new.jpg")
    registry.set_source("new", "1")
    execute = FixtureQuery.execute

    def bad_receipt(query):
        return execute(query) if query._op == "select" else FixtureResult(receipt)

    monkeypatch.setattr(FixtureQuery, "execute", bad_receipt)
    with pytest.raises(RuntimeError):
        save_photo(registry, "new")
    assert "new" not in registry._stored_photo_ids


@pytest.mark.parametrize("intervening", [False, True])
def test_later_batch_failure_only_reverts_acknowledged_values(db, monkeypatch, intervening):
    first = db.rows("photos")[0]
    db.rows("photos").append({"photo_id": "other", "path": "other.jpg", "source": "original"})
    registry = PhotoRegistry.load_from_postgres()
    for pid in ("item", "other"):
        registry.set_source(pid, "pending")
    execute = FixtureQuery.execute

    def fail_second(query):
        if query._op == "update" and query._matching([db.rows("photos")[1]]):
            if intervening:
                first["source"] = "winner"
            raise ConnectionError("second write failed")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", fail_second)
    with pytest.raises(ConnectionError):
        save_photo(registry, "item", "other")
    assert first["source"] == ("winner" if intervening else "old")
    assert db.rows("photos")[1]["source"] == "original"
