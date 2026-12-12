"""Synthetic reads for capture recovery and concurrent cache prewarm."""

from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event, local

import pytest

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery
from core.photo_registry import PhotoRegistry


@pytest.fixture
def rows(tmp_path, monkeypatch):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: client)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    for name in (
        "_photo_registry_cache", "_date_labels_cache", "_photo_cache", "_face_to_photo_cache", "_photo_id_aliases",
    ):
        monkeypatch.setattr(main, name, None)
    for name in ("_photo_cache_building", "_photo_alias_build_failed", "_photo_cache_needs_dates"):
        monkeypatch.setattr(main, name, False)
    rows = client.store.rows
    rows("photos").extend([
        {"photo_id": "inbox_a", "path": "a.jpg", "collection": "Sample", "date_taken": "1930"},
        {"photo_id": "b", "path": "b.jpg", "collection": "Sample"},
    ])
    rows("photo_faces").append({"photo_id": "inbox_a", "face_id": "face-a"})
    rows("date_labels").extend([
        {"photo_id": "inbox_a", "data": {"best_year_estimate": 1910, "_photo_date": {"date_taken": "1911"}}},
        {"photo_id": "b", "data": {"_photo_date": {"date_taken": "1912"}}},
    ])
    return rows


@pytest.mark.parametrize("field", ["data", "_photo_date"])
@pytest.mark.parametrize("bad", [[], ["bad"], False, 0, "bad", None])
def test_unreadable_container_preserves_other_rows_and_retries(rows, field, bad):
    row = rows("date_labels")[0]
    previous = row["data"]
    row["data"] = bad if field == "data" else {**previous, "_photo_date": bad}
    alias = main.generate_photo_id("a.jpg")
    first = main.get_photo_metadata(alias)
    assert first["date_taken"] == "1930" and first["collection"] == "Sample"
    assert main._photo_cache[main.generate_photo_id("b.jpg")]["date_taken"] == "1912"
    assert main._photo_id_aliases["inbox_a"] == alias
    assert main._face_to_photo_cache["face-a"] == alias
    assert main._photo_registry_cache is None and main._photo_cache_needs_dates

    row["data"] = previous
    assert main.get_photo_metadata("inbox_a")["date_taken"] == "1911"
    assert main.get_photo_metadata(alias)["date_taken"] == "1911"
    assert main._photo_registry_cache is not None and not main._photo_cache_needs_dates


@pytest.mark.parametrize("data", [{}, {"best_year_estimate": 1922}, {"_photo_date": {}}])
def test_absent_or_empty_capture_stays_cacheable(rows, data):
    rows("date_labels")[0]["data"] = data
    registry = main.load_photo_registry()
    assert not registry.photo_dates_unavailable and registry.get_metadata("inbox_a") == {"date_taken": "1930"}
    assert main.load_photo_registry() is registry


@pytest.mark.parametrize("degraded", [False, True])
def test_parallel_prewarm_shares_one_registry_scan(rows, monkeypatch, degraded):
    if degraded:
        rows("date_labels")[0]["data"]["_photo_date"] = []
    started, joined = Event(), Event()
    worker = local()
    reads = []
    execute, result = FixtureQuery.execute, Future.result

    def read(query):
        reads.append(query._table)
        if query._table == "photos":
            if getattr(worker, "building", False):
                joined.set()  # A competing scan on a cold cache also releases the first reader.
            elif not started.is_set():
                started.set()
                assert joined.wait(5)
        return execute(query)

    def wait(future, *args, **kwargs):
        if getattr(worker, "building", False):
            joined.set()  # The builder is waiting with the build lock held.
            kwargs.setdefault("timeout", 5)
        return result(future, *args, **kwargs)

    def build():
        worker.building = True
        main._build_caches()

    monkeypatch.setattr(FixtureQuery, "execute", read)
    monkeypatch.setattr(Future, "result", wait)
    with ThreadPoolExecutor(2) as pool:
        labels = pool.submit(main._load_date_labels)
        assert started.wait(5)
        pool.submit(build).result(timeout=5)
        labels = labels.result(timeout=5)
    alias = main.generate_photo_id("a.jpg")
    assert labels[alias] == labels["inbox_a"] == {"best_year_estimate": 1910}
    assert main._photo_cache[alias]["date_taken"] == ("1930" if degraded else "1911")
    assert reads.count("photos") == reads.count("photo_faces") == 2
    assert reads.count("date_labels") == 4  # Each scan includes the terminal page.
    if degraded:
        assert main._photo_registry_cache is None
        rows("date_labels")[0]["data"]["_photo_date"] = {"date_taken": "1913"}
        assert main.get_photo_metadata(alias)["date_taken"] == "1913"
    else:
        assert main.get_photo_metadata(alias)["date_taken"] == "1911"
        assert reads.count("date_labels") == 4


