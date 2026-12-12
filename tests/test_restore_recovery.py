"""Offline restore regressions using synthetic bytes and temporary volumes only."""

import hashlib
import json
import os
import sys
from io import BytesIO
from pathlib import Path

import pytest

from scripts import backup_volume_to_r2 as backup
from scripts import restore_from_r2 as restore

DAY = "2026-12-10"
GENERATION = DAY + "T154512345678Z-012345abcdef"
FIRST, SECOND = "date_labels.json", "photo_locations.json"
OLD = {FIRST: b'{"labels":[{"v":0}]}', SECOND: b'{"locations":{"test":{"v":1}}}'}
NEW = {FIRST: b'{"labels":[{"v":2}]}', SECOND: b'{"locations":{"test":{"v":3}}}'}


class Snapshot:
    """Independent manifest, including for deliberately malformed uploads."""

    def __init__(self, files=NEW, *, generation=DAY, legacy=False):
        self.prefix = ("volume-backups/" if "T" in generation else "backups/") + generation + "/"
        self.objects = {self.prefix + name: data for name, data in files.items()}
        entries = {
            name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in files.items()
        }
        manifest = json.dumps({"date": generation, "files": entries}, sort_keys=True, separators=(",", ":"))
        self.metadata = {} if legacy else {"volume-manifest-v1": manifest}
        self.reads = []

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, Prefix, **kwargs):
        assert Prefix == self.prefix
        for key, value in self.objects.items():
            yield {"Contents": [{"Key": key, "Size": len(value)}]}

    def get_object(self, Key, **kwargs):
        self.reads.append(Key)
        content = self.objects[Key]
        return {"Body": BytesIO(content), "ContentLength": len(content), "Metadata": self.metadata}


@pytest.fixture
def volume(tmp_path):
    root = tmp_path / "volume"
    root.mkdir()
    for name, data in OLD.items():
        (root / name).write_bytes(data)
    (root / FIRST).chmod(0o600)
    return root


def contents(root):
    return {path.name: path.read_bytes() for path in root.iterdir()}


def receipts(root):
    directory = root.parent / f".{root.name}.restore-receipts"
    return [json.loads(p.read_bytes()) for p in directory.glob("*.json")]


def cli(monkeypatch, root, store, *flags):
    monkeypatch.setattr(restore, "get_bucket_name", lambda: "offline")
    monkeypatch.setattr(restore, "get_r2_client", lambda: store)
    monkeypatch.setattr(restore, "list_backup_dates", lambda *_: [DAY, GENERATION])
    monkeypatch.setattr(sys, "argv", ["restore", "--data-dir", str(root), "--yes", *flags])


@pytest.mark.parametrize("generation", [DAY, GENERATION])
def test_cli_selects_exact_generation(monkeypatch, volume, generation, capsys):
    assert restore.valid_generation is backup.valid_generation
    assert restore.list_backup_dates is backup.list_backup_dates
    expected = dict(NEW)
    if generation == GENERATION:
        import numpy as np

        stream = BytesIO()
        np.save(stream, np.array([[1, 2]], dtype=np.float32), allow_pickle=False)
        expected.update({
            "photo_index.json": b'{"schema_version":1,"face_to_photo":{},"photos":{}}',
            "identities.json": b'{"schema_version":1,"history":[],"identities":{}}',
            "embeddings.npy": stream.getvalue(),
        })
    store = Snapshot(expected, generation=generation)
    cli(monkeypatch, volume, store, "--date", generation)
    restore.main()
    report = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert report["date"] == generation and report["restored_verified"] == (2 if generation == DAY else 5)
    assert store.reads == list(store.objects)
    assert contents(volume) == expected and (volume / FIRST).stat().st_mode & 0o777 == 0o600
    assert not receipts(volume)


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize(
    "name, data",
    [(SECOND, b""), (SECOND, b"  "), (SECOND, b"{"), (SECOND, b"NaN"), (SECOND, b"\xff"), ("embeddings.npy", b"")],
)
def test_invalid_content_even_with_matching_digest(volume, monkeypatch, legacy, name, data):
    store = Snapshot({**NEW, name: data}, legacy=legacy)
    report = restore.RestoreReport(DAY)

    def no_publication(*args):
        pytest.fail("invalid content reached publication")

    monkeypatch.setattr(Path, "replace", no_publication)
    restore._restore_snapshot(store, "offline", report, volume, allow_unverified=legacy)
    assert report.status == "failed" and report.restored_verified == report.restored_unverified == 0
    assert contents(volume) == OLD
    if legacy:
        receipt, = receipts(volume)
        assert receipt["status"] == "failed" and receipt["allow_unverified"] and receipt["error"]


