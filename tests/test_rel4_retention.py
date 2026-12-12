"""Synthetic, paginated backup transports only."""

import json
import sys
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from core import storage
from scripts import backup_volume_to_r2 as backup
from scripts import init_railway_volume as startup
from tests.test_rel3_valid import _snapshot
from tests.test_volume_generations import Bucket


NOW = datetime(2031, 4, 25, 12, tzinfo=timezone.utc)
OLD = "2031-03-01"
OTHER = OLD + "T120000000000Z-123456789abc"


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return NOW.astimezone(tz)


class Ahead(Clock):
    @classmethod
    def now(cls, tz):
        return super().now(tz) + timedelta(days=12)


@pytest.fixture
def store(tmp_path, monkeypatch):
    source = tmp_path.resolve()
    for name, data in _snapshot().items():
        (source / name).write_bytes(data)
    bucket = Bucket()
    monkeypatch.setattr(backup, "datetime", Clock)
    monkeypatch.setattr(backup, "DATA_DIR", source)
    monkeypatch.setattr(backup, "R2_BUCKET_NAME", "synthetic")
    monkeypatch.setattr(backup, "_get_r2_client", lambda: bucket)
    monkeypatch.setattr(backup, "can_write_r2", lambda: True)
    return bucket


@pytest.mark.parametrize("late", ["recent", "boundary", "missing", "naive", "invalid"])
def test_storage_age_required_for_every_page(store, monkeypatch, late):
    monkeypatch.setattr(backup, "datetime", Ahead)
    # The legacy day's name is recent in storage time, expired by the writer's clock.
    recent_day = (NOW - timedelta(days=2)).date().isoformat()
    for gen in (OLD, OTHER, recent_day):
        store.seed(gen)
    listing = store.list_objects_v2
    last = max(key for key in store.data if OTHER in key)
    cutoff = NOW - timedelta(days=backup.RETENTION_DAYS)

    def timed(**kwargs):
        page = listing(**kwargs)
        for obj in page.get("Contents", []):
            key = obj["Key"]
            obj["LastModified"] = cutoff - timedelta(seconds=1) if key in original else NOW
            if key == last:
                if late == "missing":
                    del obj["LastModified"]
                else:
                    obj["LastModified"] = {
                        "recent": NOW,
                        "boundary": cutoff,
                        "naive": cutoff.replace(tzinfo=None),
                        "invalid": "unknown",
                    }[late]
        return page

    original = dict(store.data)
    monkeypatch.setattr(store, "list_objects_v2", timed)
    result = backup.run_backup(False)
    assert not result["errors"] and result["pruned"] == 1
    assert set(store.deletes[0]) == {backup.get_backup_key(OLD, name) for name in backup.BACKUP_FILES}
    assert sum(op == "get" for op, _ in store.events) == len(backup.BACKUP_FILES)


def test_service_without_replacement_times_cannot_expire_history(store, monkeypatch):
    store.seed(OLD)
    listing = store.list_objects_v2

    def untimed(**kwargs):
        return {**listing(**kwargs), "ResponseMetadata": {"HTTPStatusCode": 200}}

    monkeypatch.setattr(store, "list_objects_v2", untimed)
    result = backup.run_backup(False)
    assert result["manifest_sha256"] and not result["errors"]
    assert result["pruned"] == 0 and not store.deletes


def test_overlapping_clockless_writers_preserve_both_snapshots(store, monkeypatch):
    listing = store.list_objects_v2
    nested = []

    def overlap(**kwargs):
        page = listing(**kwargs)
        if kwargs.get("Delimiter") and kwargs["Prefix"] == backup.VOLUME_BACKUP_PREFIX + "/":
            with monkeypatch.context() as inner:
                inner.setattr(store, "list_objects_v2", listing)
                inner.setattr(backup, "datetime", Ahead)
                nested.append(backup.run_backup(False))
        return page

    monkeypatch.setattr(store, "list_objects_v2", overlap)
    first = backup.run_backup(False)
    (second,) = nested
    assert first["generation"] != second["generation"] and not store.deletes
    for result in (first, second):
        assert not result["errors"] and result["manifest_sha256"]
        for name, expected in _snapshot().items():
            assert store.data[backup.get_backup_key(result["generation"], name)] == expected


def test_dry_run_has_no_receipt_and_only_lists(store, monkeypatch, capsys):
    store.seed(OLD)
    monkeypatch.setattr(sys, "argv", ["backup"])
    backup.main()
    out = capsys.readouterr().out
    assert "manifest_sha256" not in out and "Would prune" in out
    assert {op for op, _ in store.events} == {"list"}


@pytest.mark.parametrize("entry", ["cli", "startup"])
@pytest.mark.parametrize("fault", ["none", "last_get", "retention_list", "delete"])
def test_only_verified_receipt_survives_retention_errors(store, monkeypatch, capsys, caplog, entry, fault):
    store.seed(OLD)
    listing, read = store.list_objects_v2, store.get_object

    def fail(**kwargs):
        raise OSError("sensitive transport detail")

    def list_or_fail(**kwargs):
        return fail() if kwargs.get("Delimiter") else listing(**kwargs)

    def read_or_fail(**kwargs):
        return fail() if kwargs["Key"].endswith(backup.BACKUP_FILES[-1]) else read(**kwargs)

    if fault == "delete":
        monkeypatch.setattr(store, "delete_objects", fail)
    elif fault == "retention_list":
        monkeypatch.setattr(store, "list_objects_v2", list_or_fail)
    elif fault == "last_get":
        monkeypatch.setattr(store, "get_object", read_or_fail)

    if entry == "startup":
        monkeypatch.setattr(storage, "can_write_r2", lambda: True)
        monkeypatch.setattr(startup, "VOLUME_DATA_DIR", backup.DATA_DIR)
        startup._run_r2_backup()
    else:
        monkeypatch.setattr(sys, "argv", ["backup", "--execute"])
        if fault == "none":
            backup.main()
        else:
            with pytest.raises(SystemExit) as stopped:
                backup.main()
            assert stopped.value.code == 1

    out, err = capsys.readouterr()
    assert "sensitive transport detail" not in out + err + caplog.text
    assert not any(key in out for key in store.data)
    if fault == "last_get":
        assert "manifest_sha256" not in out and not store.deletes
    else:
        manifest = next(iter(store.metadata.values()))[backup.MANIFEST_KEY]
        expected = {
            "generation": json.loads(manifest)["date"],
            "manifest_sha256": sha256(manifest.encode()).hexdigest(),
        }
        assert json.loads(out.splitlines()[-1]) == expected
        assert out.count("manifest_sha256") == 1
