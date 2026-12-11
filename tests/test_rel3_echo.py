"""Synthetic write acknowledgements and partial date-label counts."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import supabase_data as db


PHOTOS = [{"photo_id": "a", "face_ids": ["x"]}, {"photo_id": "b", "face_ids": ["y"]}]
FACES = [{"photo_id": "a", "face_id": "x"}, {"photo_id": "b", "face_id": "y"}]


@pytest.fixture
def tables(monkeypatch):
    tables = {name: Mock() for name in ("photos", "photo_faces", "date_labels")}
    client = SimpleNamespace(table=tables.__getitem__)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    monkeypatch.setattr(db, "_date_versions", lambda client, ids: {})
    return tables


@pytest.mark.parametrize("single", [True, False])
@pytest.mark.parametrize("data", [None, [], {"photo_id": "a"}, [None], [{}], [{"photo_id": "b"}]])
def test_strict_photo_requires_confirmation_before_date_write(tables, single, data):
    tables["photos"].upsert.return_value.execute.return_value = SimpleNamespace(data=data)
    row = {"photo_id": "a", "date_taken": "1900"}
    with pytest.raises(ConnectionError):
        if single:
            db.shadow_write_photo(row, strict=True)
        else:
            db.shadow_write_photos_batch([row], strict=True)
    tables["date_labels"].upsert.assert_not_called()


def test_single_photo_accepts_matching_id(tables):
    tables["photos"].upsert.return_value.execute.return_value = SimpleNamespace(data=[{"photo_id": "a"}])
    db.shadow_write_photo(PHOTOS[0], strict=True)
    tables["photos"].upsert.return_value.execute.assert_called_once_with()


@pytest.mark.parametrize(
    "table,write,expected",
    [
        ("photos", db.shadow_write_photos_batch, PHOTOS),
        ("photo_faces", db.shadow_write_photo_faces_batch, FACES),
    ],
)
def test_strict_batches_require_exact_ids_in_any_order(tables, table, write, expected):
    execute = tables[table].upsert.return_value.execute
    first, second = expected
    key = "face_id" if table == "photo_faces" else "photo_id"
    for bad in ([], [first], [first, first], [first, {**second, key: "wrong"}], [first, second, first]):
        execute.return_value = SimpleNamespace(data=bad)
        with pytest.raises(ConnectionError):
            write(PHOTOS, strict=True)
    execute.return_value = SimpleNamespace(data=[second, first])
    assert write(PHOTOS, strict=True) == 2
    execute.return_value = SimpleNamespace(data=[])
    assert write(PHOTOS, strict=False) == 2


def test_strict_faces_reject_swapped_parent_photos(tables):
    swapped = [{**FACES[0], "photo_id": "b"}, {**FACES[1], "photo_id": "a"}]
    tables["photo_faces"].upsert.return_value.execute.return_value = SimpleNamespace(data=swapped)
    with pytest.raises(ConnectionError):
        db.shadow_write_photo_faces_batch(PHOTOS, strict=True)


@pytest.mark.parametrize(
    "second", [ConnectionError("interrupted"), SimpleNamespace(data=[{"photo_id": "c"}])]
)
def test_label_count_keeps_confirmed_prefix_on_late_failure(tables, second):
    insert = tables["date_labels"].upsert
    insert.return_value.execute.side_effect = [SimpleNamespace(data=[{"photo_id": "a"}]), second]
    assert db.sync_date_labels_batch([{"photo_id": pid} for pid in "abc"]) == 1
    assert [call.args[0]["photo_id"] for call in insert.call_args_list] == ["a", "b"]


def test_label_conflict_counts_once_after_confirmed_retry(tables, monkeypatch):
    versions = Mock(side_effect=[{}, {"a": ({"kept": True}, None)}])
    monkeypatch.setattr(db, "_date_versions", versions)
    labels = tables["date_labels"]
    labels.upsert.return_value.execute.return_value = SimpleNamespace(data=[])
    update = labels.update.return_value.eq.return_value.is_.return_value
    update.execute.return_value = SimpleNamespace(data=[{"photo_id": "a"}])
    assert db.sync_date_labels_batch([{"photo_id": "a"}]) == 1
    assert labels.update.call_args.args[0]["data"]["kept"] is True
    update.execute.assert_called_once_with()
