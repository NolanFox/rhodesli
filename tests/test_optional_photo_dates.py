"""Registry, cache and scoped HTTP reads with synthetic Postgres rows."""

from collections import Counter
from contextlib import closing
from types import SimpleNamespace

import pytest
from postgrest.exceptions import APIError
from starlette.testclient import TestClient

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_registry import PhotoRegistry


PHOTO = "inbox_sample"
DATES = {"date_taken": "1931", "date_taken_source": "human"}


@pytest.fixture
def store(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    rows = client.store.rows
    rows("photos").extend(
        [
            {"photo_id": PHOTO, "path": "sample.jpg", "collection": "Synthetic", "width": 25, "height": 30},
            {"photo_id": "other", "path": "other.jpg", "collection": "Excluded"},
        ]
    )
    rows("photo_faces").extend({"photo_id": PHOTO, "face_id": f} for f in ("left", "right"))
    rows("date_labels").append({"photo_id": PHOTO, "data": {"_photo_date": DATES, "best_year_estimate": 1930}})

    # Inject at execute so the real projections, paging and cache logic all run.
    state = SimpleNamespace(client=client, reads=Counter(), fail=None, on_read=None, error=ConnectionError())
    execute = FixtureQuery.execute

    def read(query):
        if query._store is client.store and query._op == "select":
            table = query._table
            state.reads[table] += 1
            if table == state.fail and state.on_read in (None, state.reads[table]):
                if state.error is None:
                    return FixtureResult(None)
                raise state.error
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", read)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    monkeypatch.setattr(db, "get_community_by_slug", lambda slug: {"id": "mock", "slug": slug, "name": "Mock"})
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    monkeypatch.setattr(main, "load_registry", lambda: SimpleNamespace(_identities={}, list_identities=lambda: []))
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda *_: {PHOTO})
    monkeypatch.setattr(main, "_photo_alias_build_failed", False)
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "_photo_cache_needs_dates", False, raising=False)
    main._invalidate_all_caches()
    return state


@pytest.mark.parametrize("empty", [False, True])
def test_successful_scan_including_empty_is_cached(store, empty):
    if empty:
        store.client.store.rows("date_labels").clear()
    main._build_caches()
    registry = main.load_photo_registry()
    assert main.load_photo_registry() is registry
    assert registry.get_metadata(PHOTO) == ({} if empty else DATES)
    assert main.get_photo_metadata(PHOTO).get("date_taken") == (None if empty else "1931")
    assert store.reads["photos"] == store.reads["photo_faces"] == 2
    assert store.reads["date_labels"] == (1 if empty else 2)


@pytest.mark.parametrize("failure", ["first", "missing", "terminal"])
def test_failed_scan_preserves_aliases_and_faces_then_retries_without_invalidation(store, failure):
    store.fail = "date_labels"
    store.on_read = 2 if failure == "terminal" else 1
    if failure == "missing":
        store.error = None
    key = main.generate_photo_id("sample.jpg")
    main._build_caches()
    assert store.reads["date_labels"] == store.on_read
    assert main._photo_registry_cache is None
    assert not main._photo_alias_build_failed
    assert main._photo_id_aliases[PHOTO] == key
    assert set(main._photo_cache) == {key, main.generate_photo_id("other.jpg")}
    assert "date_taken" not in main._photo_cache[key]
    assert main._face_to_photo_cache == {"left": key, "right": key}

    recovered = main.load_photo_registry()
    assert recovered.get_metadata(PHOTO) == DATES
    assert main.get_photo_metadata(key)["date_taken"] == "1931"
    assert main.load_photo_registry() is recovered
    assert store.reads["date_labels"] == store.on_read + 2


def test_persistent_outage_keeps_registry_and_scope_but_direct_reads_raise(store):
    store.fail = "date_labels"
    with pytest.raises(ConnectionError):
        db.load_photo_dates(store.client)
    registry = main.load_photo_registry()
    key = main.generate_photo_id("sample.jpg")
    assert registry.resolve_photo_id(key) == PHOTO
    assert registry.get_faces_in_photo(key) == {"left", "right"}
    assert registry.get_photo_for_face("right") == PHOTO
    assert registry._photos[PHOTO]["width"] == 25
    assert registry.get_collection("other") == "Excluded"
    request = SimpleNamespace(state=SimpleNamespace(community={"id": "mock", "slug": "rhodes"}))
    visible = main.photo_visibility_predicate(request)
    assert visible(key) and not visible(main.generate_photo_id("other.jpg"))
    assert main._photo_registry_cache is None


def test_label_alias_survives_failed_registry_enrichment(store):
    store.fail, store.on_read = "date_labels", 3  # First scan succeeds, registry scan fails.
    labels = main._load_date_labels()
    assert labels[main.generate_photo_id("sample.jpg")] == labels[PHOTO] == {"best_year_estimate": 1930}
    assert main._photo_registry_cache is None
    assert main.load_photo_registry().get_metadata(PHOTO) == DATES
    assert main._load_date_labels() is labels


@pytest.mark.parametrize("table", ["photos", "photo_faces"])
def test_mandatory_reads_still_fail(store, table):
    store.fail = table
    assert PhotoRegistry.load_from_postgres() is None
    with pytest.raises(RuntimeError, match="registry unavailable"):
        main.load_photo_registry()
    assert main._photo_registry_cache is None
    assert store.reads["date_labels"] == 0


@pytest.mark.parametrize("outage", [False, True])
def test_collections_http_cold_then_warm_or_recovered(store, tmp_path, monkeypatch, outage):
    # This route reads collection cards from the local index after loading the registry.
    monkeypatch.setattr(main.storage, "get_photo_url", lambda path: f"/photos/{path}")
    index = PhotoRegistry()
    for row in store.client.store.rows("photos"):
        index.register_photo(row["photo_id"], row["path"], collection=row["collection"])
    index.save(tmp_path / "photo_index.json")
    if outage:
        store.fail, store.on_read = "date_labels", 1
        store.error = APIError({"message": "synthetic", "code": "503", "hint": "", "details": ""})

    with closing(TestClient(main.app, raise_server_exceptions=False)) as http:
        for _ in range(2):
            response = http.get("/collections")
            assert response.status_code == 200
            assert "/collection/synthetic" in response.text and "/collection/excluded" not in response.text
    assert store.reads["date_labels"] == (3 if outage else 2)
    assert main._photo_registry_cache.get_metadata(PHOTO) == DATES


def test_scoped_download_during_date_outage(store, tmp_path, monkeypatch):
    store.fail = "date_labels"
    monkeypatch.setattr(main, "photos_path", tmp_path)
    monkeypatch.setattr(main.storage, "is_r2_mode", lambda: False)
    for name in ("sample.jpg", "other.jpg"):
        (tmp_path / name).write_bytes(b"synthetic")
    with closing(TestClient(main.app)) as http:
        for _ in range(2):
            response = http.get(f"/photo/{main.generate_photo_id('sample.jpg')}/download")
            assert response.status_code == 200 and response.content == b"synthetic"
            assert http.get(f"/photo/{main.generate_photo_id('other.jpg')}/download").status_code == 404
    assert store.reads["date_labels"] >= 2 and main._photo_registry_cache is None


def test_required_pages_include_one_terminal_read_then_stay_cached(store):
    first = main.load_photo_registry()
    for table in ("photos", "photo_faces"):
        records = len(store.client.store.rows(table))
        assert store.reads[table] == (records + 999) // 1000 + 1
    before = store.reads.copy()
    assert main.load_photo_registry() is first
    assert store.reads == before
