"""Offline checks for the registry members shared by backup and restore."""

import json

import pytest

from core.photo_registry import PhotoRegistry
from core.registry import SCHEMA_VERSION, IdentityRegistry
from scripts.backup_validation import validate_member

INDEX = "photo_index.json"
IDENTITIES = "identities.json"


def _index():
    return {
        "schema_version": 1,
        "photos": {
            "first": {"path": "scan.jpg", "face_ids": []},
            "second": {"path": "folder/π.jpg", "face_ids": ["face"]},
        },
        "face_to_photo": {"face": "second"},
    }


def _identities():
    return {
        "schema_version": SCHEMA_VERSION,
        "identities": {
            "record": {
                "identity_id": "record",
                "state": "INBOX",
                "name": None,
                "anchor_ids": ["first", {"face_id": "second", "weight": 0.5}],
                "candidate_ids": [{"face_id": "third"}],
                "negative_ids": ["identity:other"],
            }
        },
        "history": [{"event_id": "event", "identity_id": "record", "action": "create", "face_ids": ["first"]}],
    }


def _pack(payload):
    return json.dumps(payload).encode("utf-8")


@pytest.mark.parametrize(
    "name,make,load,missing",
    [
        (INDEX, _index, PhotoRegistry.load, "photos"),
        (INDEX, _index, PhotoRegistry.load, "path"),
        (INDEX, _index, PhotoRegistry.load, "face_ids"),
        (INDEX, _index, PhotoRegistry.load, "face_to_photo"),
        (IDENTITIES, _identities, IdentityRegistry.load, "identities"),
        (IDENTITIES, _identities, IdentityRegistry.load, "history"),
    ],
)
def test_required_fields_match_registry_readers(tmp_path, name, make, load, missing):
    payload = make()
    path = tmp_path / name
    path.write_bytes(_pack(payload))
    assert validate_member(name, path.read_bytes()) is None
    registry = load(path)
    if name == INDEX:
        assert registry.get_faces_in_photo("second") == {"face"}
        assert registry.get_photo_for_face("face") == "second"
    else:
        assert registry.get_anchor_face_ids("record") == ["first", "second"]
        assert registry.get_history("record") == payload["history"]

    target = payload["photos"]["second"] if missing in ("path", "face_ids") else payload
    del target[missing]
    path.write_bytes(_pack(payload))
    with pytest.raises(ValueError, match=missing):
        load(path)
    with pytest.raises(ValueError, match="Invalid backup member"):
        validate_member(name, path.read_bytes())


@pytest.mark.parametrize("name,make", [(INDEX, _index), (IDENTITIES, _identities)])
@pytest.mark.parametrize("version", [None, False, True, 0, 1.0, 2, "1", {}, []])
def test_explicit_version_cannot_fall_back_to_unversioned(name, make, version):
    with pytest.raises(ValueError):
        validate_member(name, _pack({**make(), "schema_version": version}))


@pytest.mark.parametrize(
    "name,payload",
    [
        (INDEX, {"photos": {"sample": {"path": "old.jpg"}}}),
        (INDEX, {"photos": {}, "face_to_photo": {}}),
        (IDENTITIES, {"identities": {"sample": {}}}),
        (IDENTITIES, {"identities": {}, "history": []}),
    ],
)
def test_unversioned_wrappers_still_supported_now_rejected(name, payload, tmp_path):
    from scripts import restore_from_r2 as restore
    from tests.test_rel3_restore import DAY, Snapshot

    previous = {INDEX: _pack(_index()), IDENTITIES: _pack(_identities())}
    for filename, data in previous.items():
        (tmp_path / filename).write_bytes(data)
    with pytest.raises(ValueError, match="Invalid backup member"):
        validate_member(name, _pack(payload))

    snapshot = Snapshot(DAY, {name: _pack(payload)})
    report = restore.RestoreReport(DAY)
    restore._restore_snapshot(snapshot, "fixture", report, tmp_path, allow_unverified=False)
    assert report.status == "failed" and report.verification == "none"
    assert report.restored_verified == report.restored_unverified == 0
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == previous


@pytest.mark.parametrize(
    "name,payload",
    [
        (INDEX, {"photos": {"sample": {"path": "old.jpg", "face_ids": None}}}),
        (INDEX, {"photos": {}, "face_to_photo": None}),
        (IDENTITIES, {"identities": {}, "history": [None]}),
    ],
)
def test_unversioned_fields_are_checked_when_present(name, payload):
    with pytest.raises(ValueError):
        validate_member(name, _pack(payload))


@pytest.mark.parametrize(
    "field,value",
    [
        ("path", "  "),
        ("path", "bad\0name"),
        ("path", "\ud800.jpg"),
        ("face_ids", [""]),
        ("face_ids", [{"face_id": "face"}]),
        ("collection", []),
    ],
)
def test_bad_photo_row(field, value):
    payload = _index()
    payload["photos"]["second"][field] = value
    with pytest.raises(ValueError):
        validate_member(INDEX, _pack(payload))


@pytest.mark.parametrize("links", [{"": "second"}, {"face": "missing"}, {"face": "first"}, {"face": []}])
def test_bad_reverse_map(links):
    with pytest.raises(ValueError):
        validate_member(INDEX, _pack({**_index(), "face_to_photo": links}))


@pytest.mark.parametrize(
    "field,value",
    [
        ("identity_id", "other"),
        ("state", []),
        ("name", {}),
        ("merged_into", []),
        ("anchor_ids", [{}]),
        ("anchor_ids", [{"face_id": []}]),
        ("candidate_ids", "face"),
        ("negative_ids", [None]),
    ],
)
def test_bad_identity_row(field, value):
    payload = _identities()
    payload["identities"]["record"][field] = value
    with pytest.raises(ValueError):
        validate_member(IDENTITIES, _pack(payload))


@pytest.mark.parametrize("bad", [None, {}, {"face_ids": [None]}, {"metadata": []}])
def test_bad_history_entry(bad):
    payload = _identities()
    if bad:
        payload["history"][0].update(bad)
    else:
        payload["history"].append(bad)
    with pytest.raises(ValueError):
        validate_member(IDENTITIES, _pack(payload))
