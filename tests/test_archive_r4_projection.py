"""Offline persistence checks. No HTTP, credentials or archive snapshots required."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from app import archive_scope, main, supabase_data
from app.fixture_supabase import FixtureClient, FixtureQuery
from core.registry import IdentityRegistry


@pytest.fixture
def store(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    rows = client.store.rows("identities")
    rows.append({
        "identity_id": "sample",
        "name": "fixture",
        "state": "INBOX",
        "version_id": 3,
        "updated_at": "2025-01-01T00:00:00Z",
        "anchor_ids": ["old"],
        "metadata": {"bio": "cached", "notes": [{"text": "removed"}]},
    })
    path = tmp_path / "identities.json"
    monkeypatch.setattr(main, "REGISTRY_PATH", path)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: client)
    monkeypatch.setattr(supabase_data, "load_identity_history_from_supabase", lambda: [])
    scope = SimpleNamespace(mode="scoped")
    monkeypatch.setattr(archive_scope, "current_scope", lambda: scope)
    return SimpleNamespace(rows=rows, path=path, registry=IdentityRegistry.load_from_postgres())


def save(registry):
    return main.save_registry(registry, changed_ids={"sample"})


def append_note(registry):
    note = registry.add_note("sample", "appended")
    note.update(community_id="fixture-a", community_slug="archive-a")
    return deepcopy(note)


def test_note_preserves_equal_version_changes_and_does_not_replay_deleted_notes(store, monkeypatch):
    note = append_note(store.registry)
    fresh = {"text": "current", "community_id": "fixture-b", "community_slug": "archive-b"}
    row = store.rows[0]
    row.update(anchor_ids=["current"], metadata={"bio": "current", "notes": [fresh], "opaque": {"x": 1}})
    writes = []
    execute = FixtureQuery.execute

    def inspect_write(query):
        if query._table == "identities" and query._op != "select":
            writes.append((query._op, set(query._payload)))
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", inspect_write)
    assert save(store.registry) is True
    assert writes == [("update", {"metadata", "version_id", "updated_at"})]
    assert row["version_id"] == 4
    assert row["metadata"] == {"bio": "current", "notes": [fresh, note], "opaque": {"x": 1}}
    for registry in (store.registry, IdentityRegistry.load_from_postgres(), IdentityRegistry.load(store.path)):
        item = registry.get_identity("sample")
        assert item["notes"] == [fresh, note]
        assert item["bio"] == "current" and item["anchor_ids"] == ["current"]


def test_metadata_survives_reload_without_promoting_untrusted_columns(store):
    row = store.rows[0]
    row["metadata"].update(anchor_ids=["spoof"], state="spoof", version_id=100, identity_id="spoof")
    store.registry.set_metadata("sample", {"bio": "edited", "birth_year": 1901}, user_source="fixture")
    row.update(version_id=8, anchor_ids=["current"])
    row["metadata"].update(birth_place="current", notes=[{"text": "current"}])
    assert save(store.registry) is True
    cold = IdentityRegistry.load_from_postgres().get_identity("sample")
    assert (cold["bio"], cold["birth_year"], cold["birth_place"]) == ("edited", 1901, "current")
    assert cold["notes"] == [{"text": "current"}]
    assert cold["anchor_ids"] == ["current"] and cold["identity_id"] == "sample"
    assert cold["state"] == "INBOX" and cold["version_id"] == 9


@pytest.mark.parametrize("field", ["version_id", "updated_at"])
def test_race_at_update_cannot_fall_back_to_overwrite_or_backup(store, monkeypatch, field):
    before = deepcopy(store.registry.get_identity("sample"))
    append_note(store.registry)
    execute = FixtureQuery.execute
    writes = []

    def interleave(query):
        if query._table == "identities" and query._op != "select":
            writes.append(query._op)
            store.rows[0][field] = 4 if field == "version_id" else "2025-02-01T00:00:00Z"
            store.rows[0]["metadata"] = {"bio": "winner"}
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    with pytest.raises(RuntimeError, match="Identity save failed"):
        save(store.registry)
    assert writes == ["update"] and store.rows[0]["metadata"] == {"bio": "winner"}
    assert store.registry.get_identity("sample") == before
    assert not store.path.exists()


def test_deleted_postgres_row_is_not_recreated(store):
    store.registry.set_metadata("sample", {"bio": "pending"}, user_source="fixture")
    store.rows.clear()
    with pytest.raises(RuntimeError, match="Identity save failed"):
        save(store.registry)
    assert not store.rows and not store.path.exists()


def test_first_insert_then_second_edit_keeps_exactly_one_new_note(store):
    registry = IdentityRegistry()
    registry._identities["sample"] = store.registry.get_identity("sample")
    store.rows.clear()
    note = append_note(registry)
    assert save(registry) is True
    registry.set_metadata("sample", {"birth_year": 1901}, user_source="fixture")
    assert save(registry) is True
    assert len(store.rows) == 1
    for cold in (IdentityRegistry.load_from_postgres(), IdentityRegistry.load(store.path)):
        item = cold.get_identity("sample")
        assert item["birth_year"] == 1901
        assert item["notes"] == [{"text": "removed"}, note]
    store.rows.clear()
    append_note(registry)
    with pytest.raises(RuntimeError, match="Identity save failed"):
        save(registry)
    assert not store.rows


@pytest.mark.parametrize("source", ["postgres", "json"])
def test_backup_merges_only_the_selected_fields_into_current_disk_state(store, monkeypatch, source):
    monkeypatch.setattr(main, "DATA_SOURCE", source)
    previous = deepcopy(store.rows)
    disk = {
        "schema_version": 1,
        "extra": "retained",
        "history": [{"marker": "kept"}],
        "identities": {
            "other": {"marker": "unrelated"},
            "sample": {
                "identity_id": "sample", "anchor_ids": ["disk"], "version_id": 11,
                "metadata": {"bio": "disk", "notes": [{"text": "disk"}], "extension": 42},
            },
        },
    }
    store.path.write_text(json.dumps(disk), encoding="utf-8")
    note = append_note(store.registry)
    store.registry.set_metadata("sample", {"birth_year": 1901}, user_source="fixture")
    assert save(store.registry) is True
    result = json.loads(store.path.read_text(encoding="utf-8"))
    assert result["extra"] == "retained" and result["history"] == disk["history"]
    assert result["identities"]["other"] == disk["identities"]["other"]
    saved = IdentityRegistry.load(store.path).get_identity("sample")
    assert saved["anchor_ids"] == ["disk"] and saved["version_id"] == 12
    assert saved["bio"] == "disk" and saved["metadata"]["extension"] == 42
    assert saved["birth_year"] == saved["metadata"]["birth_year"] == 1901
    assert saved["notes"] == saved["metadata"]["notes"] == [{"text": "disk"}, note]
    if source == "json":
        assert store.rows == previous
        assert store.registry.get_identity("sample")["bio"] == "disk"
    else:
        assert store.rows[0]["metadata"]["bio"] == "cached"


def test_invalid_offline_source_is_never_replaced_by_cached_data(store, monkeypatch):
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    store.path.write_bytes(b"{")
    append_note(store.registry)
    with pytest.raises(RuntimeError, match="Identity save failed"):
        save(store.registry)
    assert store.path.read_bytes() == b"{"
    assert store.registry.get_notes("sample") == [{"text": "removed"}]