@pytest.mark.parametrize("error", [KeyboardInterrupt, OSError])
@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("after_rename", [False, True])
def test_interrupted_publish_rolls_back_every_member(monkeypatch, volume, error, legacy, after_rename):
    # The published set includes an overwrite and an addition.
    (volume / SECOND).unlink()
    (volume / "other").write_bytes(b"untouched")
    before = contents(volume)
    store = Snapshot(legacy=legacy)
    report = restore.RestoreReport(DAY)
    replace = Path.replace

    def interrupt(path, target):
        if target == volume / SECOND:
            assert (volume / FIRST).read_bytes() == NEW[FIRST]
            if after_rename:
                replace(path, target)
            raise error("injected interruption")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", interrupt)
    with pytest.raises(KeyboardInterrupt if error is KeyboardInterrupt else RuntimeError):
        restore._restore_snapshot(store, "offline", report, volume, allow_unverified=legacy)
    assert contents(volume) == before and (volume / FIRST).stat().st_mode & 0o777 == 0o600
    assert report.status == "rolled_back" and report.restored_verified == report.restored_unverified == 0
    assert report.verification == ("unverified" if legacy else "verified")
    if legacy:
        receipt, = receipts(volume)
        assert receipt["status"] == "rolled_back" and receipt["error"] == error.__name__
        assert receipt["restored_verified"] == receipt["restored_unverified"] == 0


def leave_interrupted_rollback(monkeypatch, volume):
    # Fail after the second publish and again after just one undo. The next
    # invocation has only the durable journal and the files left on disk.
    replace = os.replace
    publications = 0

    def interrupt(src, dst, *args, **kwargs):
        nonlocal publications
        result = replace(src, dst, *args, **kwargs)
        if Path(dst).parent == volume and Path(dst).name in NEW:
            publications += 1
            if publications in (2, 3):
                raise OSError("interrupted after rename")
        return result

    report = restore.RestoreReport(DAY)
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        with pytest.raises(RuntimeError, match="recovery required"):
            restore._restore_snapshot(Snapshot(legacy=True), "offline", report, volume, allow_unverified=True)
    assert publications == 3 and report.status == "recovery_required"
    assert sum((volume / name).read_bytes() == value for name, value in OLD.items()) == 1
    receipt, = receipts(volume)
    assert receipt["status"] == "recovery_required" and receipt["error"] == "OSError"
    return receipt["attempt"]


def test_offline_recovery_is_repeatable_after_interrupted_rollback(monkeypatch, volume, capsys):
    attempt = leave_interrupted_rollback(monkeypatch, volume)

    def no_provider():
        pytest.fail("local recovery must work without a provider")

    monkeypatch.setattr(restore, "get_bucket_name", no_provider)
    monkeypatch.setattr(restore, "get_r2_client", no_provider)
    monkeypatch.setattr(sys, "argv", ["restore", "--recover", "--yes", "--data-dir", str(volume)])
    restore.main()
    report = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert report["status"] == "rolled_back" and contents(volume) == OLD
    assert restore.recover_restore(volume) is None
    receipt, = receipts(volume)
    assert receipt["attempt"] == attempt and receipt["status"] == "rolled_back"
    assert receipt["verification"] == "unverified" and receipt["restored_unverified"] == 0


def test_next_restore_recovers_before_first_remote_read(monkeypatch, volume):
    leave_interrupted_rollback(monkeypatch, volume)
    store = Snapshot()
    observed = []

    def unavailable(_operation):
        observed.append({name: (volume / name).read_bytes() for name in OLD})
        raise OSError("unavailable")

    monkeypatch.setattr(store, "get_paginator", unavailable)
    assert restore.restore_backup(store, "offline", DAY, volume) == 0
    assert observed == [OLD] and contents(volume) == OLD


def test_recovery_never_clobbers_an_unrelated_edit(monkeypatch, volume):
    leave_interrupted_rollback(monkeypatch, volume)
    changed = next(volume / name for name in OLD if (volume / name).read_bytes() != OLD[name])
    changed.write_bytes(b"other writer")
    store = Snapshot()
    with pytest.raises(RuntimeError, match="recovery required"):
        restore.restore_backup(store, "offline", DAY, volume)
    assert not store.reads and changed.read_bytes() == b"other writer"
    changed.write_bytes(NEW[changed.name])
    assert restore.recover_restore(volume).status == "rolled_back"
    assert contents(volume) == OLD


