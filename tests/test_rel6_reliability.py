"""Synthetic operator, startup and mirror-import controls for decision 8."""

import json
import sys
from contextlib import closing
from datetime import datetime, timezone

import pytest
from starlette.testclient import TestClient

from app import main, supabase_data as db
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry
from scripts import backup_to_r2 as daily, init_railway_volume as startup, local_backup_history as history
from tests.acceptance.reliability_round2 import Bucket, GOOD, NEW, fill
from tests.test_rel4_pairs import CAPTURE, CLOCK, LATER, PHOTO, client, put  # noqa: F401


OLD = "2000-01-01"


@pytest.fixture
def store(tmp_path, monkeypatch):
    bucket = Bucket().seed(GOOD, OLD)
    fill(tmp_path, NEW)
    monkeypatch.setattr(daily, "get_bucket_name", lambda: "synthetic")
    monkeypatch.setattr(daily, "get_r2_client", lambda: bucket)
    return bucket


def run_daily(monkeypatch, root, *flags):
    monkeypatch.setattr(sys, "argv", ["daily", "--data-dir", str(root), *flags])
    daily.main()


@pytest.mark.parametrize("mode", [None, "--dry-run", "--upload-only", "--prune"])
def test_daily_modes(store, tmp_path, monkeypatch, capsys, mode):
    old = store.files.copy()
    if mode is None:
        with pytest.raises(SystemExit) as stopped:
            run_daily(monkeypatch, tmp_path)
        assert stopped.value.code == 2
    else:
        run_daily(monkeypatch, tmp_path, mode)
    ops = [op for op, _ in store.events]
    if mode in (None, "--dry-run"):
        assert not ops and store.files == old
        return
    assert ops == ["put"] * 5 + ["get"] * 5 + (["delete"] * 5 if mode == "--prune" else [])
    assert (old.items() <= store.files.items()) == (mode != "--prune")
    assert "manifest_sha256" in capsys.readouterr().out
    with pytest.raises(ValueError, match="new complete"):
        daily._verify_upload(store, "synthetic")


@pytest.mark.parametrize("failure", ["put", "short", "alter", "duplicate", "version", "missing", "receipt"])
def test_daily_failure_preserves_history(store, tmp_path, monkeypatch, failure):
    if failure == "duplicate":
        store.seed(GOOD, datetime.now(timezone.utc).date().isoformat())
    elif failure == "version":
        (tmp_path / "photo_index.json").write_text('{"photos":{}}')
    elif failure == "missing":
        (tmp_path / "identities.json").unlink()
    elif failure == "put":
        store.put_fault = True
    elif failure == "receipt":

        def broken(_):
            raise OSError("no output")

        monkeypatch.setattr(daily.volume, "print_verified_receipt", broken)
    else:
        store.get_fault = failure
    before = store.files.copy()
    with pytest.raises(SystemExit):
        run_daily(monkeypatch, tmp_path, "--prune")
    assert before.items() <= store.files.items()
    assert all(op != "delete" for op, _ in store.events)
    if failure in ("version", "missing", "duplicate"):
        assert not store.events


def test_local_copy_failure_and_collision_preserve_history(tmp_path, monkeypatch, caplog):
    old = tmp_path / "auto_backups" / "20000101_000000"
    fill(old, GOOD)
    fill(tmp_path, NEW)
    before = {p: p.read_bytes() for p in old.iterdir()}
    with pytest.raises(FileExistsError):
        history.save_local_copy(tmp_path / "identities.json", old / "identities.json")

    def fail(*args):
        raise OSError("full")

    monkeypatch.setattr(startup.shutil, "copy2", fail)
    assert startup._auto_backup_volume(tmp_path) is None
    assert before == {p: p.read_bytes() for p in old.iterdir()}
    assert f"5 files, {sum(map(len, GOOD.values()))} bytes" in caplog.text


def test_cli_preview_and_execute_only_numbered_backups(tmp_path, monkeypatch):
    base = ["history", "--data-dir", str(tmp_path), "--group", "bak", "--keep", "1"]
    files = [tmp_path / f"photo_index.json.bak.{i}" for i in range(3)]
    for path in files:
        path.write_bytes(b"old")
    files.sort(key=lambda p: (p.stat().st_mtime_ns, p.name))
    linked = tmp_path / "photo_index.json.bak.4"
    linked.symlink_to(files[-1])
    monkeypatch.setattr(sys, "argv", base)
    history.main()
    assert all(p.exists() for p in files)
    with pytest.raises(ValueError):
        history.prune_local(tmp_path, "bak", 0, execute=True)
    monkeypatch.setattr(sys, "argv", base + ["--execute"])
    history.main()
    assert linked.is_symlink() and files[-1].exists()
    assert not any(p.exists() for p in files[:-1])


