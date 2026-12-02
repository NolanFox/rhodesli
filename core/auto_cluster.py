"""
Two-tier auto-clustering for the Rhodesli upload pipeline.

Tier 1 (distance < 0.85): Auto-add face to confirmed cluster as candidate_id.
Tier 2 (0.85 <= distance < 1.30): Surface as Discovery suggestion for admin review.

Every action is logged to data/discovery_log.json for ML signal collection.
Threshold values validated against 982 same-person pairs:
    mean=1.01, std=0.19, p5=0.70, p25=0.88

Design principles:
- NEVER modifies anchor_ids — auto-clustered faces go to candidate_ids
- provenance="model" on all auto-clustered faces
- Dedup pass removes exact face_id duplicates (inbox identity whose face
  already lives in a confirmed identity)
- All actions logged for threshold recalibration

See: AD-179 (Two-Tier Auto-Clustering at Upload Time)
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from core.identity_scoring import (
    build_identity_embedding_index,
    extract_face_ids as shared_extract_face_ids,
    photos_for_faces,
    rejected_match,
    score_identity_distances,
    score_best_identity_match,
)

# Thresholds (AD-179)
TIER_1_THRESHOLD = 0.85  # Auto-add: well below p25=0.88 of same-person pairs
TIER_2_THRESHOLD = 1.30  # Suggest: raised from 1.10, approved by Nolan (Session 79)

_log_lock = threading.Lock()


def auto_cluster_face(face_id, face_mu, confirmed_clusters, face_data, *, reranker=None, reranker_top_k: int = 5):
    """
    Classify a face against confirmed identities using best-linkage distance.

    Args:
        face_id: The face identifier string
        face_mu: numpy array, 512-dim embedding (mu vector)
        confirmed_clusters: dict of {identity_id: {
            "name": str,
            "embeddings": np.ndarray (N x 512),
            "face_ids": list[str],
        }}
        face_data: dict of {face_id: {"mu": array}} — used for co-occurrence checks

    Returns:
        tuple: (tier, target_identity_id, distance)
            tier: "tier_1" | "tier_2" | "no_match"
            target_identity_id: UUID string or None
            distance: float or None
    """
    if face_mu is None or len(confirmed_clusters) == 0:
        return ("no_match", None, None)

    if reranker is not None:
        ranked_candidates = score_identity_distances(face_mu, confirmed_clusters)
        reranked = reranker.rerank(
            face_id,
            {"mu": face_mu},
            ranked_candidates[:reranker_top_k],
            confirmed_clusters,
        )
        best_candidate = reranked[0] if reranked else None
        best_identity_id = best_candidate["identity_id"] if best_candidate else None
        best_distance = best_candidate["distance"] if best_candidate else None
    else:
        score = score_best_identity_match(face_mu, confirmed_clusters)
        best_identity_id = score["best_match"]
        best_distance = score["best_distance"]

    if best_identity_id is None:
        return ("no_match", None, None)

    if best_distance < TIER_1_THRESHOLD:
        return ("tier_1", best_identity_id, best_distance)
    elif best_distance < TIER_2_THRESHOLD:
        return ("tier_2", best_identity_id, best_distance)
    else:
        return ("no_match", None, None)


def log_discovery(entry: dict, log_path="data/discovery_log.json"):
    """Append an entry to the discovery log (thread-safe).

    Creates the log file if it doesn't exist. The log schema is:
    {
        "schema_version": 1,
        "entries": [...]
    }
    """
    with _log_lock:
        log_file = Path(log_path)
        if log_file.exists():
            with open(log_file) as f:
                data = json.load(f)
        else:
            data = {"schema_version": 1, "entries": []}

        data["entries"].append(entry)

        # Atomic write
        tmp_path = str(log_file) + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, str(log_file))


def _extract_face_ids(identity):
    """Extract all face IDs from an identity (anchors + candidates).

    Handles both string and dict anchor formats.
    """
    return shared_extract_face_ids(identity)


def dedup_inbox(identities_data, dry_run=True):
    """
    Find and remove inbox identities whose faces are already in confirmed clusters.

    Per-face dedup logic (AD-179, improved Session 78):

    1. **Full duplicate**: ALL faces of an inbox identity exist in a SINGLE
       confirmed identity -> merge inbox identity into confirmed.
    2. **Partial duplicate, single target**: SOME faces exist in ONE confirmed
       identity -> remove duplicate face_ids from inbox identity.
    3. **Partial duplicate, multi-target**: faces exist in DIFFERENT confirmed
       identities -> log for admin review (ambiguous, no auto-action).

    Args:
        identities_data: The full identities.json data dict
        dry_run: If True, only report; if False, apply dedup actions

    Returns:
        dict with keys:
            - full_duplicates: list of (inbox_id, confirmed_id, shared_face_ids)
            - partial_duplicates: list of dicts with keys:
                inbox_id, confirmed_targets, shared_faces, unshared_faces, action
            - total_face_dups: int count of individual face_id duplicates found
    """
    identities = identities_data.get("identities", {})

    # A model candidate can appear on the target after the first backfill. A
    # second run must not turn that overlap into identity confirmation.
    confirmed_face_lookup = {}
    confirmed_anchors = {}
    for identity_id, identity in identities.items():
        if identity.get("state") != "CONFIRMED" or identity.get("merged_into"):
            continue
        # Preserve legacy string anchors. Explicit model provenance still requires review.
        anchors = [
            entry for entry in identity.get("anchor_ids", [])
            if not isinstance(entry, dict) or entry.get("provenance") != "model"
        ]
        confirmed_anchors[identity_id] = set(_extract_face_ids({"anchor_ids": anchors}))
        for fid in _extract_face_ids(identity):
            confirmed_face_lookup.setdefault(fid, set()).add(identity_id)

    full_duplicates = []
    partial_duplicates = []
    total_face_dups = 0

    for identity_id, identity in list(identities.items()):
        if identity.get("state") not in ("INBOX", "PROPOSED", "SKIPPED"):
            continue
        if identity.get("merged_into"):
            continue

        face_ids = _extract_face_ids(identity)
        if not face_ids:
            continue

        # Check which faces are already in confirmed identities
        shared = []
        confirmed_targets = {}  # confirmed_id -> list of shared face_ids
        for fid in face_ids:
            if fid in confirmed_face_lookup:
                shared.append(fid)
                for target in sorted(confirmed_face_lookup[fid]):
                    confirmed_targets.setdefault(target, []).append(fid)

        if not shared:
            continue

        total_face_dups += len(shared)
        unshared = [fid for fid in face_ids if fid not in confirmed_face_lookup]

        target_id = next(iter(confirmed_targets))
        can_dedup = (
            len(confirmed_targets) == 1
            and confirmed_anchors[target_id].issuperset(shared)
            and not rejected_match(identity_id, identity, target_id, identities[target_id])
        )
        if can_dedup and len(shared) == len(face_ids):
            # Case 1: Full duplicate — all faces belong to one confirmed identity
            full_duplicates.append((identity_id, target_id, shared))

            if not dry_run:
                now = datetime.now(timezone.utc).isoformat()
                identity["merged_into"] = target_id
                identity["version_id"] = identity.get("version_id", 1) + 1
                identity["updated_at"] = now

        elif can_dedup:
            # Case 2: Partial duplicate, single target — some faces in one confirmed
            partial_duplicates.append({
                "inbox_id": identity_id,
                "confirmed_targets": {target_id: confirmed_targets[target_id]},
                "shared_faces": shared,
                "unshared_faces": unshared,
                "action": "remove_duplicate_faces",
            })

            if not dry_run:
                now = datetime.now(timezone.utc).isoformat()
                _remove_face_ids_from_identity(identity, shared)
                identity["version_id"] = identity.get("version_id", 1) + 1
                identity["updated_at"] = now

        else:
            # A pending candidate, rejection, or conflicting owner needs a human decision.
            partial_duplicates.append({
                "inbox_id": identity_id,
                "confirmed_targets": dict(confirmed_targets),
                "shared_faces": shared,
                "unshared_faces": unshared,
                "action": "review_needed",
            })

    return {
        "full_duplicates": full_duplicates,
        "partial_duplicates": partial_duplicates,
        "total_face_dups": total_face_dups,
    }


def _remove_face_ids_from_identity(identity, face_ids_to_remove):
    """Remove specific face_ids from an identity's anchor_ids and candidate_ids.

    Handles both string and dict anchor formats.
    """
    remove_set = set(face_ids_to_remove)

    for key in ("anchor_ids", "candidate_ids"):
        identity[key] = [
            entry for entry in identity.get(key, [])
            if (entry.get("face_id") if isinstance(entry, dict) else entry) not in remove_set
        ]


def build_confirmed_clusters(identities_data, face_data, *, face_to_photo=None):
    """
    Build the confirmed cluster lookup from identities and face embeddings.

    Returns:
        dict of {identity_id: {
            "name": str,
            "embeddings": np.ndarray,
            "face_ids": list[str],
        }}
    """
    return build_identity_embedding_index(identities_data, face_data, face_to_photo=face_to_photo)


def run_backfill(identities_data, face_data, log_path="data/discovery_log.json",
                 dry_run=True, *, face_to_photo=None):
    """
    Run auto-clustering on all current inbox/unresolved faces.

    1. First pass: dedup (remove exact duplicates)
    2. Second pass: distance-based Tier 1/Tier 2 classification

    Args:
        identities_data: The full identities.json data dict
        face_data: dict of {face_id: {"mu": array, ...}}
        log_path: Path for discovery log output
        dry_run: If True, only report; if False, apply changes

    Returns:
        dict with keys:
            - dedup_results: dict from dedup_inbox() with full_duplicates,
              partial_duplicates, total_face_dups
            - tier_1_results: list of dicts
            - tier_2_results: list of dicts
            - no_match_count: int
            - total_processed: int
    """
    identities = identities_data.get("identities", {})
    now = datetime.now(timezone.utc).isoformat()

    # Pass 1: Dedup (per-face)
    dedup_result = dedup_inbox(identities_data, dry_run=dry_run)
    full_duplicates = dedup_result["full_duplicates"]
    partial_duplicates = dedup_result["partial_duplicates"]

    # Log full dedup results
    for inbox_id, confirmed_id, shared_faces in full_duplicates:
        inbox_identity = identities.get(inbox_id, {})
        confirmed_identity = identities.get(confirmed_id, {})
        log_discovery({
            "face_id": shared_faces[0] if shared_faces else "unknown",
            "source_identity_id": inbox_id,
            "source_identity_name": inbox_identity.get("name", "Unknown"),
            "target_identity_id": confirmed_id,
            "target_identity_name": confirmed_identity.get("name", "Unknown"),
            "distance": 0.0,
            "tier": 0,
            "action": "dedup",
            "timestamp": now,
            "user_decision": None,
            "user_decision_timestamp": None,
        }, log_path=log_path)

    # Log partial dedup results
    for partial in partial_duplicates:
        inbox_identity = identities.get(partial["inbox_id"], {})
        for target_id, shared_faces in partial["confirmed_targets"].items():
            confirmed_identity = identities.get(target_id, {})
            log_discovery({
                "face_id": shared_faces[0] if shared_faces else "unknown",
                "source_identity_id": partial["inbox_id"],
                "source_identity_name": inbox_identity.get("name", "Unknown"),
                "target_identity_id": target_id,
                "target_identity_name": confirmed_identity.get("name", "Unknown"),
                "distance": 0.0,
                "tier": 0,
                "action": f"partial_dedup_{partial['action']}",
                "timestamp": now,
                "user_decision": None,
                "user_decision_timestamp": None,
            }, log_path=log_path)

    # Pass 2: Distance-based clustering
    # Build confirmed clusters (after dedup)
    confirmed_clusters = build_confirmed_clusters(identities_data, face_data, face_to_photo=face_to_photo)

    if not confirmed_clusters:
        return {
            "dedup_results": dedup_result,
            "tier_1_results": [],
            "tier_2_results": [],
            "no_match_count": 0,
            "total_processed": 0,
        }

    tier_1_results = []
    tier_2_results = []
    no_match_count = 0
    total_processed = 0

    # Match only faces that survive the duplicate check. The preview makes the
    # same choices as execute without mutating the snapshot.
    held_sources = {row[0] for row in full_duplicates}
    removed_faces = {}
    for partial in partial_duplicates:
        if partial["action"] == "review_needed":
            held_sources.add(partial["inbox_id"])
        else:
            removed_faces[partial["inbox_id"]] = set(partial["shared_faces"])
    unresolved_states = {"INBOX", "PROPOSED", "SKIPPED"}
    for identity_id, identity in identities.items():
        if identity.get("state") not in unresolved_states or identity.get("merged_into") or identity_id in held_sources:
            continue
        removed = removed_faces.get(identity_id, set())
        face_ids = [fid for fid in _extract_face_ids(identity) if fid not in removed]
        source_photos = photos_for_faces(face_ids, face_to_photo)
        eligible = {
            tid: info for tid, info in confirmed_clusters.items()
            if source_photos.isdisjoint(info["photo_ids"])
            and not rejected_match(identity_id, identity, tid, identities[tid])
        }

        for fid in face_ids:
            if fid not in face_data:
                continue
            if "mu" not in face_data[fid]:
                continue

            total_processed += 1
            face_mu = face_data[fid]["mu"]

            photo_ids = photos_for_faces([fid], face_to_photo)
            choices = {tid: info for tid, info in eligible.items() if photo_ids.isdisjoint(info["photo_ids"])}
            tier, target_id, distance = auto_cluster_face(fid, face_mu, choices, face_data)

            if tier == "tier_1":
                target_identity = identities.get(target_id, {})
                result = {
                    "face_id": fid,
                    "source_identity_id": identity_id,
                    "source_identity_name": identity.get("name", "Unknown"),
                    "target_identity_id": target_id,
                    "target_identity_name": target_identity.get("name", "Unknown"),
                    "distance": distance,
                }
                tier_1_results.append(result)
                # Reserve this photo even in preview so two new sitters from one
                # group photo cannot both attach to the same target in this run.
                confirmed_clusters[target_id]["photo_ids"].update(photo_ids)

                # Apply: add face as candidate on confirmed identity
                if not dry_run and target_id in identities:
                    target = identities[target_id]
                    if fid not in target.get("candidate_ids", []):
                        if "candidate_ids" not in target:
                            target["candidate_ids"] = []
                        target["candidate_ids"].append(fid)
                        target["version_id"] = target.get("version_id", 1) + 1
                        target["updated_at"] = now

                # Log discovery
                log_discovery({
                    "face_id": fid,
                    "source_identity_id": identity_id,
                    "source_identity_name": identity.get("name", "Unknown"),
                    "target_identity_id": target_id,
                    "target_identity_name": target_identity.get("name", "Unknown"),
                    "distance": round(distance, 4),
                    "tier": 1,
                    "action": "auto_clustered",
                    "timestamp": now,
                    "user_decision": None,
                    "user_decision_timestamp": None,
                }, log_path=log_path)

            elif tier == "tier_2":
                target_identity = identities.get(target_id, {})
                result = {
                    "face_id": fid,
                    "source_identity_id": identity_id,
                    "source_identity_name": identity.get("name", "Unknown"),
                    "target_identity_id": target_id,
                    "target_identity_name": target_identity.get("name", "Unknown"),
                    "distance": distance,
                }
                tier_2_results.append(result)

                # Log discovery
                log_discovery({
                    "face_id": fid,
                    "source_identity_id": identity_id,
                    "source_identity_name": identity.get("name", "Unknown"),
                    "target_identity_id": target_id,
                    "target_identity_name": target_identity.get("name", "Unknown"),
                    "distance": round(distance, 4),
                    "tier": 2,
                    "action": "suggested",
                    "timestamp": now,
                    "user_decision": None,
                    "user_decision_timestamp": None,
                }, log_path=log_path)

            else:
                no_match_count += 1

    return {
        "dedup_results": dedup_result,
        "tier_1_results": tier_1_results,
        "tier_2_results": tier_2_results,
        "no_match_count": no_match_count,
        "total_processed": total_processed,
    }
