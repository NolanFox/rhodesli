"""Synthetic checks for metadata saves with a registry shared by multiple archives."""

import json
from unittest.mock import Mock, call

import pytest

from app.fixture_supabase import FixtureClient, FixtureQuery
from core.photo_registry import PhotoRegistry
from tests.test_archive_contract_edges import archives


@pytest.fixture
def storage(monkeypatch, tmp_path):
    from app import main, supabase_data

    db = FixtureClient(tmp_path)
    db.table = Mock(spec=db.table, wraps=db.table)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: db)
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    registry = PhotoRegistry()
    for pid in ("a", "b", "c"):
        registry.register_face(pid, f"{pid}.jpg", f"face-{pid}", collection="cached")
    return registry, db


def test_only_selected_rows_reach_storage(storage, tmp_path, monkeypatch):
    from app import main

    registry, db = storage
    db.store.rows("photos").extend([{"photo_id": "a", "path": "a.jpg", "face_count": 4, "updated_at": None}, {"photo_id": "b", "collection": "newer"}])
    registry.set_collection("a", "updated")
    registry.set_source("c", "updated")
    registry._photos["a"]["photo_id"] = "b"  # The registry key controls the write.
    monkeypatch.setattr(registry, "save", Mock(spec=registry.save, side_effect=AssertionError("full registry save")))
    main.save_photo_registry(registry, changed_ids=["a", "c", "a"])

    assert db.table.call_args_list and all(entry == call("photos") for entry in db.table.call_args_list)
    rows = {row["photo_id"]: row for row in db.store.rows("photos")}
    assert set(rows) == {"a", "b", "c"}
    assert rows["a"]["collection"] == rows["c"]["source"] == "updated"
    assert rows["a"]["face_count"] == 4 and "face_ids" not in rows["a"]
    assert rows["b"] == {"photo_id": "b", "collection": "newer"}
    assert not (tmp_path / "photo_index.json").exists()
    registry.save.assert_not_called()


def test_bulk_projection_deduplicates_and_separates_optional_columns(storage, monkeypatch):
    from app import main

    registry, db = storage
    batches = []
    insert = FixtureQuery.insert

    def record_insert(query, values, *args, **kwargs):
        batches.append(values)
        return insert(query, values, *args, **kwargs)

    monkeypatch.setattr(FixtureQuery, "insert", record_insert)
    registry.set_metadata("a", {"back_image": "reverse.jpg"})
    main.save_photo_registry(registry, changed_ids=["a", "a", "c"])
    assert db.table.call_args_list and all(entry == call("photos") for entry in db.table.call_args_list)
    assert len(batches) == 2
    rows = [row for batch in batches for row in batch]
    assert sorted(row["photo_id"] for row in rows) == ["a", "c"]
    assert [row["photo_id"] for row in rows if "back_image" in row] == ["a"]


@pytest.mark.parametrize("selection", [[], set(), frozenset()])
def test_empty_selection_never_means_full_save(storage, tmp_path, selection):
    from app import main

    registry, db = storage
    main.save_photo_registry(registry, changed_ids=selection)
    db.table.assert_not_called()
    assert not (tmp_path / "photo_index.json").exists()


@pytest.mark.parametrize("selection", ["ab", ["a", "missing"], ["a", None]])
def test_validate_entire_selection_before_writing(storage, tmp_path, selection):
    from app import main

    registry, db = storage
    with pytest.raises((TypeError, ValueError)):
        main.save_photo_registry(registry, changed_ids=selection)
    db.table.assert_not_called()
    assert not (tmp_path / "photo_index.json").exists()


def test_failed_insert_propagates_without_json_backup(storage, tmp_path, monkeypatch):
    from app import main

    registry, db = storage
    path = tmp_path / "photo_index.json"
    path.write_text("untouched")
    execute = FixtureQuery.execute

    def fail_insert(query):
        if query._op == "insert":
            raise ConnectionError("registration unavailable")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", fail_insert)
    with pytest.raises(ConnectionError):
        main.save_photo_registry(registry, changed_ids={"a"})
    assert db.table.call_args_list and all(entry == call("photos") for entry in db.table.call_args_list)
    assert path.read_text() == "untouched"


def test_json_edit_preserves_newer_disk_rows_and_both_face_maps(storage, tmp_path, monkeypatch):
    from app import main

    registry, db = storage
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    path = tmp_path / "photo_index.json"
    registry.save(path)
    expected = json.loads(path.read_text())
    registry.register_face("a", "a.jpg", "stale-face")
    registry._photos["a"].update(path="stale.jpg", face_count=0)
    registry.set_collection("b", "stale")
    registry.set_metadata("a", {"caption": "edited"})
    main.save_photo_registry(registry, changed_ids={"a"})
    expected["photos"]["a"]["caption"] = "edited"
    assert json.loads(path.read_text()) == expected
    db.table.assert_not_called()


@pytest.mark.parametrize(
    "endpoint,fields,expected",
    [
        ("photo/a/collection", {"collection": "changed"}, {"a"}),
        ("photo/a/source", {"source": "changed"}, {"a"}),
        ("photo/a/source-url", {"source_url": "https://example.invalid/"}, {"a"}),
        ("photo/a/metadata", {"caption": "changed"}, {"a"}),
        ("photo/a/back-transcription", {"back_transcription": "changed"}, {"a"}),
        ("photos/bulk-update-source", {"photo_ids": '["a","a2"]', "source": "changed"}, {"a", "a2"}),
    ],
)
def test_scoped_routes_supply_changed_registry_keys(
    archives, client, auth_enabled, admin_user, endpoint, fields, expected
):
    result = client.post(f"/api/{endpoint}", data=fields)
    assert result.status_code == 200
    archives.save.assert_called_once()
    assert set(archives.save.call_args.kwargs["changed_ids"]) == expected
