"""Synthetic capture edits across registry loads, strict saves and retries."""

from copy import deepcopy

import pytest

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_dates import resolve_photo_date
from core.photo_registry import PhotoRegistry


PHOTO = {"photo_id": "print", "path": "print.jpg", "collection": "Synthetic"}
CAPTURE = {"date_taken": "March 1934", "date_taken_source": "human"}
CLOCK = {"exif_datetime": "2016-04-05 06:07:08", "exif_datetime_tag": "DateTimeOriginal"}
EDIT = dict(CAPTURE, date_taken="2004-07-08 09:10:11")
LATER = dict(CAPTURE, date_taken="April 1936")
OTHER_CLOCK = dict(CLOCK, exif_datetime="2018-03-02 10:11:12")
VERSION = "2024-01-01T00:00:00+00:00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path / "transport")
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    main._invalidate_all_caches()
    client.store.rows("photos").append(PHOTO.copy())
    yield client
    main._invalidate_all_caches()


def put(client, dates, **other):
    data = {"_photo_date": deepcopy(dates), **other}
    client.store.rows("date_labels")[:] = [{"photo_id": "print", "data": data, "updated_at": VERSION}]


@pytest.mark.parametrize(
    "change",
    [EDIT, dict(CAPTURE, date_taken="2003-02-01"), OTHER_CLOCK, {"exif_datetime_tag": "DateTimeDigitized"}],
)
def test_deliberate_pairs_round_trip(client, change):
    initial = {**CAPTURE, **CLOCK, "date_estimate": 1935}
    put(client, initial, best_year_estimate=1937)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", change)
    main.save_photo_registry(registry)
    wanted = {**initial, **change}
    assert db.load_photo_dates(client)["print"] == wanted
    assert client.store.rows("date_labels")[0]["data"]["best_year_estimate"] == 1937
    reloaded = main.load_photo_registry().get_metadata("print")
    assert reloaded == wanted
    assert resolve_photo_date(reloaded, None).kind == "documented"


@pytest.mark.parametrize("old, new, kind", [("human", "exif", "unknown"), ("exif", "human", "documented")])
@pytest.mark.parametrize("clock", [{}, CLOCK])
@pytest.mark.parametrize("legacy", [False, True])
def test_source_only_reclassification_keeps_the_literal_value(client, old, new, kind, clock, legacy):
    initial = {**EDIT, "date_taken_source": old, **clock}
    if legacy:
        client.store.rows("photos")[0].update(initial)
    else:
        put(client, initial)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", {"date_taken_source": new})
    main.save_photo_registry(registry)
    wanted = {**EDIT, "date_taken_source": new, **clock}
    stored = {**EDIT, "date_taken_source": new} if legacy else wanted
    assert db.load_photo_dates(client)["print"] == stored
    reloaded = PhotoRegistry.load_from_postgres().get_metadata("print")
    assert reloaded == wanted
    assert resolve_photo_date(reloaded, None).kind == kind


@pytest.mark.parametrize("change", [{"date_taken_source": "human"}, {"exif_datetime_tag": "DateTimeOriginal"}])
def test_provenance_without_a_value_cannot_attach_to_an_unseen_capture(client, change):
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", change)
    put(client, {**CAPTURE, **CLOCK})
    with pytest.raises(ValueError, match="provenance"):
        main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == {**CAPTURE, **CLOCK}
    assert client.store.rows("photos") == [PHOTO]


@pytest.mark.parametrize(
    "change, winner",
    [({"date_taken_source": "exif"}, LATER), ({"exif_datetime_tag": "DateTimeDigitized"}, OTHER_CLOCK)],
)
def test_stale_provenance_cannot_move_to_a_new_value(client, change, winner):
    initial = {**CAPTURE, **CLOCK}
    put(client, initial)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", change)
    put(client, {**initial, **winner})
    with pytest.raises(ConnectionError, match="Capture changed"):
        main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == {**initial, **winner}
    assert client.store.rows("photos") == [PHOTO]


@pytest.mark.parametrize("change", [CAPTURE, {"date_taken_source": "human"}])
def test_explicit_repeat_still_checks_the_value_seen_by_the_editor(client, change):
    put(client, CAPTURE)
    registry = main.load_photo_registry()
    put(client, LATER)
    assert registry.set_metadata("print", change)
    with pytest.raises(ConnectionError, match="Capture changed"):
        main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == LATER


def test_disjoint_newer_pairs_are_preserved_before_the_first_write(client):
    put(client, {**CAPTURE, **CLOCK, "date_estimate": 1930})
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", {"exif_datetime_tag": "DateTimeDigitized"})
    newer = {**LATER, **CLOCK, "date_estimate": 1935, "other": "keep"}
    put(client, newer, best_year_estimate=1931)
    main.save_photo_registry(registry)
    assert client.store.rows("date_labels")[0]["data"] == {
        "_photo_date": {**newer, "exif_datetime_tag": "DateTimeDigitized"},
        "best_year_estimate": 1931,
    }
    assert registry.set_metadata("print", {"date_estimate": 1936})
    with pytest.raises(ConnectionError, match="Capture changed"):
        main.save_photo_registry(registry)


def test_replacement_without_provenance_does_not_borrow_old_tags(client):
    put(client, {**CAPTURE, **CLOCK})
    registry = main.load_photo_registry()
    change = {"date_taken": "2004-07-08", "exif_datetime": OTHER_CLOCK["exif_datetime"]}
    assert registry.set_metadata("print", change)
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == change
    assert resolve_photo_date(main.load_photo_registry().get_metadata("print"), None).kind == "unknown"


