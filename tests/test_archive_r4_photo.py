"""Offline photo persistence regressions. All rows and files are synthetic."""

from copy import deepcopy
import json

import pytest

from app import archive_scope, main, supabase_data
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_registry import PhotoRegistry


TEXT = {
    "caption": "A caption — α",
    "back_transcription": "One line\nAnother line",
    "back_image": "reverse.jpg",
    "date_taken": "circa 1920",
    "date_taken_source": "human",
    "location": "Gallery",
    "occasion": "Opening",
    "donor": "Test collection",
    "notes": "Synthetic note",
}
BASE_COLUMNS = {
    "photo_id", "path", "collection", "source", "source_url", "face_count",
    "back_image", "back_transcription", "width", "height", "upload_date",
    "uploaded_by", "job_id", "created_at", "updated_at",
}
PROPOSED = {"caption", "date_taken", "date_taken_source", "location", "occasion", "donor", "notes"}


@pytest.fixture
def db(monkeypatch, tmp_path):
    client = FixtureClient(tmp_path)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: client)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    for name in ("_photo_registry_cache", "_photo_cache", "_photo_id_aliases"):
        monkeypatch.setattr(main, name, None)
    client.store.rows("photos").extend(
        dict(photo_id=key, path=f"{key}.jpg", collection="Initial", source="Old", source_url="", face_count=0)
        for key in ("shared", "other")
    )
    return client


def cold():
    registry = PhotoRegistry.load_from_postgres()
    assert registry is not None
    return registry


def save(registry, *keys):
    main.save_photo_registry(registry, changed_ids=keys or ("shared",))


def test_schema_change_and_cold_roundtrip(db, tmp_path, monkeypatch):
    """Make the permissive fixture reject unknown columns before touching a row."""
    available = BASE_COLUMNS.copy()
    execute = FixtureQuery.execute

    def strict(query):
        if query._table == "photos":
            if query._op == "select":
                if query._columns != "*":
                    if {name.strip() for name in query._columns.split(",")} - available:
                        raise RuntimeError("unknown column")
            else:
                payload = query._payload
                for row in payload if isinstance(payload, list) else [payload]:
                    if row.keys() - available:
                        raise RuntimeError("unknown column")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", strict)
    old = main.load_photo_registry()
    before = deepcopy(db.store.rows("photos"))
    old.set_metadata("shared", {"caption": TEXT["caption"], "back_transcription": TEXT["back_transcription"]})
    with pytest.raises(RuntimeError, match="unknown column"):
        save(old)
    assert db.store.rows("photos") == before
    assert "caption" not in old.get_metadata("shared") and "back_transcription" not in old.get_metadata("shared")
    assert main._photo_registry_cache is None
    assert not (tmp_path / "photo_index.json").exists()

    # Existing edits still work on an older table. Failed text must not leak into a retry.
    old.set_source("shared", "Changed")
    save(old)
    assert db.store.rows("photos")[0] == {**before[0], "source": "Changed"}
    available.update(PROPOSED)
    fresh = cold()
    fresh.set_metadata("shared", TEXT)
    save(fresh)
    loaded = cold()
    assert loaded.get_metadata("shared") == TEXT
    assert loaded.get_source("shared") == "Changed"
    assert db.store.rows("photos")[1] == before[1]
    path = tmp_path / "copy.json"
    loaded.save(path)
    assert PhotoRegistry.load(path).get_metadata("shared") == TEXT


def test_first_registration_does_not_replay_defaults(db):
    first = PhotoRegistry()
    first.register_photo("new", "new.jpg")
    second = deepcopy(first)
    first.set_collection("new", "First edit")
    first.set_metadata("new", {"caption": TEXT["caption"]})
    save(first, "new")
    second.set_source("new", "Second edit")
    second.set_metadata("new", {"back_transcription": TEXT["back_transcription"]})
    save(second, "new")

    loaded = cold()
    assert loaded.get_collection("new") == "First edit"
    assert loaded.get_source("new") == "Second edit"
    assert loaded.get_metadata("new") == {key: TEXT[key] for key in ("caption", "back_transcription")}


def test_independent_snapshots_and_storage_interleaving(db, monkeypatch):
    shared, other = db.store.rows("photos")
    shared.update(caption="Old", back_transcription="Original", marker={"opaque": True})
    before_other = deepcopy(other)
    first, second = cold(), cold()
    first.set_collection("shared", "First edit")
    first.set_metadata("shared", {"caption": "First caption"})
    save(first)

    execute = FixtureQuery.execute
    writes = []

    def interleave(query):
        if query._op != "select":
            assert (query._table, query._op) == ("photos", "update")
            writes.append(deepcopy(query._payload))
            if len(writes) == 1:
                shared.update(path="moved.jpg", face_count=9, source_url="newer", back_transcription="Latest")
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    second.set_source("shared", "Second edit")
    save(second)
    # A later edit using the same registry must not replay its earlier save.
    shared["source"] = "External edit"
    second.set_metadata("shared", {"back_transcription": "Replacement"})
    save(second)
    assert writes == [{"source": "Second edit"}, {"back_transcription": "Replacement"}]
    assert shared == dict(
        photo_id="shared", path="moved.jpg", face_count=9, collection="First edit", source="External edit",
        source_url="newer", caption="First caption", back_transcription="Replacement", marker={"opaque": True},
    )
    assert other == before_other
    assert "marker" not in cold().get_metadata("shared")


