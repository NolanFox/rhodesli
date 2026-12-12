"""Offline restore checks for volume generations and historical daily backups."""

import json
from hashlib import sha256
from io import BytesIO

import numpy as np
import pytest

from scripts import restore_from_r2 as restore

DAY = "2001-02-03"
GENERATION = DAY + "T040506000007Z-abcdef012345"
INDEX = "photo_index.json"
ARRAY = "embeddings.npy"


@pytest.fixture
def members():
    buffer = BytesIO()
    np.save(buffer, np.array([[1, 2]], dtype=np.float32), allow_pickle=False)
    return {
        "identities.json": b'{"schema_version":1,"history":[],"identities":{"example":{"identity_id":"example","anchor_ids":[],"candidate_ids":[]}}}',
        "date_labels.json": b'{"labels":[{}]}',
        "photo_locations.json": b'{"locations":{"example":{}}}',
        INDEX: b'{"schema_version":1,"face_to_photo":{},"photos":{"example":{"path":"example.jpg","face_ids":[]}}}',
        ARRAY: buffer.getvalue(),
    }


class Snapshot:
    """Build a consistent manifest even for intentionally damaged input."""

    def __init__(self, date, files, *, metadata=True):
        self.date = date
        self.prefix = ("backups/" if date == DAY else "volume-backups/") + date + "/"
        self.files = files
        entries = {name: {"size": len(data), "sha256": sha256(data).hexdigest()} for name, data in files.items()}
        manifest = json.dumps({"date": date, "files": entries}, sort_keys=True, separators=(",", ":"))
        self.metadata = {name: {"volume-manifest-v1": manifest} if metadata else {} for name in files}

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return self

    def paginate(self, *, Bucket, Prefix):
        assert Prefix == self.prefix
        for name, data in self.files.items():
            yield {"Contents": [{"Key": Prefix + name, "Size": len(data)}]}

    def get_object(self, *, Bucket, Key):
        name = Key.removeprefix(self.prefix)
        data = self.files[name]
        return {"Body": BytesIO(data), "ContentLength": len(data), "Metadata": self.metadata[name]}


def run_restore(tmp_path, snapshot, *, allow_unverified=False):
    root = tmp_path / "target"
    root.mkdir()
    previous = {name: b"previous" for name in restore.BACKUP_FILES if name != ARRAY}
    previous["unrelated.txt"] = b"keep"
    for name, data in previous.items():
        (root / name).write_bytes(data)

    report = restore.RestoreReport(snapshot.date)
    restore._restore_snapshot(snapshot, "fixture", report, root, allow_unverified=allow_unverified)
    current = {path.name: path.read_bytes() for path in root.iterdir()}
    if report.status == "complete":
        assert current == {**previous, **snapshot.files}
    else:
        assert current == previous
    return report


def assert_rejected(tmp_path, snapshot, *, allow_unverified=False):
    report = run_restore(tmp_path, snapshot, allow_unverified=allow_unverified)
    assert (report.status, report.restored_verified, report.restored_unverified) == ("failed", 0, 0)


@pytest.mark.parametrize("allow_unverified", [False, True])
def test_full_generation_is_verified(tmp_path, members, allow_unverified):
    report = run_restore(tmp_path, Snapshot(GENERATION, members), allow_unverified=allow_unverified)
    assert (report.status, report.restored_verified, report.restored_unverified) == ("complete", 5, 0)


@pytest.mark.parametrize("count", [1, 4])
@pytest.mark.parametrize("metadata,override", [(True, False), (True, True), (False, True)])
def test_subset_is_never_a_generation(tmp_path, members, count, metadata, override):
    subset = dict(list(members.items())[:count])
    assert_rejected(tmp_path, Snapshot(GENERATION, subset, metadata=metadata), allow_unverified=override)


def test_full_generation_cannot_use_daily_override(tmp_path, members):
    assert_rejected(tmp_path, Snapshot(GENERATION, members, metadata=False), allow_unverified=True)