@pytest.mark.parametrize("fails", [False, True])
def test_invalidated_read_cannot_replace_or_clear_new_registry(rows, monkeypatch, fails):
    started, release = Event(), Event()
    original = PhotoRegistry.load_from_postgres

    def pause_first():
        registry = original()
        if not started.is_set():
            started.set()
            assert release.wait(5)
            if fails:
                raise ConnectionError("interrupted read")
        return registry

    monkeypatch.setattr(PhotoRegistry, "load_from_postgres", staticmethod(pause_first))
    with ThreadPoolExecutor(2) as pool:
        old = pool.submit(main.load_photo_registry)
        try:
            assert started.wait(5)
            main._photo_registry_cache = None
            rows("date_labels")[0]["data"]["_photo_date"] = {"date_taken": "1914"}
            fresh = pool.submit(main.load_photo_registry).result(timeout=5)
        finally:
            release.set()
        if fails:
            with pytest.raises(ConnectionError, match="interrupted read"):
                old.result(timeout=5)
        else:
            old.result(timeout=5)
    assert main.load_photo_registry() is fresh
    assert fresh.get_metadata("inbox_a") == {"date_taken": "1914"}


def test_unreadable_document_retries_without_hiding_other_labels(rows):
    broken, other = rows("date_labels")
    other["data"]["best_year_estimate"] = 1920
    saved = broken["data"]
    broken["data"] = []
    assert main._load_date_labels() == {"b": {"best_year_estimate": 1920}}
    assert main._date_labels_cache is None
    broken["data"] = saved
    repaired = main._load_date_labels()
    assert repaired[main.generate_photo_id("a.jpg")] == repaired["inbox_a"] == {"best_year_estimate": 1910}
    assert main._load_date_labels() is repaired


@pytest.mark.parametrize("projection", ["labels", "captures"])
@pytest.mark.parametrize("continuous", [False, True])
def test_malformed_rows_participate_in_drift_check(rows, monkeypatch, projection, continuous):
    # Row b sorts first. An invalid first traversal must not taint a later
    # accepted repair, and changing invalid values must not appear stable.
    row = rows("date_labels")[1]
    repaired = {"best_year_estimate": 1921, "_photo_date": {"date_taken": "1922"}}
    execute = FixtureQuery.execute
    reads = []

    def change(query):
        if len(reads) % 3 == 0:
            row["data"] = [len(reads)] if continuous or not reads else repaired
        reads.append(query._table)
        return execute(query.limit(1))

    monkeypatch.setattr(FixtureQuery, "execute", change)
    if projection == "labels":
        labels = db.load_date_labels_from_supabase()
        if continuous:
            assert labels is None
        else:
            assert labels["b"] == {"best_year_estimate": 1921}
            assert not labels.malformed
    elif continuous:
        with pytest.raises(ConnectionError):
            db.load_photo_dates(db.get_supabase_client())
    else:
        dates = db.load_photo_dates(db.get_supabase_client())
        assert dates.get("b") == {"date_taken": "1922"}
    assert reads == ["date_labels"] * 9