def test_committed_restore_finishes_receipt_without_reverting(monkeypatch, volume):
    receipt_writer = restore._receipt

    def interrupted(root, journal):
        if journal.status == "complete":
            raise OSError("receipt unavailable")
        receipt_writer(root, journal)

    with monkeypatch.context() as patch:
        patch.setattr(restore, "_receipt", interrupted)
        with pytest.raises(RuntimeError, match="recovery required"):
            restore._restore_snapshot(
                Snapshot(legacy=True), "offline", restore.RestoreReport(DAY), volume, allow_unverified=True
            )
    assert all((volume / name).read_bytes() == content for name, content in NEW.items())
    assert restore.recover_restore(volume).status == "complete"
    receipt, = receipts(volume)
    assert receipt["status"] == "complete" and receipt["restored_unverified"] == 2
    assert contents(volume) == NEW


@pytest.mark.parametrize("legacy", [True, False])
def test_override_receipt_preserves_real_verification_and_earlier_error(monkeypatch, volume, legacy, capsys):
    store = Snapshot(legacy=legacy)
    cli(monkeypatch, volume, store, "--date", DAY, "--allow-unverified")

    def unavailable():
        raise OSError("private diagnostic")

    with monkeypatch.context() as patch:
        patch.setattr(restore, "get_r2_client", unavailable)
        with pytest.raises(SystemExit) as failure:
            restore.main()
        assert failure.value.code == 1 and contents(volume) == OLD
    failed, = receipts(volume)
    assert failed["error"] == "OSError" and failed["status"] == "failed"
    assert "private diagnostic" not in json.dumps(failed)
    capsys.readouterr()
    restore.main()
    output = capsys.readouterr()
    report = json.loads(output.out.splitlines()[-1])
    records = receipts(volume)
    assert len(records) == 2 and failed in records
    success = next(record for record in records if record["status"] == "complete")
    assert success["allow_unverified"] and success["attempt"] != failed["attempt"]
    assert all(success[k] == value for k, value in report.items())
    assert ("WARNING: UNVERIFIED" in output.err) is legacy
    assert success["verification"] == ("unverified" if legacy else "verified")
    assert success["restored_verified"] == (0 if legacy else 2)
    assert success["restored_unverified"] == (2 if legacy else 0)
    assert contents(volume) == NEW


@pytest.mark.parametrize("missing", [False, True])
def test_symlink_ancestor_refused_before_creating_anything(tmp_path, volume, missing):
    link = tmp_path / "redirect"
    link.symlink_to(tmp_path, target_is_directory=True)
    dest = link / ("absent" if missing else "volume")
    store = Snapshot()
    assert restore.restore_backup(store, "offline", DAY, dest) == 0
    assert not store.reads and not (tmp_path / "absent").exists() and contents(volume) == OLD


def test_unsafe_recovery_record_blocks_new_publication(monkeypatch, volume):
    leave_interrupted_rollback(monkeypatch, volume)
    marker = volume / ".restore-from-r2" / "journal.json"
    record = json.loads(marker.read_bytes())
    outside = volume.parent / "outside"
    outside.write_bytes(b"untouched")
    record["files"]["../outside"] = record["files"].pop(FIRST)
    marker.write_text(json.dumps(record))
    store = Snapshot()
    with pytest.raises(RuntimeError, match="recovery required"):
        restore.restore_backup(store, "offline", DAY, volume)
    assert not store.reads and marker.exists() and outside.read_bytes() == b"untouched"


def test_failed_commit_record_reverts_even_after_all_renames(monkeypatch, volume):
    store = restore._store
    report = restore.RestoreReport(DAY)
    published = []

    def fail_commit(path, record):
        if path.name == "journal.json" and record["status"] == "complete":
            published.append({name: (volume / name).read_bytes() for name in NEW})
            raise OSError("cannot record commit")
        store(path, record)

    monkeypatch.setattr(restore, "_store", fail_commit)
    with pytest.raises(RuntimeError, match="after 2 replacement"):
        restore._restore_snapshot(Snapshot(), "offline", report, volume, allow_unverified=False)
    assert published == [NEW] and contents(volume) == OLD
    assert report.status == "rolled_back" and report.restored_verified == 0


def test_changed_staged_bytes_are_never_published(monkeypatch, volume):
    replace = Path.replace

    def tamper(path, target):
        result = replace(path, target)
        if target == volume / FIRST:
            (path.parent / SECOND).write_bytes(b'{"v":9}')
        return result

    monkeypatch.setattr(Path, "replace", tamper)
    with pytest.raises(RuntimeError, match="after 1 replacement"):
        restore.restore_backup(Snapshot(), "offline", DAY, volume)
    assert contents(volume) == OLD