def test_strict_override_rejects_extra_key_outside_manifest(tmp_path, members):
    snapshot = Snapshot(GENERATION, members)
    snapshot.files["extra.json"] = b"{}"
    assert_rejected(tmp_path, snapshot, allow_unverified=True)


@pytest.mark.parametrize("date", [DAY, GENERATION])
def test_override_cannot_rescue_mixed_metadata(tmp_path, members, date):
    snapshot = Snapshot(date, members)
    snapshot.metadata[ARRAY] = {}
    assert_rejected(tmp_path, snapshot, allow_unverified=True)


@pytest.mark.parametrize("metadata", [True, False])
@pytest.mark.parametrize("subset", [True, False])
def test_daily_restore_preserves_other_files(tmp_path, members, metadata, subset):
    files = {INDEX: members[INDEX]} if subset else members
    snapshot = Snapshot(DAY, files, metadata=metadata)
    report = run_restore(tmp_path, snapshot, allow_unverified=not metadata)
    assert report.status == "complete"
    expected = (len(files), 0) if metadata else (0, len(files))
    assert (report.restored_verified, report.restored_unverified) == expected


def test_daily_rescue_requires_opt_in(tmp_path, members):
    assert_rejected(tmp_path, Snapshot(DAY, {INDEX: members[INDEX]}, metadata=False))


@pytest.mark.parametrize("date,metadata", [(GENERATION, True), (DAY, True), (DAY, False)])
@pytest.mark.parametrize("damage", ["null-index", "nonfinite", "short-array"])
def test_format_checks_survive_rehash_and_daily_override(tmp_path, members, date, metadata, damage):
    if damage == "short-array":
        members[ARRAY] = members[ARRAY][:-1]
    elif damage == "nonfinite":
        members[INDEX] = b'{"photos":{"example":{"value":NaN}}}'
    else:
        members[INDEX] = b"null"
    assert_rejected(tmp_path, Snapshot(date, members, metadata=metadata), allow_unverified=not metadata)


def test_separate_digest_detects_consistently_rewritten_manifest(tmp_path, members):
    trusted = Snapshot(GENERATION, members)
    receipt = sha256(trusted.metadata[INDEX]["volume-manifest-v1"].encode()).hexdigest()
    root = tmp_path / "target"
    root.mkdir()
    (root / INDEX).write_bytes(b"previous")
    changed = members[INDEX].replace(b"example.jpg", b"another.jpg")
    assert changed != members[INDEX] and len(changed) == len(members[INDEX])
    replacement = Snapshot(GENERATION, {**members, INDEX: changed})
    assert restore.restore_backup(replacement, "fixture", GENERATION, root, manifest_sha256=receipt) == 0
    assert {p.name: p.read_bytes() for p in root.iterdir()} == {INDEX: b"previous"}
    assert restore.restore_backup(trusted, "fixture", GENERATION, root, manifest_sha256=receipt) == 5
    assert {p.name: p.read_bytes() for p in root.iterdir()} == members


def test_verified_uploader_emits_the_digest_consumed_by_restore(monkeypatch, tmp_path, members):
    from scripts import backup_volume_to_r2 as backup
    from tests.test_backup_integrity import bucket as make_bucket

    store = make_bucket.__wrapped__(monkeypatch)
    for name, data in members.items():
        (tmp_path / name).write_bytes(data)
    receipt = backup.run_backup(False, tmp_path)
    assert receipt["uploaded"] == 5 and not receipt["errors"]
    digest = receipt["manifest_sha256"]
    expected = next(iter(store.metadata.values()))["volume-manifest-v1"]
    assert digest == sha256(expected.encode()).hexdigest()
    assert restore.restore_backup(
        store, "synthetic", receipt["generation"], tmp_path / "out", manifest_sha256=digest,
    ) == 5
