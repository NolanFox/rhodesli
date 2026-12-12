"""Synthetic controls for registry verification, retention and mirror imports."""

import json
from hashlib import sha256

import pytest

from app import main, supabase_data as db
from core import storage
from scripts import backup_volume_to_r2 as backup, init_railway_volume as startup, restore_from_r2 as restore
from scripts.backup_validation import validate_member
from tests.test_rel3_restore import DAY, GENERATION, Snapshot
from tests.test_rel3_valid import _snapshot
from tests.test_rel4_pairs import CAPTURE, CLOCK, LATER, PHOTO, client, put  # noqa: F401
from tests.test_rel4_retention import OLD, store  # noqa: F401
from tests.test_rel4_validate import _identities


@pytest.mark.parametrize("key", ["identity_id", "anchor_ids", "candidate_ids"])
def test_identity_reader_requires_fields(key):
    doc = _identities()
    validate_member("identities.json", json.dumps(doc).encode())
    del doc["identities"]["record"][key]
    with pytest.raises(ValueError):
        validate_member("identities.json", json.dumps(doc).encode())


@pytest.mark.parametrize("name", ["identities.json", "photo_index.json"])
@pytest.mark.parametrize("generation", [DAY, GENERATION])
def test_unversioned_input_cannot_replace_history_or_live_files(store, tmp_path, name, generation):
    store.seed(OLD)
    before = store.data.copy()
    files = _snapshot()
    payload = json.loads(files[name])
    del payload["schema_version"]
    files[name] = json.dumps(payload).encode()
    (backup.DATA_DIR / name).write_bytes(files[name])
    assert backup.run_backup(False)["errors"]
    assert not store.events and store.data == before

    snapshot = Snapshot(generation, files)
    digest = sha256(snapshot.metadata[name][backup.MANIFEST_KEY].encode()).hexdigest()
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / name).write_bytes(b"previous")
    assert restore.restore_backup(snapshot, "test", generation, dest, manifest_sha256=digest) == 0
    assert (dest / name).read_bytes() == b"previous"


def test_empty_daily_index_is_not_a_verified_registry(tmp_path):
    snapshot = Snapshot(DAY, {"photo_index.json": b"{}"})
    assert restore.restore_backup(snapshot, "test", DAY, tmp_path) == 0
    assert not (tmp_path / "photo_index.json").exists()


@pytest.mark.parametrize("mode", ["upper", "missing", "wrong"])
def test_report_only_claims_a_matched_pin(tmp_path, mode):
    snapshot = Snapshot(GENERATION, _snapshot())
    manifest = snapshot.metadata["photo_index.json"][backup.MANIFEST_KEY]
    digest = sha256(manifest.encode()).hexdigest()
    pin = {"upper": digest.upper(), "missing": None, "wrong": "0" * 64}[mode]
    report = restore.RestoreReport(GENERATION)
    restore._restore_snapshot(snapshot, "test", report, tmp_path, allow_unverified=False, manifest_sha256=pin)
    assert report.pinned is (mode == "upper")
    assert report.restored_verified == (0 if mode == "wrong" else 5)


def test_receipt_precedes_interrupt(store, monkeypatch, capsys):
    store.seed(OLD)

    def interrupt(**kwargs):
        receipt = json.loads(capsys.readouterr().out.splitlines()[-1])
        manifest = next(iter(store.metadata.values()))[backup.MANIFEST_KEY]
        assert receipt["manifest_sha256"] == sha256(manifest.encode()).hexdigest()
        raise KeyboardInterrupt

    monkeypatch.setattr(store, "delete_objects", interrupt)
    with pytest.raises(KeyboardInterrupt):
        backup.run_backup(False)


@pytest.mark.parametrize("fail", [False, True])
def test_startup_never_enters_retention(store, monkeypatch, capsys, fail):
    store.seed(OLD)
    before = store.data.copy()
    monkeypatch.setattr(storage, "can_write_r2", lambda: True)
    monkeypatch.setattr(startup, "VOLUME_DATA_DIR", backup.DATA_DIR)
    monkeypatch.setattr(backup, "prune_old_backups", lambda *a, **kw: pytest.fail("startup retention"))
    if fail:
        monkeypatch.setattr(store, "get_object", lambda **kw: {})
    startup._run_r2_backup()
    assert before.items() <= store.data.items() and not store.deletes
    assert ("manifest_sha256" in capsys.readouterr().out) is not fail


def test_bare_listing_retains_latest_prior_generation(store):
    prior = OLD + "T120000000000Z-abcdef012345"
    store.seed(prior)
    before = store.data.copy()
    receipt = backup.run_backup(False)
    assert receipt["manifest_sha256"] and not receipt["errors"]
    assert before.items() <= store.data.items() and not store.deletes


@pytest.mark.parametrize("bad", [None, {"_photo_date": []}])
def test_malformed_row_stays_isolated_across_saves(client, caplog, bad):
    put(client, CAPTURE)
    client.store.rows("photos").append({**PHOTO, "photo_id": "broken", "path": "b.jpg"})
    client.store.rows("date_labels").append({"photo_id": "broken", "data": bad})
    registry = main.load_photo_registry()
    for invalid in ([], "", "  "):
        assert not registry.set_metadata("print", {"collection": invalid})
    for title in ("One", "Two"):
        assert registry.set_metadata("print", {"collection": title})
        main.save_photo_registry(registry)
        assert client.store.rows("photos")[0]["collection"] == title
        assert db.load_photo_dates(client)["print"] == CAPTURE
    assert "broken" in caplog.text
    assert registry.set_metadata("broken", LATER)
    with pytest.raises(ValueError, match="broken"):
        main.save_photo_registry(registry)
    assert client.store.rows("date_labels")[1]["data"] == bad


def test_mirror_may_add_clock_but_cannot_replay_review(client):
    put(client, LATER)
    assert db.shadow_write_photos_batch([{**PHOTO, **LATER, **CLOCK}], strict=True) == 1
    stale = [{**PHOTO, **CAPTURE, "collection": "Stale"}]
    with pytest.raises(ConnectionError, match="documented"):
        db.shadow_write_photos_batch(stale, strict=True)
    assert db.shadow_write_photos_batch(stale) == 0
    assert db.load_photo_dates(client)["print"] == {**LATER, **CLOCK}
    assert client.store.rows("photos")[0]["collection"] == PHOTO["collection"]
