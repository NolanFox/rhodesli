"""Check that a failed service transaction never changes the shared review registry."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest

from app import identity_merge_store as store
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState


def pair():
    registry = IdentityRegistry(sync_history=False)
    unknown = registry.create_identity(["one"], "fixture")
    named = registry.create_identity(["two"], "fixture", name="Named person", state=IdentityState.CONFIRMED)
    return registry, unknown, named


def test_swapped_direction_uses_frozen_expectations_and_private_trial(monkeypatch):
    registry, unknown, named = pair()
    before = deepcopy(registry._identities)
    original = IdentityRegistry.merge_identities
    sent = {}

    def competing_edit(trial, **kwargs):
        # A concurrent request edits the old shared registry after the transaction starts.
        registry.get_identity(unknown)["anchor_ids"].append("late-addition")
        return original(trial, **kwargs)

    def receive(name, params):
        assert name == "apply_identity_merge"
        sent.update(params)
        return {
            "status": "applied",
            "merge_event_id": params["p_event_id"],
            "source_history_event": {"event_id": "source-audit", "identity_id": params["p_source_id"]},
        }

    monkeypatch.setattr(IdentityRegistry, "merge_identities", competing_edit)
    monkeypatch.setattr(store, "_rpc", receive)
    result, trial = store.merge(
        registry, source_id=named, target_id=unknown, user_source="web", photo_registry=PhotoRegistry()
    )
    assert result["direction_swapped"]
    assert sent["p_source_id"] == unknown and sent["p_target_id"] == named
    assert sent["p_before"]["source"]["anchor_ids"] == before[unknown]["anchor_ids"]
    assert "late-addition" not in sent["p_after"]["target"]["anchor_ids"]
    assert sent["p_history_event"]["action"] == "merge"
    assert sent["p_receipt"]["source_id"] == unknown
    assert not registry.get_identity(unknown).get("merged_into")
    assert "merge_history" not in trial.get_identity(named)
    assert trial._history[-1]["event_id"] == "source-audit"


def test_unacknowledged_transaction_keeps_shared_owners_and_history(monkeypatch):
    registry, unknown, named = pair()
    expected = deepcopy((registry._identities, registry._history))
    monkeypatch.setattr(store, "_rpc", lambda name, params: {"status": "applied", "merge_event_id": "another-event"})
    with pytest.raises(store.MergeStoreError):
        store.merge(registry, source_id=unknown, target_id=named, user_source="web", photo_registry=PhotoRegistry())
    assert (registry._identities, registry._history) == expected


def test_missing_intervening_history_never_sends_an_undo(monkeypatch):
    registry, unknown, named = pair()
    result = registry.merge_identities(unknown, named, "fixture", PhotoRegistry())
    receipt = registry._identities[named].pop("merge_history")[-1]
    registry.rename_identity(named, "Later human name", "fixture")
    registry._history.pop()  # Simulate a missing audit event in the loaded service snapshot.
    monkeypatch.setattr(store, "active_receipts", lambda key: [receipt])
    monkeypatch.setattr(store, "_rpc", lambda *args: pytest.fail("incomplete history must stop before write"))
    with pytest.raises(store.MergeStoreError, match="intervening reviews"):
        store.undo(registry, named, result["merge_event_id"])
    assert registry.get_identity(unknown)["merged_into"] == named


def test_lost_acknowledgement_retries_the_same_request(monkeypatch):
    client = Mock()
    params = {"p_event_id": "token"}
    client.rpc.return_value.execute.side_effect = [httpx.ReadTimeout("lost response"), SimpleNamespace(data="ok")]
    monkeypatch.setattr(store.supabase_data, "get_supabase_client", lambda: client)
    assert store._rpc("apply_identity_merge", params) == "ok"
    assert [c.args for c in client.rpc.call_args_list] == [("apply_identity_merge", params)] * 2


def test_latest_merge_requires_staff_before_reading_the_receipt(client, auth_enabled):
    with patch.object(store, "active_receipts", side_effect=AssertionError("unauthorized receipt read")):
        response = client.get("/api/identity/generated/latest-merge", follow_redirects=False)
    assert response.status_code in {401, 403}
