"""Delayed private mirrors and rejected ordinary edits must preserve confirmed decisions."""

import json
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from app import identity_merge_store, supabase_data
from core.registry import IdentityRegistry


def test_out_of_order_committed_mirrors_keep_disjoint_pairs_and_history(tmp_path):
    path = tmp_path / "identities.json"
    seed = {"schema_version": 1, "identities": {key: {"version_id": 1} for key in "abcd"}, "history": []}
    IdentityRegistry._atomic_write(path, seed)

    def committed(keys, version):
        snapshot = deepcopy(seed)
        for key in keys:
            snapshot["identities"][key] = {"version_id": version, "name": f"{key}-{version}"}
            snapshot["history"].append({"event_id": f"{key}-{version}", "identity_id": key})
        IdentityRegistry._atomic_write(path, snapshot, committed_ids=set(keys))

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda keys: committed(keys, 3), ("ab", "cd")))
    committed("ab", 2)
    committed("ab", 2)
    actual = json.loads(path.read_text())
    assert [actual["identities"][key]["name"] for key in "abcd"] == ["a-3", "b-3", "c-3", "d-3"]
    assert sorted(event["event_id"] for event in actual["history"]) == ["a-2", "a-3", "b-2", "b-3", "c-3", "d-3"]


def test_stale_edit_leaves_no_cache_mirror_or_phantom_audit(tmp_path, monkeypatch):
    from app import main

    catalog = IdentityRegistry(sync_history=False)
    identity = catalog.create_identity(["image"], "fixture", name="Original")
    catalog._postgres_versions = {identity: catalog.get_identity(identity)["version_id"]}
    edit = identity_merge_store.isolated_edit(catalog, identity, ordinary=True)
    edit.rename_identity(identity, "Edited", "test")
    assert catalog.get_identity(identity)["name"] == "Original"
    mirror = tmp_path / "identities.json"
    catalog.save(mirror)
    before = mirror.read_bytes()
    failing = Mock(side_effect=supabase_data.IdentityWriteConflict("conflict"))
    history = Mock()
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "REGISTRY_PATH", mirror)
    monkeypatch.setattr(main, "_registry_cache", catalog)
    monkeypatch.setattr(main, "_registry_cache_ts", 1)
    monkeypatch.setattr(supabase_data, "shadow_write_identities_batch", failing)
    monkeypatch.setattr(supabase_data, "sync_identity_history_event", history)
    with pytest.raises(supabase_data.IdentityWriteConflict):
        main.save_registry(edit, changed_ids={identity})
    assert failing.call_args.kwargs["expected_versions"] == catalog._postgres_versions
    history.assert_not_called()
    assert main._registry_cache is None
    assert mirror.read_bytes() == before