@pytest.mark.parametrize("prewarm", ["labels", "maps"])
def test_full_invalidation_during_prewarm_keeps_new_labels_and_maps(rows, monkeypatch, prewarm):
    started, release = Event(), Event()
    original = PhotoRegistry.load_from_postgres

    def pause():
        registry = original()
        if not started.is_set():
            started.set()
            assert release.wait(5)
        return registry

    monkeypatch.setattr(PhotoRegistry, "load_from_postgres", staticmethod(pause))
    with ThreadPoolExecutor(2) as pool:
        old = pool.submit(main._load_date_labels if prewarm == "labels" else main._build_caches)
        try:
            assert started.wait(5)
            rows("date_labels")[0]["data"] = {"best_year_estimate": 1923, "_photo_date": {"date_taken": "1924"}}
            pool.submit(main._invalidate_all_caches).result(timeout=5)
            labels = pool.submit(main._load_date_labels).result(timeout=5)
        finally:
            release.set()
        old.result(timeout=5)
    alias = main.generate_photo_id("a.jpg")
    assert main._load_date_labels() is labels
    assert labels[alias] == {"best_year_estimate": 1923}
    assert main.get_photo_metadata(alias)["date_taken"] == "1924"
    assert main._face_to_photo_cache["face-a"] == main._photo_id_aliases["inbox_a"] == alias


@pytest.mark.parametrize("projection", ["labels", "registry"])
def test_concurrent_failure_wakes_waiters_and_next_request_retries(rows, monkeypatch, projection):
    started, joined = Event(), Event()
    calls = []
    result = Future.result
    is_label = projection == "labels"
    load = main._load_date_labels if is_label else main.load_photo_registry
    original = db.load_date_labels_from_supabase if is_label else PhotoRegistry.load_from_postgres

    def fail_once():
        calls.append(1)
        if len(calls) == 1:
            started.set()
            assert joined.wait(5)
            raise ConnectionError("temporary read failure")
        joined.set()
        return original()

    def wait(future, *args, **kwargs):
        pending = main._date_labels_cache if is_label else main._photo_registry_cache
        if future is pending:
            joined.set()
            kwargs.setdefault("timeout", 5)
        return result(future, *args, **kwargs)

    if is_label:
        monkeypatch.setattr(db, "load_date_labels_from_supabase", fail_once)
    else:
        monkeypatch.setattr(PhotoRegistry, "load_from_postgres", staticmethod(fail_once))
    monkeypatch.setattr(Future, "result", wait)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(load)
        assert started.wait(5)
        second = pool.submit(load)
        for task in (first, second):
            if is_label:
                assert task.result(timeout=5) == {}
            else:
                with pytest.raises(ConnectionError, match="temporary read failure"):
                    task.result(timeout=5)
    assert len(calls) == 1 and joined.is_set()
    recovered = load()
    assert load() is recovered and len(calls) == 2
    if is_label:
        assert recovered["inbox_a"] == {"best_year_estimate": 1910}
    else:
        assert recovered.get_metadata("inbox_a") == {"date_taken": "1911"}


def test_repeated_invalidation_discards_both_builds_and_allows_retry(rows, monkeypatch):
    original = PhotoRegistry.load_from_postgres
    calls = []

    def invalidate_twice():
        registry = original()
        calls.append(1)
        if len(calls) <= 2:
            main._invalidate_all_caches()
        return registry

    monkeypatch.setattr(PhotoRegistry, "load_from_postgres", staticmethod(invalidate_twice))
    with pytest.raises(RuntimeError, match="repeatedly invalidated"):
        main._build_caches()
    assert len(calls) == 2 and not main._photo_cache_building
    assert main._photo_cache is main._photo_id_aliases is main._face_to_photo_cache is None
    assert main.get_photo_metadata("inbox_a")["date_taken"] == "1911"
    assert len(calls) == 3
