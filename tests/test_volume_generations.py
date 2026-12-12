"""Offline generation, read-back and retention regressions for the volume uploader."""

import hashlib
import json
import re
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import MagicMock

import numpy as np
import pytest

from scripts import backup_to_r2 as legacy
from scripts import backup_volume_to_r2 as backup


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        assert tz == timezone.utc
        return cls(2026, 12, 11, 10, 11, 12, 345678, tzinfo=tz)


OLD = "2026-12-04T101112345677Z-aaaaaaaaaaaa"
BOUNDARY = "2026-12-04T101112345678Z-bbbbbbbbbbbb"
RECENT = "2026-12-04T101112345679Z-cccccccccccc"


class Bucket:
    """Synthetic transport with two results per page for both kinds of listing."""

    def __init__(self):
        self.data = {}
        self.metadata = {}
        self.events = []

    def put_object(self, Key, Body, Metadata, IfNoneMatch, **kwargs):
        self.events.append(("put", Key))
        assert IfNoneMatch == "*"
        if Key in self.data:
            raise FileExistsError(Key)
        self.data[Key] = Body
        self.metadata[Key] = Metadata.copy()
        return {}

    def list_objects_v2(self, Prefix, Delimiter=None, ContinuationToken="0", **kwargs):
        self.events.append(("list", Prefix))
        keys = sorted(key for key in self.data if key.startswith(Prefix))
        if Delimiter:
            assert Delimiter == "/"
            groups = sorted({Prefix + key[len(Prefix) :].split("/")[0] + "/" for key in keys})
            field, items = "CommonPrefixes", [{"Prefix": group} for group in groups]
        else:
            field, items = "Contents", [{"Key": key, "Size": len(self.data[key])} for key in keys]
        start = int(ContinuationToken)
        page = {field: items[start : start + 2]}
        if start + 2 < len(items):
            page.update(IsTruncated=True, NextContinuationToken=str(start + 2))
        return page

    def get_object(self, Key, **kwargs):
        self.events.append(("get", Key))
        data = self.data[Key]
        return {"Body": BytesIO(data), "Metadata": self.metadata[Key].copy(), "ContentLength": len(data)}

    def delete_objects(self, Delete, **kwargs):
        keys = [item["Key"] for item in Delete["Objects"]]
        self.events.append(("delete", keys))
        for key in keys:
            del self.data[key]
            self.metadata.pop(key, None)
        return {}

    def seed(self, generation):
        for name in backup.BACKUP_FILES:
            key = backup.get_backup_key(generation, name)
            self.data[key] = b"{}"

    @property
    def deletes(self):
        return [keys for op, keys in self.events if op == "delete"]


@pytest.fixture
def bucket(monkeypatch, tmp_path):
    embeddings = BytesIO()
    np.save(embeddings, np.array([0], dtype=np.uint8), allow_pickle=False)
    files = {
        "identities.json": b'{"schema_version":1,"history":[],"identities":{}}',
        "photo_index.json": b'{"schema_version":1,"face_to_photo":{},"photos":{}}',
        "embeddings.npy": embeddings.getvalue(),
        "date_labels.json": b'{"labels":[]}',
        # Keep the altered read-back the same length as the valid location map.
        "photo_locations.json": b'{"test":{}}',
    }
    for name in backup.BACKUP_FILES:
        (tmp_path / name).write_bytes(files[name])
    store = Bucket()
    monkeypatch.setattr(backup, "datetime", Clock)
    monkeypatch.setattr(backup, "R2_BUCKET_NAME", "synthetic")
    monkeypatch.setattr(backup, "can_write_r2", lambda: True)
    monkeypatch.setattr(backup, "_get_r2_client", lambda: store)
    return store


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        "",
        "2026-1-02",
        "2026-02-29",
        "2026-12-11/",
        "2026-12-11\n",
        "../2026-12-11",
        "２０２６-12-11",
        "2026-02-29T101112345678Z-0123456789ab",
        "2026-12-04T240000000000Z-0123456789ab",
        "2026-12-04T235960000000Z-0123456789ab",
        "2026-12-04T10111234567Z-0123456789ab",
        "2026-12-04T1011123456789Z-0123456789ab",
        OLD.upper(),
        OLD[:-1],
        OLD + "0",
        OLD + "/..",
    ],
)
def test_exact_calendar_and_suffix(invalid):
    assert backup.valid_generation("2024-02-29")
    assert backup.valid_generation(BOUNDARY)
    assert not backup.valid_generation(invalid)
    with pytest.raises(ValueError):
        backup.get_backup_key(invalid, "photo_index.json")


