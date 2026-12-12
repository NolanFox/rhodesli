"""Offline checks of the startup uploader and the actual restore path."""

import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path

import pytest

from scripts import backup_volume_to_r2 as backup
from scripts import restore_from_r2 as restore


class MemoryBucket:
    def __init__(self):
        self.data = {}
        self.metadata = {}
        self.reads = []

    def put_object(self, Key, Body, **kwargs):
        self.data[Key] = Body
        self.metadata[Key] = kwargs.get("Metadata", {}).copy()

    def list_objects_v2(self, Prefix, Delimiter=None, **kwargs):
        keys = [k for k in self.data if k.startswith(Prefix)]
        if Delimiter:
            prefixes = sorted({key.rsplit("/", 1)[0] + "/" for key in keys})
            return {"CommonPrefixes": [{"Prefix": prefix} for prefix in prefixes]}
        return {"Contents": [{"Key": k, "Size": len(self.data[k])} for k in keys]}

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, **kwargs):
        # One key per page. Even a key outside the requested prefix must be safe.
        for key, data in self.data.items():
            yield {"Contents": [{"Key": key, "Size": len(data)}]}

    def get_object(self, Key, **kwargs):
        self.reads.append(Key)
        data = self.data[Key]
        return {"Body": BytesIO(data), "ContentLength": len(data), "Metadata": self.metadata.get(Key, {})}


@pytest.fixture
def bucket(monkeypatch):
    store = MemoryBucket()
    monkeypatch.setattr(backup, "can_write_r2", lambda: True)
    monkeypatch.setattr(backup, "_get_r2_client", lambda: store)
    monkeypatch.setattr(backup, "R2_BUCKET_NAME", "synthetic")
    return store


