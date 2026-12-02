"""Persist a curator's two-person merge and its reversible receipt together."""

from copy import deepcopy
import logging

import httpx
from postgrest.exceptions import APIError

from core.registry import IdentityRegistry
from app import supabase_data

logger = logging.getLogger(__name__)


class MergeStoreError(RuntimeError):
    """A canonical comparison could not be committed or read safely."""


def _rpc(name, params):
    client = supabase_data.get_supabase_client()
    if client is None:
        raise MergeStoreError("The identity store is unavailable. Reopen this person and try again.")
    for attempt in range(2):
        try:
            return client.rpc(name, params).execute().data
        except httpx.TransportError as err:
            if not attempt:
                continue
            raise MergeStoreError(
                "The result could not be verified. Reopen this person to check the latest merge."
            ) from err
        except APIError as err:
            logger.warning("Identity merge RPC %s returned %s", name, err.code)
            raise MergeStoreError(
                "The merge record is unavailable or has changed. Reopen the person to check the latest review."
            ) from err


def active_receipts(target_id):
    result = _rpc("active_identity_merge_receipts", {"p_target_id": target_id})
    if not isinstance(result, list) or not all(
        isinstance(r, dict) and r.get("merge_event_id") and r.get("source_id") for r in result
    ):
        raise MergeStoreError("The identity store did not return valid merge records.")
    return result


def isolated_edit(registry, *keys, ordinary=False):
    """Copy the edited records and committed history without publishing a draft."""
    trial = IdentityRegistry(sync_history=ordinary)
    trial._private_edit = True
    trial._identities = registry._identities.copy()
    for key in keys:
        trial._identities[key] = deepcopy(registry.get_identity(key))
    pending = getattr(registry, "_pending_postgres_history", {})
    trial._history = [event for event in registry._history if event.get("event_id") not in pending]
    if ordinary:
        trial._postgres_versions = {key: registry._postgres_versions[key] for key in keys}
        trial._pending_postgres_history = {}
    return trial


def _isolated_pair(registry, source, target):
    trial = isolated_edit(registry, source, target)
    # Freeze expectations from the precise inputs used for validation. A second
    # request can mutate the shared registry while this edit is being prepared.
    before = deepcopy(_projection(trial, source, target))
    return trial, before


def _projection(registry, source, target, *, timestamps=False):
    def snapshot(key):
        record = registry.get_identity(key)
        fields = ("name", "state", "anchor_ids", "candidate_ids", "negative_ids", "version_id", "merged_into")
        row = {field: record.get(field) for field in fields}
        if timestamps:
            row["updated_at"] = record["updated_at"]
        return row

    return {"source": snapshot(source), "target": snapshot(target)}


def _commit(action, registry, trial, source, target, receipt, before):
    event_id = receipt["merge_event_id"]
    outcome = _rpc(
        "apply_identity_merge",
        {
            "p_action": action,
            "p_source_id": source,
            "p_target_id": target,
            "p_event_id": event_id,
            "p_before": before,
            "p_after": _projection(trial, source, target, timestamps=True),
            "p_receipt": receipt,
            "p_history_event": trial._history[-1],
        },
    )
    if (
        not isinstance(outcome, dict)
        or outcome.get("status") not in {"applied", "already_applied"}
        or outcome.get("merge_event_id") != event_id
    ):
        raise MergeStoreError("The identity store did not confirm this change. Reopen the person before retrying.")
    source_event = outcome.get("source_history_event")
    if (
        not isinstance(source_event, dict)
        or source_event.get("identity_id") != source
        or not source_event.get("event_id")
    ):
        raise MergeStoreError("The source history could not be verified. Reopen the person before retrying.")
    trial._history.append(source_event)
    # Keep the protected before-state in its admin-only store. Public person pages only need current fields.
    trial._identities[target].pop("merge_history", None)
    trial._sync_history = registry._sync_history


def merge(registry, *, source_id, target_id, **options):
    trial, before = _isolated_pair(registry, source_id, target_id)
    result = trial.merge_identities(source_id=source_id, target_id=target_id, **options)
    if result["success"]:
        source, target = result["source_id"], result["target_id"]
        receipt = trial.get_identity(target)["merge_history"][-1]
        if source != source_id:
            before = {"source": before["target"], "target": before["source"]}
        _commit("merge", registry, trial, source, target, receipt, before)
    return result, trial


def undo(registry, target, event_id):
    receipts = active_receipts(target)
    if not receipts:
        return {"success": False, "reason": "no_merge_history"}, registry
    receipt = receipts[-1]
    source = receipt["source_id"]
    if source not in registry._identities:
        raise MergeStoreError("The surviving and absorbed records have changed. Reopen this person.")
    trial, before = _isolated_pair(registry, source, target)
    trial._identities[target]["merge_history"] = receipts
    first_version = receipt["target_snapshot_after"]["version_id"]
    current_version = trial.get_identity(target)["version_id"]
    later = trial._reviews_after_merge(target, receipt)
    versions = {event["previous_version_id"] for event in later}
    before["review_event_ids"] = sorted(event["event_id"] for event in later)
    if current_version < first_version or len(versions) != current_version - first_version:
        raise MergeStoreError("The intervening reviews could not be verified. Reopen the person's history.")
    result = trial.undo_merge(target, user_source="web", merge_event_id=event_id)
    if result["success"]:
        _commit("undo", registry, trial, source, target, receipt, before)
    return result, trial
