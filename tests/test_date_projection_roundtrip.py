"""Exercise the photo and estimate projections against isolated, synthetic rows."""

import json

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient
from core.photo_dates import device_timestamp, resolve_photo_date
from core.photo_registry import PhotoRegistry


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: store)
    return store


@pytest.mark.parametrize("batch", [False, True], ids=["single", "batch"])
@pytest.mark.parametrize("labels_first", [False, True], ids=["photos-first", "labels-first"])
def test_date_roundtrip(client, tmp_path, monkeypatch, batch, labels_first):
    scan = "2013-11-16 16:40:11"
    cases = {
        "known": {"date_taken": "2003", "date_taken_source": "human", "exif_datetime": scan},
        "unknown": {},
        "estimated": {},
        "range": {"date_taken": "1920-1927", "date_taken_source": "human"},
        "device": {"date_taken": scan, "date_taken_source": "exif"},
        "conflict": {"date_taken": "1952", "date_taken_source": "human"},
        "scan": {"exif_datetime": scan, "exif_datetime_tag": "DateTimeOriginal"},
        "unverified": {"date_taken": "2003"},
        "literal": {"date_taken": "  before 1930  ", "date_taken_source": "human"},
    }
    photos = [dict(meta, photo_id=key, path=f"{key}.jpg") for key, meta in cases.items()]
    labels = {
        key: {
            "photo_id": key,
            "best_year_estimate": 1935,
            "probable_range": [1930, 1940],
            "source": "human",
            "evidence": {"detail": "fixture"},
        }
        for key in ("estimated", "conflict")
    }

    def write_photos():
        if batch:
            assert db.shadow_write_photos_batch(photos, strict=True) == len(photos)
        else:
            for photo in photos:
                db.shadow_write_photo(photo, strict=True)

    def write_labels():
        if batch:
            assert db.sync_date_labels_batch(list(labels.values())) == len(labels)
        else:
            for key, label in labels.items():
                db.sync_date_label(key, label)

    if labels_first:
        for key in labels:
            db.shadow_write_photo({"photo_id": key, "path": f"{key}.jpg"}, strict=True)
        write_labels()
        write_photos()
    else:
        write_photos()
        write_labels()

    # The fixture accepts arbitrary columns, unlike the existing photos table.
    columns = set(
        "photo_id path source collection source_url upload_date width height face_count uploaded_by job_id".split()
    )
    assert all(row.keys() <= columns for row in client.store.rows("photos"))

    # Only serialized rows cross the boundary.
    for table in ("photos", "date_labels"):
        (tmp_path / f"{table}.json").write_text(json.dumps(client.store.rows(table)))
    fresh = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: fresh)
    restored = PhotoRegistry.load_from_postgres()._photos
    saved = db.load_date_labels_from_supabase()
    assert saved == labels
    for key, meta in cases.items():
        row = restored[key]
        assert row["path"] == f"{key}.jpg"
        assert {field: row[field] for field in meta} == meta
        assert resolve_photo_date(row, saved.get(key)) == resolve_photo_date(meta, labels.get(key))
        assert device_timestamp(row) == device_timestamp(meta)
    assert resolve_photo_date(restored["conflict"], saved["conflict"]).conflicts


def test_partial_update_keeps_capture_and_scan_separate(client):
    photo = {"photo_id": "partial", "path": "partial.jpg"}
    db.shadow_write_photo(dict(photo, date_taken="2003", date_taken_source="human"), strict=True)
    db.shadow_write_photos_batch([dict(photo, exif_datetime="2014:01:02 03:04:05")], strict=True)
    db.shadow_write_photo(photo, strict=True)
    assert db.load_date_labels_from_supabase() == {}
    assert client.store.rows("date_labels")[0].keys() == {"photo_id", "data"}
    row = PhotoRegistry.load_from_postgres()._photos["partial"]
    assert row["date_taken"] == "2003" and row["date_taken_source"] == "human"
    assert device_timestamp(row) == "2014:01:02 03:04:05"

    db.shadow_write_photo(dict(photo, date_taken="2010-01-02"), strict=True)
    changed = PhotoRegistry.load_from_postgres()._photos["partial"]
    assert "date_taken_source" not in changed
    assert resolve_photo_date(changed, None).year is None


@pytest.mark.parametrize("scan_first", [False, True])
def test_legacy_scan_and_documented_edit_coexist(client, scan_first):
    photo = {"photo_id": "legacy", "path": "legacy.jpg"}
    scan = dict(photo, date_taken="2013-11-16 16:40:11", date_taken_source="exif")
    capture = dict(photo, date_taken="2003-12-01 12:30:00", date_taken_source="human")
    first, second = (scan, capture) if scan_first else (capture, scan)
    db.shadow_write_photo(first, strict=True)
    assert db.shadow_write_photos_batch([second], strict=True) == 1
    row = PhotoRegistry.load_from_postgres()._photos["legacy"]
    assert row["date_taken"] == capture["date_taken"]
    assert row["date_taken_source"] == "human"
    assert device_timestamp(row) == scan["date_taken"]


def test_label_cannot_supply_or_override_photo_fields(client):
    photo = {"photo_id": "capture", "path": "capture.jpg"}
    spoof = {"_photo_date": {"date_taken": "2001", "date_taken_source": "human", "path": "other.jpg"}}
    db.shadow_write_photo(photo, strict=True)
    db.sync_date_label("capture", spoof)
    assert "date_taken" not in PhotoRegistry.load_from_postgres()._photos["capture"]
    db.shadow_write_photo(dict(photo, date_taken="1920", date_taken_source="human"), strict=True)
    assert db.sync_date_labels_batch([dict(spoof, photo_id="capture", best_year_estimate=1950)]) == 1
    row = PhotoRegistry.load_from_postgres()._photos["capture"]
    assert row["date_taken"] == "1920" and row["path"] == "capture.jpg"
    assert db.load_date_labels_from_supabase()["capture"]["best_year_estimate"] == 1950


def test_failed_read_prevents_blind_replacement(client, monkeypatch):
    photo = {"photo_id": "read-failure", "path": "fixture.jpg", "date_taken": "1920"}
    db.shadow_write_photo(photo, strict=True)
    before = json.dumps(client.store.rows("date_labels"))
    table = client.table

    def failed_select(*args):
        raise ConnectionError("date read unavailable")

    def query(name):
        result = table(name)
        if name == "date_labels":
            result.select = failed_select
        return result

    monkeypatch.setattr(client, "table", query)
    with pytest.raises(ConnectionError):
        db.shadow_write_photo(dict(photo, date_taken="1950"), strict=True)
    assert db.shadow_write_photos_batch([dict(photo, date_taken="1950")]) == 0
    assert db.sync_date_labels_batch([{"photo_id": "read-failure", "best_year_estimate": 1940}]) == 0
    assert json.dumps(client.store.rows("date_labels")) == before


def test_short_date_pages_continue_and_repeats_abort():
    from unittest.mock import MagicMock

    store = MagicMock()
    query = store.table.return_value.select.return_value.order.return_value
    execute = query.range.return_value.execute

    def page(pid):
        return MagicMock(data=[{"photo_id": pid, "data": {"_photo_date": {"date_taken": "1920"}}}])

    execute.side_effect = [page("a"), page("b"), MagicMock(data=[])]
    assert set(db.load_photo_dates(store)) == {"a", "b"}
    execute.side_effect = [page("a"), page("a"), AssertionError("unbounded read")]
    with pytest.raises(ValueError, match="repeated"):
        db.load_photo_dates(store)
