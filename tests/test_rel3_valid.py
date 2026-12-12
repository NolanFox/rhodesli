"""Synthetic backup member and retention checks. No network or real volumes."""

import pickle
from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest

from scripts import backup_volume_to_r2 as upload
from scripts.backup_validation import validate_member

EMBEDDINGS = "embeddings.npy"
INDEX = "photo_index.json"
LABELS = "date_labels.json"
LOCATIONS = "photo_locations.json"
IDENTITIES = "identities.json"


def _npy(array, version=None):
    stream = BytesIO()
    np.lib.format.write_array(stream, array, version=version)
    return stream.getvalue()


def _snapshot():
    return {
        IDENTITIES: b'{"schema_version":1,"identities":{},"history":[]}',
        INDEX: b'{"schema_version":1,"photos":{"sample":{"path":"sample.jpg","face_ids":[]}},"face_to_photo":{}}',
        EMBEDDINGS: _npy(np.array([[1, 2]], dtype=np.float32)),
        LABELS: b'{"schema_version":2,"labels":[{"estimated_decade":1930}]}',
        LOCATIONS: b'{"locations":{"sample":{}}}',
    }


@pytest.mark.parametrize("name,raw", [
    (IDENTITIES, b'{"schema_version":1,"history":[],"identities":{"sample":{"identity_id":"sample","anchor_ids":[],"candidate_ids":[]}}}'),
    (INDEX, b'{"schema_version":1,"face_to_photo":{},"photos":{}}'),
    (LABELS, b'{"labels":[]}'),
    (LABELS, b'{"sample":{"label":"1930s"}}'),
    (LOCATIONS, b'{"sample":{"location":"example"}}'),
    (LOCATIONS, b'{"version":1,"photos":{"sample":{}}}'),
])
def test_supported_json_envelopes(name, raw):
    assert validate_member(name, raw) is None


@pytest.mark.parametrize("name,raw", [
    (INDEX, b'{"photos":{},"photos":{}}'),
    (INDEX, b'{"photos":{"sample":null}}'),
    (INDEX, b'{"photos":[]}'),
    (INDEX, b'{"photos":{},"face_to_photo":[]}'),
    (INDEX, b'{"photos":{"sample":{"face_ids":"bad"}}}'),
    (INDEX, b'{"photos":{},"value":NaN}'),
    (INDEX, b'{"photos":{},"value":1e999}'),
    (INDEX, b'{"photos":{},"value":"\xff"}'),
    (IDENTITIES, b'{"schema_version":1,"face_to_photo":{},"photos":{}}'),
    (IDENTITIES, b'{"identities":{"sample":false}}'),
    (IDENTITIES, b'{"identities":{},"history":{}}'),
    (LABELS, b'{"labels":{}}'),
    (LABELS, b'{"labels":[null]}'),
    (LABELS, b'{"sample":1930}'),
    (LOCATIONS, b'{"locations":null}'),
    (LOCATIONS, b'{"photos":{"sample":[]}}'),
    (LOCATIONS, b'{"photos":{},"locations":{}}'),
    ("nested/photo_index.json", b'{"schema_version":1,"face_to_photo":{},"photos":{}}'),
])
def test_wrong_structure_or_invalid_json(name, raw):
    with pytest.raises(ValueError):
        validate_member(name, raw)


@pytest.mark.parametrize("name", [INDEX, IDENTITIES, LABELS, LOCATIONS])
@pytest.mark.parametrize("raw", [b"", b"{", b"null", b"1", b"[]", b"{}", b'"text"'])
def test_missing_json_records(name, raw):
    with pytest.raises(ValueError):
        validate_member(name, raw)


@pytest.mark.parametrize("version", [(1, 0), (2, 0), (3, 0)])
def test_numeric_array_exact_byte_count(version):
    matrix = np.asfortranarray(np.arange(6, dtype=">f4").reshape(2, 3))
    raw = _npy(matrix, version)
    assert validate_member(EMBEDDINGS, raw) is None
    for bad in (raw[:9], raw[:-1], raw + b"!", raw + raw, raw.replace(b"(2, 3)", b"(3, 3)", 1)):
        with pytest.raises(ValueError):
            validate_member(EMBEDDINGS, bad)


@pytest.mark.parametrize("array", [
    np.array(1.0), np.empty((0, 2)), np.array(["text"]), np.array([1, 2], dtype=object),
])
def test_reject_non_embedding_arrays(array):
    with pytest.raises(ValueError):
        validate_member(EMBEDDINGS, _npy(array))


