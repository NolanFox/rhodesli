"""Synthetic registry reads, optional date failures and metadata recovery."""

import hashlib

import pytest

from app import supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_dates import UNKNOWN, device_timestamp, resolve_photo_date
from core.photo_registry import PhotoRegistry


CAPTURE = {"date_taken": "June 1924", "date_taken_source": "human"}
CLOCK = {"exif_datetime": "2011-04-25 13:41:00", "exif_datetime_tag": "DateTimeOriginal"}
RAW = {**CAPTURE, **CLOCK, "date_estimate": "1920s"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    instance = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: instance)
    rows = instance.store.rows
    for name in ("second", "first"):
        rows("photos").append({"photo_id": name, "path": f"{name}.jpg", "collection": "Synthetic"})
        rows("photo_faces").append({"photo_id": name, "face_id": f"face-{name}"})
        rows("date_labels").append({"photo_id": name, "data": {"_photo_date": dict(CAPTURE)}, "updated_at": None})
    return instance


def _assert_base(registry):
    alias = hashlib.sha256(b"first.jpg").hexdigest()[:16]
    assert registry.get_faces_in_photo(alias) == {"face-first"}
    assert registry.get_photo_for_face("face-second") == "second"
    assert registry.get_collection("first") == "Synthetic"
    assert registry.get_metadata("second") == CAPTURE


@pytest.mark.parametrize("bad", [["x"], {}, False, 5, 1924.5, "   "])
@pytest.mark.parametrize("field", list(RAW))
def test_malformed_overlay_keeps_raw_pair_and_other_photos(client, field, bad):
    rows = client.store.rows
    rows("photos")[1].update(RAW, private_column="omit")
    if field in CAPTURE:
        overlay = {"date_taken": "1911", "date_taken_source": "exif"}
    elif field in CLOCK:
        overlay = {"exif_datetime": "2012-03-01 00:00:00", "exif_datetime_tag": "DateTime"}
    else:
        overlay = {}
    overlay[field] = bad
    rows("date_labels")[1]["data"]["_photo_date"] = overlay

    registry = PhotoRegistry.load_from_postgres()
    _assert_base(registry)
    assert registry.get_metadata("first") == RAW
    assert registry.photo_dates_unavailable

    # A corrected row is visible on the next load, without restarting.
    rows("date_labels")[1]["data"]["_photo_date"] = {"date_taken": "1911", "date_taken_source": "human"}
    refreshed = PhotoRegistry.load_from_postgres()
    assert refreshed.get_metadata("first") == dict(RAW, date_taken="1911")
    assert not refreshed.photo_dates_unavailable


def test_bad_source_without_raw_capture_cannot_leak_as_an_untagged_date(client):
    client.store.rows("date_labels")[1]["data"]["_photo_date"] = {
        "date_taken": "1911",
        "date_taken_source": ["human"],
        **CLOCK,
        "date_estimate": "1910s",
        "collection": "ignore",
    }
    registry = PhotoRegistry.load_from_postgres()
    _assert_base(registry)
    assert registry.get_metadata("first") == {**CLOCK, "date_estimate": "1910s"}


@pytest.mark.parametrize("overlay", [
    {key: None for key in RAW},
    {"date_taken": CLOCK["exif_datetime"], "date_taken_source": "exif"},
])
def test_nulls_and_device_clocks_preserve_documented_capture(client, overlay):
    client.store.rows("photos")[1].update(RAW)
    client.store.rows("date_labels")[1]["data"]["_photo_date"] = overlay
    registry = PhotoRegistry.load_from_postgres()
    assert registry.get_metadata("first") == RAW
    assert not registry.photo_dates_unavailable