@pytest.fixture
def snapshot(bucket, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    import numpy as np

    binary = BytesIO()
    np.save(binary, np.array([[1, 2]], dtype=np.float32), allow_pickle=False)
    files = {
        "identities.json": b'{"schema_version":1,"history":[],"identities":{"fixture":{"identity_id":"fixture","anchor_ids":[],"candidate_ids":[]}}}',
        "photo_index.json": b'{"schema_version":1,"face_to_photo":{},"photos":{"fixture":{"path":"print.jpg","face_ids":[]}}}',
        "embeddings.npy": binary.getvalue(),
        "date_labels.json": b'{"labels":[{"id":"fixture"}]}',
        "photo_locations.json": b'{"locations":{"fixture":{}}}',
    }
    for name, data in files.items():
        (source / name).write_bytes(data)
    (source / "annotations.json").write_bytes(b"[]")
    status = backup.run_backup(dry_run=False, data_dir=source)
    assert status["uploaded"] == len(files) and not status["errors"]
    day = next(iter(bucket.data)).split("/")[1]
    assert set(bucket.data) == {f"volume-backups/{day}/{name}" for name in files}
    bucket.reads.clear()  # Verification reads precede the restore under test.
    return day, files


def test_startup_snapshot_round_trip(bucket, snapshot, tmp_path):
    day, files = snapshot
    entries = {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in files.items()}
    for metadata in bucket.metadata.values():
        assert json.loads(metadata["volume-manifest-v1"]) == {"date": day, "files": entries}

    dest = tmp_path / "new" / "destination"
    assert restore.restore_backup(bucket, "synthetic", day, dest) == len(files)
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == files


def test_only_files_present_at_backup_are_required(bucket, tmp_path):
    (tmp_path / "photo_index.json").write_bytes(b"{}")
    assert backup.run_backup(False, tmp_path)["uploaded"] == 0
    assert not bucket.data
    # Historical daily backups could legitimately have a smaller manifest.
    day = "2026-01-02"
    key = "backups/" + day + "/photo_index.json"
    index = b'{"schema_version":1,"photos":{},"face_to_photo":{}}'
    bucket.data[key] = index
    entries = {"photo_index.json": {"size": len(index), "sha256": hashlib.sha256(index).hexdigest()}}
    bucket.metadata[key] = {"volume-manifest-v1": json.dumps({"date": day, "files": entries}, sort_keys=True, separators=(",", ":"))}
    dest = tmp_path / "restored"
    assert restore.restore_backup(bucket, "synthetic", day, dest) == 1
    assert (dest / "photo_index.json").read_bytes() == index


@pytest.mark.parametrize(
    "fault",
    ["truncated", "altered", "binary", "missing", "legacy", "mixed", "malformed", "short_read", "read_error"],
)
def test_rejected_snapshot_preserves_every_destination(bucket, snapshot, tmp_path, monkeypatch, fault):
    day, files = snapshot
    dest = tmp_path / "existing"
    dest.mkdir()
    previous = {name: f"previous {name}".encode() for name in files}
    for name, data in previous.items():
        (dest / name).write_bytes(data)

    # Put the fault on the last page to catch premature destination writes.
    key = next(reversed(bucket.data))
    if fault == "truncated":
        # LIST and GET both describe the new, shorter length.
        bucket.data[key] = b"{"
    elif fault == "altered":
        original = bucket.data[key]
        bucket.data[key] = original.replace(b"fixture", b"Fixture")
        assert original != bucket.data[key] and len(original) == len(bucket.data[key])
    elif fault == "binary":
        bucket.data[f"volume-backups/{day}/embeddings.npy"] = b"\x00\xff\x01\x03"
    elif fault == "missing":
        del bucket.data[key]
    elif fault == "legacy":
        bucket.metadata.clear()
    elif fault == "mixed":
        bucket.metadata[key]["volume-manifest-v1"] = "{}"
    elif fault == "malformed":
        for metadata in bucket.metadata.values():
            metadata["volume-manifest-v1"] = "{}"
    else:
        get_object = bucket.get_object

        def interrupted_get(**kwargs):
            response = get_object(**kwargs)
            if kwargs["Key"] == key:
                if fault == "read_error":
                    raise OSError("interrupted download")
                response["Body"] = BytesIO(bucket.data[key][:-1])
            return response

        monkeypatch.setattr(bucket, "get_object", interrupted_get)

    assert restore.restore_backup(bucket, "synthetic", day, dest) == 0
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == previous


def test_exact_keys_only_even_when_basename_is_allowed(bucket, snapshot, tmp_path):
    day, files = snapshot
    allowed = set(bucket.data)
    prefix = f"volume-backups/{day}/"
    for suffix in ("../identities.json", "nested/photo_index.json", "/embeddings.npy", "annotations.json", "..\\x"):
        bucket.data[prefix + suffix] = b"untrusted"
    bucket.data["backups/other/date_labels.json"] = b"untrusted"

    dest = tmp_path / "destination"
    assert restore.restore_backup(bucket, "synthetic", day, dest) == len(files)
    assert set(bucket.reads) == allowed
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == files


@pytest.mark.parametrize("day", ["../2026-03-07", "2026-03-07/..", "20260307", "2026-02-30"])
def test_invalid_date_cannot_select_remote_keys(bucket, snapshot, tmp_path, day):
    dest = tmp_path / "destination"
    assert restore.restore_backup(bucket, "synthetic", day, dest) == 0
    assert not bucket.reads and not dest.exists()


def test_symlink_cannot_redirect_restore(bucket, snapshot, tmp_path):
    day, files = snapshot
    target = tmp_path / "outside"
    target.write_bytes(b"keep")
    dest = tmp_path / "destination"
    dest.mkdir()
    link = dest / next(reversed(files))
    link.symlink_to(target)
    assert restore.restore_backup(bucket, "synthetic", day, dest) == 0
    assert list(dest.iterdir()) == [link] and link.is_symlink()
    assert target.read_bytes() == b"keep"


def test_yes_does_not_bypass_legacy_refusal(bucket, snapshot, tmp_path, monkeypatch, capsys):
    day, _ = snapshot
    bucket.metadata.clear()
    dest = tmp_path / "destination"
    monkeypatch.setattr(restore, "get_bucket_name", lambda: "synthetic")
    monkeypatch.setattr(restore, "get_r2_client", lambda: bucket)
    monkeypatch.setattr(restore, "list_backup_dates", lambda *_: [day])
    monkeypatch.setattr(sys, "argv", ["restore", "--date", day, "--yes", "--data-dir", str(dest)])
    with pytest.raises(SystemExit) as error:
        restore.main()
    assert error.value.code == 1
    assert "Unverified backup" in capsys.readouterr().out
    assert not dest.exists() or not list(dest.iterdir())


def test_late_replace_error_rolls_back_publication(bucket, snapshot, tmp_path, monkeypatch):
    day, files = snapshot
    first, second, *_ = files
    dest = tmp_path / "destination"
    dest.mkdir()
    (dest / first).write_bytes(b"old")
    (dest / first).chmod(0o600)
    (dest / second).write_bytes(b"keep")
    replace = Path.replace

    def interrupt(path, target):
        if target == dest / second:
            raise OSError("cannot replace")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", interrupt)
    with pytest.raises(RuntimeError, match="after 1 replacement"):
        restore.restore_backup(bucket, "synthetic", day, dest)
    assert (dest / first).read_bytes() == b"old"
    assert (dest / first).stat().st_mode & 0o777 == 0o600
    assert (dest / second).read_bytes() == b"keep"
    assert set(dest.iterdir()) == {dest / first, dest / second}


def _configure_cli(monkeypatch, bucket, day, dest, *flags):
    monkeypatch.setattr(restore, "get_bucket_name", lambda: "synthetic")
    monkeypatch.setattr(restore, "get_r2_client", lambda: bucket)
    monkeypatch.setattr(restore, "list_backup_dates", lambda *_: [day])
    monkeypatch.setattr(sys, "argv", ["restore", "--date", day, "--data-dir", str(dest), *flags])


def _daily_without_metadata(bucket, files):
    day = "2026-01-02"
    bucket.data = {f"backups/{day}/{name}": data for name, data in files.items()}
    bucket.metadata.clear()
    return day


@pytest.mark.parametrize("legacy", [True, False])
def test_override_reports_actual_verification(bucket, snapshot, tmp_path, monkeypatch, capsys, legacy):
    day, files = snapshot
    if legacy:
        day = _daily_without_metadata(bucket, files)
    dest = tmp_path / "destination"
    _configure_cli(monkeypatch, bucket, day, dest, "--yes", "--allow-unverified")
    restore.main()

    output = capsys.readouterr()
    assert ("WARNING: UNVERIFIED" in output.err) is legacy
    assert json.loads(output.out.splitlines()[-1]) == {
        "date": day,
        "status": "complete",
        "pinned": False,
        "verification": "unverified" if legacy else "verified",
        "restored_verified": 0 if legacy else len(files),
        "restored_unverified": len(files) if legacy else 0,
    }
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == files


def test_override_still_requires_confirmation(bucket, snapshot, tmp_path, monkeypatch):
    day, _ = snapshot
    bucket.metadata.clear()
    dest = tmp_path / "destination"
    _configure_cli(monkeypatch, bucket, day, dest, "--allow-unverified")
    monkeypatch.setattr("builtins.input", lambda _: "n")
    restore.main()
    assert not bucket.reads and not dest.exists()


def test_override_cannot_be_abbreviated(bucket, snapshot, tmp_path, monkeypatch):
    day, _ = snapshot
    bucket.metadata.clear()
    dest = tmp_path / "destination"
    _configure_cli(monkeypatch, bucket, day, dest, "--yes", "--allow")
    with pytest.raises(SystemExit) as error:
        restore.main()
    assert error.value.code == 2
    assert not bucket.reads and not dest.exists()


def _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys):
    day, files = snapshot
    dest = tmp_path / "destination"
    dest.mkdir()
    for name in files:
        (dest / name).write_bytes(b"keep")

    _configure_cli(monkeypatch, bucket, day, dest, "--yes", "--allow-unverified")
    with pytest.raises(SystemExit) as error:
        restore.main()
    assert error.value.code == 1
    report = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert report["status"] == "failed"
    assert report["restored_verified"] == report["restored_unverified"] == 0
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == dict.fromkeys(files, b"keep")