def test_legacy_columns_are_not_a_stored_overlay(client):
    client.store.rows("photos")[0].update(CAPTURE)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", EDIT)
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == EDIT
    assert main.load_photo_registry().get_metadata("print") == EDIT


@pytest.mark.parametrize("initial", [{}, CAPTURE])
def test_stale_edit_refused_before_photo_write_and_stays_dirty(client, tmp_path, initial):
    put(client, initial)
    registry = main.load_photo_registry()
    registry.set_collection("print", "Local")
    assert registry.set_metadata("print", EDIT)
    put(client, LATER, anchor_comparisons=[{"comparison": "later"}])
    before = deepcopy(client.store.rows("date_labels"))
    for _ in range(2):
        with pytest.raises(ConnectionError, match="Capture changed"):
            main.save_photo_registry(registry)
        assert main._photo_registry_cache is None
        assert client.store.rows("date_labels") == before
        assert client.store.rows("photos") == [PHOTO]
        assert not (tmp_path / "photo_index.json").exists()


@pytest.mark.parametrize("new_photo", [False, True])
def test_successful_save_advances_baseline_including_new_photos(client, new_photo):
    if new_photo:
        client.store.rows("photos").clear()
    else:
        put(client, CAPTURE)
    registry = main.load_photo_registry()
    if new_photo:
        registry.register_photo("print", "print.jpg", collection="Synthetic")
    assert registry.set_metadata("print", EDIT)
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == EDIT
    db.shadow_write_photo({**PHOTO, **LATER}, strict=True)
    registry.set_collection("print", "Renamed")
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == LATER
    assert client.store.rows("photos")[0]["collection"] == "Renamed"


@pytest.mark.parametrize("exists", [False, True])
def test_disjoint_pair_race_preserves_latest_and_does_not_bless_unseen_edit(client, monkeypatch, exists):
    if exists:
        put(client, {**CAPTURE, **CLOCK})
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", EDIT)
    execute = FixtureQuery.execute
    attempts = []

    def interleave(query):
        if query._store is not client.store or query._table != "date_labels" or query._op == "select":
            return execute(query)
        if not attempts:
            dates = {**CAPTURE, **OTHER_CLOCK} if exists else OTHER_CLOCK
            put(client, dates, event_context={"kind": "outdoor"})
            client.store.rows("date_labels")[0]["updated_at"] = "2024-02-01T00:00:00+00:00"
        result = execute(query)
        attempts.append(len(result.data))
        return result

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    main.save_photo_registry(registry)
    assert attempts == [0, 1]
    wanted = {"_photo_date": {**EDIT, **OTHER_CLOCK}, "event_context": {"kind": "outdoor"}}
    assert client.store.rows("date_labels")[0]["data"] == wanted
    assert registry.set_metadata("print", dict(CLOCK, exif_datetime="2017-02-03 01:02:03"))
    with pytest.raises(ConnectionError, match="Capture changed"):
        main.save_photo_registry(registry)
    assert client.store.rows("date_labels")[0]["data"] == wanted


def test_conflicting_tag_change_during_retry_is_not_replaced(client, monkeypatch):
    put(client, CLOCK)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", OTHER_CLOCK)
    winner = dict(CLOCK, exif_datetime_tag="DateTimeDigitized")
    execute = FixtureQuery.execute

    def race(query):
        if query._store is client.store and query._table == "date_labels" and query._op == "update":
            monkeypatch.setattr(FixtureQuery, "execute", execute)
            db.shadow_write_photo({**PHOTO, **winner}, strict=True)
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", race)
    with pytest.raises(ConnectionError, match="Capture changed"):
        main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == winner


@pytest.mark.parametrize("ack", [{"photo_id": "print"}, {"photo_id": "print", "data": {"_photo_date": CAPTURE}}])
def test_matching_id_alone_cannot_confirm_an_unsaved_edit(client, monkeypatch, tmp_path, ack):
    put(client, CAPTURE)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", EDIT)
    execute = FixtureQuery.execute

    def no_write(query):
        if query._store is client.store and query._table == "date_labels" and query._op == "update":
            return FixtureResult([ack])
        return execute(query)

    with monkeypatch.context() as scoped:
        scoped.setattr(FixtureQuery, "execute", no_write)
        with pytest.raises(ConnectionError, match="Unconfirmed capture"):
            main.save_photo_registry(registry)
    assert main._photo_registry_cache is None
    assert not (tmp_path / "photo_index.json").exists()
    assert db.load_photo_dates(client)["print"] == CAPTURE
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == EDIT


def test_partial_save_can_replay_and_next_edit_uses_confirmed_baseline(client, monkeypatch, tmp_path):
    put(client, CAPTURE)
    registry = main.load_photo_registry()
    assert registry.set_metadata("print", EDIT)

    def fail(*args, **kwargs):
        raise ConnectionError("interrupted")

    with monkeypatch.context() as scoped:
        scoped.setattr(db, "shadow_write_photo_faces_batch", fail)
        with pytest.raises(ConnectionError, match="interrupted"):
            main.save_photo_registry(registry)
    assert registry._loaded_photo_dates["print"] == CAPTURE
    assert not (tmp_path / "photo_index.json").exists()
    assert db.load_photo_dates(client)["print"] == EDIT
    main.save_photo_registry(registry)
    assert registry.set_metadata("print", LATER)
    main.save_photo_registry(registry)
    assert db.load_photo_dates(client)["print"] == LATER
    assert PhotoRegistry.load(tmp_path / "photo_index.json").get_metadata("print") == LATER