def test_scoped_bulk_and_unselected_pending_edit(db):
    registry = cold()
    registry.set_source_url("other", "new")
    registry.set_source("shared", "")
    save(registry)
    assert db.store.rows("photos")[1]["source_url"] == ""
    registry.set_collection("shared", "Edited")
    registry.set_collection("other", "Edited")
    save(registry, "other", "shared", "shared")
    one, two = db.store.rows("photos")
    assert one["collection"] == two["collection"] == "Edited"
    assert one["source"] == "" and two["source"] == "Old"
    assert one["source_url"] == "" and two["source_url"] == "new"


def test_invalid_batch_cannot_leak_into_next_edit(db):
    registry = cold()
    registry.set_metadata("shared", {"caption": "rejected"})
    with pytest.raises(ValueError):
        save(registry, "missing", "shared")
    assert "caption" not in registry.get_metadata("shared")
    registry.set_source("shared", "Accepted")
    save(registry)
    assert db.store.rows("photos")[0]["source"] == "Accepted"
    assert "caption" not in db.store.rows("photos")[0]


def test_missing_row_cannot_be_resurrected(db):
    registry = cold()
    db.store.rows("photos").pop(0)
    registry.set_source("shared", "stale")
    with pytest.raises(RuntimeError):
        save(registry)
    assert [row["photo_id"] for row in db.store.rows("photos")] == ["other"]
    assert registry.get_source("shared") == "Old"


@pytest.mark.parametrize("new", [False, True])
@pytest.mark.parametrize("receipt", [[], {"status": "ok"}, [{"photo_id": "shared", "path": "shared.jpg"}]])
def test_missing_write_confirmation_fails_closed(db, monkeypatch, tmp_path, new, receipt):
    from starlette.exceptions import HTTPException

    registry = PhotoRegistry() if new else cold()
    if new:
        db.store.rows("photos").pop(0)
        registry.register_photo("shared", "shared.jpg")
    before = deepcopy(registry._photos)
    registry.set_metadata("shared", {"caption": "unsaved"})
    monkeypatch.setattr(archive_scope, "current_scope", lambda: object())
    monkeypatch.setattr(FixtureQuery, "execute", lambda self: FixtureResult(receipt))
    with pytest.raises(HTTPException) as error:
        save(registry)
    assert error.value.status_code == 503
    assert registry._photos == before
    assert not (tmp_path / "photo_index.json").exists()


def test_json_refresh_preserves_same_row_extensions_and_maps(db, tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    index = tmp_path / "photo_index.json"
    registry = PhotoRegistry()
    for key in ("shared", "other"):
        registry.register_photo(key, key + ".jpg", collection="Initial")
    registry.set_metadata("shared", {"caption": "Old", "notes": "Old note"})
    registry.save(index)
    first, second = PhotoRegistry.load(index), PhotoRegistry.load(index)
    first.set_collection("shared", "First edit")
    save(first)
    expected = json.loads(index.read_text())
    expected["marker"] = {"version": 3}
    expected["photos"]["other"]["source"] = "Outside selection"
    row = expected["photos"]["shared"]
    row.update(notes="Fresh", path="moved.jpg", marker=["untouched"], face_ids=["link"], face_count=1)
    expected["face_to_photo"]["link"] = "shared"
    index.write_text(json.dumps(expected))

    edit = {"caption": TEXT["caption"], "back_transcription": TEXT["back_transcription"]}
    second.set_metadata("shared", edit)
    save(second)
    row.update(edit)
    assert json.loads(index.read_text()) == expected
    loaded = PhotoRegistry.load(index)
    assert loaded.get_collection("shared") == "First edit"
    assert {k: loaded.get_metadata("shared")[k] for k in edit} == edit
    assert loaded.get_metadata("shared")["notes"] == "Fresh"


def test_equal_timestamp_write_conflict_cannot_overwrite_the_same_field(db, monkeypatch):
    registry = cold()
    registry.set_source("shared", "My pending change")
    execute = FixtureQuery.execute

    def concurrent(query):
        if query._table == "photos" and query._op == "update":
            db.store.rows("photos")[0]["source"] = "Concurrent change"
        return execute(query)

    monkeypatch.setattr(FixtureQuery, "execute", concurrent)
    with pytest.raises(RuntimeError):
        save(registry)
    assert db.store.rows("photos")[0]["source"] == "Concurrent change"