def test_discovery_only_accepts_canonical_roots_across_pages(bucket):
    for day in ("2026-12-03", "2026-12-04", "2026-12-05", BOUNDARY, OLD, RECENT):
        bucket.seed(day)
    for prefix in ("backups/" + OLD, "volume-backups/2026-12-06", "backups/2026-02-31", "volume-backups/bad"):
        bucket.data[prefix + "/photo_index.json"] = b"{}"
    assert backup.get_backup_key("2026-12-03", "") == "backups/2026-12-03/"
    assert backup.get_backup_key(OLD, "") == f"volume-backups/{OLD}/"
    assert backup.list_backup_dates(bucket, "synthetic") == [
        "2026-12-03",
        "2026-12-04",
        OLD,
        BOUNDARY,
        RECENT,
        "2026-12-05",
    ]


def test_distinct_at_same_microsecond_and_disjoint_from_legacy(bucket, tmp_path, monkeypatch):
    tokens = iter(["123456789abc", "fedcba987654"])
    monkeypatch.setattr(backup.secrets, "token_hex", lambda size: next(tokens))
    first = backup.run_backup(False, tmp_path)
    before = bucket.data.copy()
    (tmp_path / "photo_index.json").write_bytes(b'{"schema_version":1,"photos":{},"face_to_photo":{}}')
    second = backup.run_backup(False, tmp_path)
    assert not first["errors"] and not second["errors"]
    assert first["generation"] != second["generation"]
    assert before.items() <= bucket.data.items()
    assert len(bucket.data) == 2 * len(backup.BACKUP_FILES)
    for result in (first, second):
        generation = result["generation"]
        assert re.fullmatch(r"2026-12-11T101112345678Z-[0-9a-f]{12}", generation)
        keys = {name: f"volume-backups/{generation}/{name}" for name in backup.BACKUP_FILES}
        entries = {
            name: {"size": len(bucket.data[key]), "sha256": hashlib.sha256(bucket.data[key]).hexdigest()}
            for name, key in keys.items()
        }
        expected = json.dumps({"date": generation, "files": entries}, sort_keys=True, separators=(",", ":"))
        assert all(bucket.metadata[key] == {"volume-manifest-v1": expected} for key in keys.values())

    # Exercise the legacy writer itself. Even its broad retention scan cannot see the new root.
    other = MagicMock()
    other.list_objects_v2.return_value = {"Contents": []}
    monkeypatch.setattr(legacy, "datetime", Clock)
    assert legacy.backup_files(other, "synthetic", tmp_path, dry_run=False) == (len(backup.BACKUP_FILES), 0)
    legacy_keys = {call.kwargs["Key"] for call in other.put_object.call_args_list}
    assert legacy_keys.isdisjoint(bucket.data)
    assert not any(key.startswith("backups/") for key in bucket.data)


@pytest.mark.parametrize("name", backup.BACKUP_FILES)
def test_missing_input_never_creates_a_partial_generation(bucket, tmp_path, name):
    (tmp_path / name).unlink()
    result = backup.run_backup(False, tmp_path)
    assert result["skipped"] == [name] and result["errors"]
    assert result["uploaded"] == result["pruned"] == 0
    assert not bucket.events