@pytest.mark.parametrize("legacy_index", [0, -1])
def test_override_rejects_mixed_sets_in_either_order(bucket, snapshot, tmp_path, monkeypatch, capsys, legacy_index):
    del bucket.metadata[list(bucket.data)[legacy_index]]
    _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize(
    "metadata",
    [{backup.MANIFEST_KEY: ""}, {backup.MANIFEST_KEY: None}, {backup.MANIFEST_KEY: "{"}, {"volume-manifest-v2": "{}"}],
)
def test_override_never_downgrades_invalid_metadata(bucket, snapshot, tmp_path, monkeypatch, capsys, metadata):
    for key in bucket.data:
        bucket.metadata[key] = metadata
    _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize("fault", ["truncated", "altered", "missing"])
def test_override_still_checks_manifest(bucket, snapshot, tmp_path, monkeypatch, capsys, fault):
    last = next(reversed(bucket.data))
    if fault == "truncated":
        bucket.data[last] = bucket.data[last][:-1]
    elif fault == "altered":
        bucket.data[last] = b"!" + bucket.data[last][1:]
    else:
        del bucket.data[last]
    _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize("fault", ["short_read", "wrong_length", "incomplete_metadata"])
def test_override_rejects_incomplete_legacy_download(bucket, snapshot, tmp_path, monkeypatch, capsys, fault):
    bucket.metadata.clear()
    last = next(reversed(bucket.data))
    get_object = bucket.get_object

    def broken_get(**kwargs):
        response = get_object(**kwargs)
        if kwargs["Key"] == last:
            if fault == "short_read":
                response["Body"] = BytesIO(bucket.data[last][:-1])
            elif fault == "wrong_length":
                response["ContentLength"] += 1
            else:
                response["MissingMeta"] = 1
        return response

    monkeypatch.setattr(bucket, "get_object", broken_get)
    _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize("suffix", ["../identities.json", "annotations.json"])