def test_sync_push_preserves_all_previous_copies(client, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(main, "SYNC_API_TOKEN", "synthetic")
    old = [tmp_path / f"photo_index.json.bak.{i}" for i in range(6)]
    for path in old:
        path.write_bytes(b"retained")
    (tmp_path / "photo_index.json").write_bytes(GOOD["photo_index.json"])
    with closing(TestClient(main.app)) as http:
        response = http.post(
            "/api/sync/push",
            headers={"Authorization": "Bearer synthetic"},
            json={"photo_index": json.loads(NEW["photo_index.json"])},
        )
    assert response.status_code == 200 and all(p.read_bytes() == b"retained" for p in old)
    assert len(list(tmp_path.glob("photo_index.json.bak.*"))) == 7
    assert "Local backup history retained" in caplog.text


@pytest.mark.parametrize("strict", [True, False])
def test_legacy_capture_with_scan_guarded_before_first_batch(client, strict):
    client.store.rows("photos")[0].update(LATER)
    put(client, CLOCK)
    rows = [{"photo_id": f"new{i}", "path": "new.jpg"} for i in range(101)] + [{**PHOTO, **CAPTURE}]
    if strict:
        with pytest.raises(db.PhotoImportConflict):
            db.shadow_write_photos_batch(rows, strict=True)
    else:
        assert db.shadow_write_photos_batch(rows) == 0
    assert len(client.store.rows("photos")) == 1
    assert PhotoRegistry.load_from_postgres().get_metadata("print") == {**LATER, **CLOCK}
    assert db.shadow_write_photos_batch([{**PHOTO, **LATER}], strict=strict) == 1


@pytest.mark.parametrize("conflict", [False, True])
def test_resync_reports_acknowledged_rows(client, tmp_path, monkeypatch, conflict):
    put(client, LATER)
    registry = PhotoRegistry()
    registry.register_photo(**PHOTO)
    registry.set_metadata("print", CAPTURE if conflict else LATER)
    registry.save(tmp_path / "photo_index.json")
    IdentityRegistry().save(tmp_path / "identities.json")
    monkeypatch.setattr(main, "_check_admin", lambda sess: None)
    with closing(TestClient(main.app)) as http:
        body = http.post("/api/sync/resync-supabase").json()
    assert body["status"] == ("conflict" if conflict else "ok")
    assert body["photos_synced"] == int(not conflict)
    assert db.load_photo_dates(client)["print"] == LATER


def test_missing_collection_is_filled_only_on_next_save(tmp_path):
    path = tmp_path / "index.json"
    path.write_bytes(GOOD["photo_index.json"])
    registry = PhotoRegistry.load(path)
    assert registry.get_collection("1") == ""
    registry.save(path)
    assert PhotoRegistry.load(path).get_collection("1") == "Uncategorized"


@pytest.mark.parametrize("name", ["identities.json", "photo_index.json"])
@pytest.mark.parametrize("version", [None, True, 2, "1"])
def test_invalid_registry_blocks_explicit_daily_prune(store, tmp_path, monkeypatch, name, version):
    doc = json.loads(NEW[name])
    if version is None:
        del doc["schema_version"]
    else:
        doc["schema_version"] = version
    (tmp_path / name).write_text(json.dumps(doc))
    before = store.files.copy()
    with pytest.raises(SystemExit):
        run_daily(monkeypatch, tmp_path, "--prune")
    assert not store.events and store.files == before


def test_bare_listing_skew_preserves_entire_prior_cohort(store, tmp_path, monkeypatch):
    from scripts import backup_volume_to_r2 as volume

    for i in range(5):
        store.seed(GOOD, f"2001-01-01T12000{i}000000Z-123456789abc")
    prior = {k: v for k, v in store.files.items() if k.startswith("volume-backups/")}
    monkeypatch.setattr(volume, "can_write_r2", lambda: True)
    monkeypatch.setattr(volume, "_get_r2_client", lambda: store)
    result = volume.run_backup(False, tmp_path)
    assert not result["errors"] and result["manifest_sha256"]
    assert prior.items() <= store.files.items()