@pytest.mark.parametrize(
    "name,data",
    [
        ("embeddings.npy", b""),
        ("photo_locations.json", b""),
        ("photo_locations.json", b"{"),
        ("photo_index.json", b"  "),
        ("identities.json", b"\xff"),
        ("date_labels.json", b'{"v":NaN}'),
    ],
)
def test_bad_input_blocks_every_put(bucket, tmp_path, name, data):
    (tmp_path / name).write_bytes(data)
    result = backup.run_backup(False, tmp_path)
    assert result["errors"] and name in result["errors"][0]
    assert result["uploaded"] == result["pruned"] == 0
    assert not bucket.events


def test_failed_repeat_cannot_damage_previous_good_set_or_prune(bucket, tmp_path, monkeypatch):
    first = backup.run_backup(False, tmp_path)
    assert not first["errors"]
    bucket.seed(OLD)
    previous = bucket.data.copy()
    metadata = bucket.metadata.copy()
    put = bucket.put_object

    def fail_second(**kwargs):
        if kwargs["Key"].endswith("/photo_index.json"):
            raise OSError("upload interrupted")
        return put(**kwargs)

    monkeypatch.setattr(bucket, "put_object", fail_second)
    (tmp_path / "identities.json").write_bytes(b'{"schema_version":1,"identities":{},"history":[]}')
    bucket.events.clear()
    result = backup.run_backup(False, tmp_path)
    assert result["errors"] and 0 < result["uploaded"] < len(backup.BACKUP_FILES)
    assert result["pruned"] == 0 and not bucket.deletes
    assert all(op == "put" for op, _ in bucket.events)
    assert previous.items() <= bucket.data.items()
    assert all(bucket.metadata[key] == meta for key, meta in metadata.items())


def test_collision_cannot_overwrite_existing_keys(bucket, tmp_path, monkeypatch):
    monkeypatch.setattr(backup.secrets, "token_hex", lambda size: "abcdef123456")
    first = backup.run_backup(False, tmp_path)
    assert not first["errors"]
    before = bucket.data.copy()
    (tmp_path / "photo_index.json").write_bytes(b'{"schema_version":1,"photos":{},"face_to_photo":{}}')
    retry = backup.run_backup(False, tmp_path)
    assert retry["errors"] and retry["pruned"] == retry["uploaded"] == 0
    assert before == bucket.data and not bucket.deletes


@pytest.mark.parametrize("fault", ["altered", "short", "length", "manifest", "absent", "incomplete", "get"])
def test_last_remote_object_must_verify_before_retention(bucket, tmp_path, monkeypatch, fault):
    class Earlier(Clock):
        @classmethod
        def now(cls, tz):
            return cls(2026, 12, 1, tzinfo=tz)

    # The sole known-good generation is already past retention when the next read-back fails.
    with monkeypatch.context() as patch:
        patch.setattr(backup, "datetime", Earlier)
        assert not backup.run_backup(False, tmp_path)["errors"]
    previous = bucket.data.copy()
    metadata = bucket.metadata.copy()
    bucket.events.clear()
    get = bucket.get_object

    def broken_get(**kwargs):
        if not kwargs["Key"].endswith("/" + backup.BACKUP_FILES[-1]):
            return get(**kwargs)
        if fault == "get":
            raise OSError("download failed")
        response = get(**kwargs)
        if fault == "altered":
            response["Body"] = BytesIO(b'{"value":2}')
        elif fault == "short":
            response["Body"] = BytesIO(b"{")
        elif fault == "length":
            response["ContentLength"] += 1
        elif fault == "manifest":
            response["Metadata"] = {"volume-manifest-v1": "{}"}
        elif fault == "absent":
            response["Metadata"] = {}
        else:
            response["MissingMeta"] = 1
        return response

    monkeypatch.setattr(bucket, "get_object", broken_get)
    result = backup.run_backup(False, tmp_path)
    assert result["uploaded"] == len(backup.BACKUP_FILES) and result["errors"]
    assert result["pruned"] == 0 and not bucket.deletes
    assert previous.items() <= bucket.data.items()
    assert all(bucket.metadata[key] == meta for key, meta in metadata.items())