def test_object_records_are_inspected_without_deserialization(monkeypatch):
    raw = _npy(np.array([
        {"filename": "sample.jpg", "mu": np.array([0.2, 0.3], dtype=np.float32)},
        {"filename": "other.jpg", "mu": [0.1, 0.3], "quality": np.float32(0.5)},
    ], dtype=object))

    def forbidden(*args, **kwargs):
        pytest.fail("Attempted to deserialize an object array")

    monkeypatch.setattr(np, "load", forbidden)
    monkeypatch.setattr(pickle, "load", forbidden)
    monkeypatch.setattr(pickle, "loads", forbidden)
    assert validate_member(EMBEDDINGS, raw) is None
    offset = 10 + int.from_bytes(raw[8:10], "little")
    header = raw[:offset]
    for bad in (
        raw[:-1], raw + b".", raw[:offset + 10] + b".",
        header.replace(b"(2,)", b"(1,)") + raw[offset:],
        raw.replace(b"_reconstruct", b"other_method", 1),
        header + b"\x80\x04N.", header + b"\x80\x04cbuiltins\nlist\n)R.",
        header + b"\x80\x04\x95" + b"\xff" * 8 + b"N.",
    ):
        with pytest.raises(ValueError):
            validate_member(EMBEDDINGS, bad)


@pytest.fixture
def source(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "folder" / "nested" / "source"
    root.mkdir(parents=True)
    for name, raw in _snapshot().items():
        (root / name).write_bytes(raw)
    monkeypatch.setattr(upload, "can_write_r2", lambda: True)
    monkeypatch.setattr(upload, "_get_r2_client", Mock(side_effect=AssertionError("unexpected storage call")))
    return root


def _assert_stopped(root):
    result = upload.run_backup(False, root)
    assert result["errors"] and result["uploaded"] == result["pruned"] == 0
    upload._get_r2_client.assert_not_called()


@pytest.mark.parametrize("name", [INDEX, EMBEDDINGS, LOCATIONS])
def test_bad_input_stops_before_client(source, name):
    path = source / name
    path.write_bytes(path.read_bytes()[:-1] if name == EMBEDDINGS else b"null")
    _assert_stopped(source)


@pytest.mark.parametrize("level", ["ancestor", "directory", "file", "after_discovery"])
def test_no_symlink_following(source, level, monkeypatch):
    target = {"ancestor": source.parent.parent, "directory": source, "file": source / LOCATIONS}.get(
        level, source.parent
    )

    def substitute_link():
        actual = target.rename(target.with_name("original"))
        target.symlink_to(actual, target_is_directory=actual.is_dir())

    if level == "after_discovery":
        discover = upload.get_files_to_backup

        def switch_after_discovery(path):
            files = discover(path)
            substitute_link()
            return files

        monkeypatch.setattr(upload, "get_files_to_backup", switch_after_discovery)
    else:
        substitute_link()
    _assert_stopped(source)


@pytest.mark.parametrize("bad_name", [INDEX, EMBEDDINGS, LOCATIONS, None])
def test_direct_retention_validates_readback_even_with_matching_hashes(bad_name):
    generation = "2026-01-15T120000000000Z-0123456789ab"
    old = "2000-01-01"
    files = _snapshot()
    if bad_name:
        files[bad_name] = files[bad_name][:-1] if bad_name == EMBEDDINGS else b"null"
    entries = {name: upload.file_integrity(raw) for name, raw in files.items()}
    manifest = upload.volume_manifest(generation, entries)
    bucket = Mock()

    def listing(Prefix, **kwargs):
        if Prefix in ("backups/", "volume-backups/"):
            date = old if Prefix == "backups/" else generation
            return {"CommonPrefixes": [{"Prefix": upload.get_backup_key(date, "")}]}
        return {"Contents": [{"Key": Prefix + name, "Size": len(raw)} for name, raw in files.items()]}

    def read(Key, **kwargs):
        raw = files[Key.rsplit("/", 1)[1]]
        return {"Body": BytesIO(raw), "ContentLength": len(raw), "Metadata": {upload.MANIFEST_KEY: manifest}}

    bucket.list_objects_v2.side_effect = listing
    bucket.get_object.side_effect = read
    bucket.delete_objects.return_value = {}

    def prune():
        return upload.prune_old_backups(bucket, "fixture", dry_run=False, generation=generation, entries=entries)

    if bad_name:
        with pytest.raises(ValueError, match="Invalid backup member"):
            prune()
        bucket.delete_objects.assert_not_called()
    else:
        assert prune() == 1
        assert bucket.get_object.call_count == len(files)
        bucket.delete_objects.assert_called_once()