@pytest.mark.parametrize("field", list(RAW))
def test_malformed_raw_group_cannot_poison_valid_enrichment(client, field):
    rows = client.store.rows
    rows("photos")[1].update(RAW)
    rows("photos")[1][field] = ["malformed"]
    rows("date_labels")[1]["data"]["_photo_date"] = {"date_estimate": 1930}
    registry = PhotoRegistry.load_from_postgres()
    _assert_base(registry)
    metadata = registry.get_metadata("first")
    assert metadata["date_estimate"] == 1930
    for pair in (CAPTURE, CLOCK):
        if field in pair:
            assert not metadata.keys() & pair.keys()
        else:
            assert pair.items() <= metadata.items()


@pytest.mark.parametrize("field", ["date_taken", "date_taken_source"])
def test_malformed_provenance_never_becomes_documented(field):
    metadata = {**CAPTURE, field: ["1924"], "exif_datetime": {"invalid": "clock"}}
    assert resolve_photo_date(metadata, None).kind == UNKNOWN
    assert device_timestamp(metadata) is None


def test_merge_failure_is_local_and_getters_do_not_retry(client, monkeypatch):
    client.store.rows("photos")[1].update(RAW)
    merge = db._merge_photo_dates
    calls = []

    def fail_one(previous, fields):
        calls.append(1)
        if previous.get("exif_datetime"):
            previous.clear()
            raise ValueError("invalid optional merge")
        return merge(previous, fields)

    monkeypatch.setattr(db, "_merge_photo_dates", fail_one)
    registry = PhotoRegistry.load_from_postgres()
    assert registry is not None and registry.photo_dates_unavailable
    monkeypatch.setattr(db, "get_supabase_client", lambda: pytest.fail("unexpected database read"))
    _assert_base(registry)
    assert registry.get_metadata("first") == RAW
    assert len(calls) == 2


def test_short_required_pages_continue_until_empty(client, monkeypatch):
    execute = FixtureQuery.execute
    sizes = {"photos": [], "photo_faces": []}

    def capped(query):
        result = execute(query)
        if query._table in sizes:
            result.data = result.data[:1]
            sizes[query._table].append(len(result.data))
        return result

    monkeypatch.setattr(FixtureQuery, "execute", capped)
    registry = PhotoRegistry.load_from_postgres()
    _assert_base(registry)
    assert registry.get_faces_in_photo("second") == {"face-second"}
    assert sizes == {"photos": [1, 1, 0], "photo_faces": [1, 1, 0]}


@pytest.mark.parametrize("table", ["photos", "photo_faces"])
@pytest.mark.parametrize("failure", ["null", "repeat"])
def test_broken_required_scan_cannot_publish_a_partial_registry(client, monkeypatch, table, failure):
    execute = FixtureQuery.execute
    first_page = []

    def broken(query):
        if query._table != table:
            return execute(query)
        if not first_page:
            first_page.extend(execute(query).data[:1])
            return FixtureResult(first_page)
        return FixtureResult(None if failure == "null" else first_page)

    monkeypatch.setattr(FixtureQuery, "execute", broken)
    assert PhotoRegistry.load_from_postgres() is None


def test_metadata_only_refresh_retries_once_then_uses_cache(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    for key in ("_photo_registry_cache", "_photo_cache", "_face_to_photo_cache", "_photo_id_aliases"):
        monkeypatch.setattr(main, key, None)
    for key in ("_photo_cache_needs_dates", "_photo_cache_building", "_photo_alias_build_failed"):
        monkeypatch.setattr(main, key, False)

    load_dates = db.load_photo_dates
    attempts = []

    def fail_once(connection):
        attempts.append(1)
        if len(attempts) == 1:
            raise ConnectionError("temporary date outage")
        return load_dates(connection)

    monkeypatch.setattr(db, "load_photo_dates", fail_once)
    first = main.get_photo_metadata("first")
    assert first["collection"] == "Synthetic" and "date_taken" not in first
    for key in ("first", main.generate_photo_id("first.jpg"), "second"):
        assert main.get_photo_metadata(key)["date_taken"] == CAPTURE["date_taken"]
    assert len(attempts) == 2