@pytest.mark.parametrize("fault", ["missing", "size", "duplicate", "token", "hidden", "old-list", "foreign"])
def test_incomplete_or_unsafe_listing_blocks_all_deletes(bucket, tmp_path, monkeypatch, fault):
    bucket.seed("2026-12-01")
    bucket.seed(OLD)
    previous = bucket.data.copy()
    listing = bucket.list_objects_v2

    def broken_listing(**kwargs):
        prefix = kwargs["Prefix"]
        page = listing(**kwargs)
        if prefix.startswith("volume-backups/2026-12-11T"):
            if fault == "missing" and not page.get("IsTruncated"):
                page["Contents"].pop()
            elif fault == "size":
                page["Contents"][0]["Size"] += 1
            elif fault == "duplicate":
                page["Contents"].append(page["Contents"][0])
            elif fault == "token":
                page.pop("NextContinuationToken", None)
        if fault == "hidden" and prefix == "volume-backups/":
            page["CommonPrefixes"] = [{"Prefix": f"volume-backups/{OLD}/"}]
        if prefix == f"volume-backups/{OLD}/":
            if fault == "old-list":
                raise OSError("late listing failed")
            if fault == "foreign":
                page["Contents"] = [{"Key": "backups/2026-12-01/identities.json"}]
        return page

    monkeypatch.setattr(bucket, "list_objects_v2", broken_listing)
    result = backup.run_backup(False, tmp_path)
    assert result["errors"] and result["pruned"] == 0 and not bucket.deletes
    assert previous.items() <= bucket.data.items()


def test_prune_only_after_every_get_and_use_full_timestamp(bucket, tmp_path):
    for day in ("2026-12-03", "2026-12-04", OLD, BOUNDARY, RECENT):
        bucket.seed(day)
    result = backup.run_backup(False, tmp_path)
    assert not result["errors"] and result["pruned"] == 2
    assert backup.list_backup_dates(bucket, "synthetic") == ["2026-12-04", BOUNDARY, RECENT, result["generation"]]
    first_delete = next(i for i, (op, _) in enumerate(bucket.events) if op == "delete")
    read = [key for op, key in bucket.events[:first_delete] if op == "get"]
    assert set(read) == {backup.get_backup_key(result["generation"], name) for name in backup.BACKUP_FILES}


def test_no_blind_live_prune_and_no_dry_run_writes(bucket, tmp_path):
    bucket.seed(OLD)
    bucket.seed(BOUNDARY)
    bucket.seed(RECENT)  # Keep two prior generations on bare listings.
    with pytest.raises(ValueError):
        backup.prune_old_backups(bucket, "synthetic", dry_run=False)
    result = backup.run_backup(True, tmp_path)
    assert not result["errors"] and result["pruned"] == 1
    assert all(op == "list" for op, _ in bucket.events)


def test_unsuccessful_put_response_stops_retention_even_if_object_is_readable(bucket, tmp_path, monkeypatch):
    bucket.seed(OLD)
    put = bucket.put_object

    def failed_put(**kwargs):
        response = put(**kwargs)
        if kwargs["Key"].endswith("/photo_locations.json"):
            return {"ResponseMetadata": {"HTTPStatusCode": 503}}
        return response

    monkeypatch.setattr(bucket, "put_object", failed_put)
    result = backup.run_backup(False, tmp_path)
    assert result["errors"] and result["pruned"] == 0
    assert all(op == "put" for op, _ in bucket.events)


def test_delete_error_stops_later_batches_and_counts_only_completed_generations(bucket, tmp_path, monkeypatch):
    for day in ("2026-12-01", "2026-12-02", "2026-12-03"):
        bucket.seed(day)
    delete = bucket.delete_objects
    attempts = []

    def fail_second(**kwargs):
        attempts.append(kwargs["Delete"]["Objects"])
        if len(attempts) == 2:
            return {"Errors": [{"Code": "InternalError"}]}
        return delete(**kwargs)

    monkeypatch.setattr(bucket, "delete_objects", fail_second)
    result = backup.run_backup(False, tmp_path)
    assert result["errors"] and result["pruned"] == 1 and len(attempts) == 2
    assert backup.list_backup_dates(bucket, "synthetic") == ["2026-12-02", "2026-12-03", result["generation"]]