def test_override_rejects_unexpected_keys(bucket, snapshot, tmp_path, monkeypatch, capsys, suffix):
    day, _ = snapshot
    bucket.metadata.clear()
    bucket.data[f"volume-backups/{day}/{suffix}"] = b"unsafe"
    _assert_override_refused(bucket, snapshot, tmp_path, monkeypatch, capsys)
    assert not bucket.reads


def test_override_rejects_symlink_destination(bucket, snapshot, tmp_path, monkeypatch):
    day, _ = snapshot
    bucket.metadata.clear()
    outside = tmp_path / "outside"
    outside.mkdir()
    dest = tmp_path / "destination"
    dest.symlink_to(outside, target_is_directory=True)
    _configure_cli(monkeypatch, bucket, day, dest, "--yes", "--allow-unverified")
    with pytest.raises(SystemExit) as error:
        restore.main()
    assert error.value.code == 1
    assert not bucket.reads and not list(outside.iterdir())


def test_partial_legacy_restore_never_reports_verified_files(bucket, snapshot, tmp_path, monkeypatch, capsys):
    day, files = snapshot
    day = _daily_without_metadata(bucket, files)
    first, second, *_ = files
    dest = tmp_path / "destination"
    replace = Path.replace

    def interrupt(path, target):
        if target == dest / second:
            raise OSError("cannot replace")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", interrupt)
    _configure_cli(monkeypatch, bucket, day, dest, "--yes", "--allow-unverified")
    with pytest.raises(SystemExit, match="after 1 replacement"):
        restore.main()
    output = capsys.readouterr()
    assert "WARNING: UNVERIFIED" in output.err
    report = json.loads(output.out.splitlines()[-1])
    assert report["status"] == "rolled_back" and report["verification"] == "unverified"
    assert report["restored_verified"] == 0 and report["restored_unverified"] == 0
    assert {path.name: path.read_bytes() for path in dest.iterdir()} == {}
