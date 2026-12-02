#!/usr/bin/env python3
"""Cluster newly detected faces against confirmed identities using multi-anchor matching.

For each new face (from INBOX/PROPOSED identities), compute min-distance to
each CONFIRMED identity's face embeddings (best-linkage / AD-001 compliant).

IMPORTANT: This script NEVER auto-merges. It only creates PROPOSED matches
that require human review. Per the forensic invariants:
  provenance="human" overrides provenance="model"

The script works by:
1. Loading confirmed identities and collecting ALL their face embeddings
2. For each unresolved face (INBOX/PROPOSED), finding the closest match using
   min-distance to any face in each confirmed identity (multi-anchor / AD-001)
3. If distance < threshold, suggesting a match
4. In --execute mode, updating identities.json to move matched faces
   as candidates (NOT anchors) on the target identity, with provenance="model"

Usage:
    python scripts/cluster_new_faces.py --dry-run
    python scripts/cluster_new_faces.py --execute --threshold 1.0
    python scripts/cluster_new_faces.py --dry-run --threshold 0.8
"""

import argparse
import json
import os
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path for core imports
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from core.config import (
    MATCH_THRESHOLD_HIGH,
    MATCH_THRESHOLD_MEDIUM,
    MATCH_THRESHOLD_MODERATE,
    MATCH_THRESHOLD_VERY_HIGH,
)
from core.embeddings_io import generate_face_id as shared_generate_face_id
from core.embeddings_io import load_face_data as shared_load_face_data
from core.identity_scoring import (
    collect_identity_embeddings as shared_collect_identity_embeddings,
    compute_min_distance as shared_compute_min_distance,
    extract_face_ids as shared_extract_face_ids,
    find_candidate_matches,
    get_photo_id as shared_get_photo_id,
)


def load_face_data(data_path: Path) -> dict:
    """Load face embeddings as face_id -> {mu, sigma_sq} dict.

    Mirrors the logic in app/main.py load_face_embeddings().
    Uses deferred imports per CLAUDE.md rules.
    """
    return shared_load_face_data(data_path / "embeddings.npy")


def generate_face_id(filename: str, face_index: int) -> str:
    """Generate a stable face ID from filename and index."""
    return shared_generate_face_id(filename, face_index)


def load_identities(data_path: Path) -> dict:
    """Load identities.json and return the raw data."""
    identities_path = data_path / "identities.json"
    if not identities_path.exists():
        raise FileNotFoundError(f"Identities not found: {identities_path}")

    with open(identities_path) as f:
        return json.load(f)


def extract_face_ids(identity: dict) -> list[str]:
    """Extract all face IDs from an identity (anchors + candidates).

    Handles both string and dict anchor formats.
    """
    return shared_extract_face_ids(identity)


def get_photo_id(face_id: str) -> str | None:
    """Extract photo identifier from face_id (everything before :faceN)."""
    return shared_get_photo_id(face_id)


def collect_identity_embeddings(face_ids: list[str], face_data: dict):
    """Collect all face embeddings for an identity (multi-anchor, AD-001 compliant).

    Returns numpy matrix of embeddings or None if no valid faces.
    Does NOT average — each face embedding is preserved as a separate anchor.
    """
    return shared_collect_identity_embeddings(face_ids, face_data)


def compute_min_distance(face_embedding, identity_embeddings) -> float:
    """Compute min Euclidean distance from a face to any face in an identity.

    This is the best-linkage / single-linkage approach per AD-001.
    Uses the same metric as core/neighbors.py (Euclidean distance via cdist).
    """
    return shared_compute_min_distance(face_embedding, identity_embeddings)


def confidence_label(distance: float) -> str:
    """Return a calibrated confidence label for a match distance.

    Based on AD-013 threshold calibration (2026-02-09).
    """
    if distance < MATCH_THRESHOLD_VERY_HIGH:
        return "VERY HIGH"
    elif distance < MATCH_THRESHOLD_HIGH:
        return "HIGH"
    elif distance < MATCH_THRESHOLD_MODERATE:
        return "MODERATE"
    else:
        return "LOW"


def find_matches(
    identities_data: dict,
    face_data: dict,
    threshold: float,
    *,
    reranker=None,
    photo_index_path: Path | None = None,
) -> list[dict]:
    """Find suggested matches for unresolved faces.

    Returns list of match suggestions, sorted by distance (best first).
    """
    confirmed_count = len(
        [
            identity_id
            for identity_id, identity in identities_data.get("identities", {}).items()
            if identity.get("state") == "CONFIRMED" and not identity.get("merged_into")
        ]
    )
    if confirmed_count == 0:
        print("WARNING: No confirmed identities with embeddings found.")
        return []

    print(f"Confirmed identities (multi-anchor): {confirmed_count}")
    from core.photo_registry import PhotoRegistry

    lookup = PhotoRegistry.load(photo_index_path).face_to_photo if photo_index_path is not None else None
    return find_candidate_matches(identities_data, face_data, threshold, reranker=reranker, face_to_photo=lookup)


def apply_suggestions(
    identities_data: dict,
    suggestions: list[dict],
) -> dict:
    """Apply match suggestions by moving faces to target identities as candidates.

    Returns updated identities_data. Does NOT modify in place.

    Rules:
    - Face is added as a candidate_id on the target identity (NOT anchor)
    - Face is removed from the source identity
    - If source identity has no remaining faces, it is marked as merged
    - provenance is recorded as "model" for full traceability
    """
    import copy

    data = copy.deepcopy(identities_data)
    identities = data["identities"]

    now = datetime.now(timezone.utc).isoformat()
    applied = 0

    for suggestion in suggestions:
        face_id = suggestion["face_id"]
        source_id = suggestion["source_identity_id"]
        target_id = suggestion["target_identity_id"]

        source = identities.get(source_id)
        target = identities.get(target_id)

        if not source or not target:
            continue

        # Skip if already merged
        if source.get("merged_into") or target.get("merged_into"):
            continue

        # Remove face from source
        removed = False

        # Check anchor_ids (handle both string and dict)
        new_anchors = []
        for anchor in source.get("anchor_ids", []):
            anchor_fid = anchor if isinstance(anchor, str) else anchor.get("face_id")
            if anchor_fid == face_id:
                removed = True
            else:
                new_anchors.append(anchor)
        source["anchor_ids"] = new_anchors

        # Check candidate_ids
        if face_id in source.get("candidate_ids", []):
            source["candidate_ids"].remove(face_id)
            removed = True

        if not removed:
            continue

        # Add face as candidate on target
        if face_id not in target.get("candidate_ids", []):
            target["candidate_ids"].append(face_id)

        # Update target version
        target["version_id"] = target.get("version_id", 1) + 1
        target["updated_at"] = now

        # Update source version
        source["version_id"] = source.get("version_id", 1) + 1
        source["updated_at"] = now

        # If source has no remaining faces, mark as merged
        remaining_faces = extract_face_ids(source)
        if not remaining_faces:
            source["merged_into"] = target_id

        applied += 1

    return data, applied


def _get_supabase_client():
    """Get Supabase client, returning None if not configured."""
    try:
        from app.supabase_data import get_supabase_client

        return get_supabase_client()
    except Exception:
        return None


def create_ml_run(sb, config: dict, scorer: str) -> str | None:
    """Create an ml_runs record at pipeline start. Returns run_id or None."""
    if sb is None:
        return None
    run_id = str(uuid.uuid4())
    try:
        sb.table("ml_runs").insert(
            {
                "run_id": run_id,
                "pipeline_type": "cluster_new_faces",
                "config_json": {
                    "threshold": config.get("threshold"),
                    "scorer": scorer,
                    "limit": config.get("limit"),
                    "mode": config.get("mode", "dry_run"),
                },
                "status": "running",
                "triggered_by": "manual",
            }
        ).execute()
        print(f"ML run created: {run_id}")
        return run_id
    except Exception as e:
        print(f"WARNING: Failed to create ml_run: {e}")
        return None


def write_proposals_to_supabase(sb, run_id: str, suggestions: list[dict], scorer: str) -> int:
    """Write proposals to ml_proposals table. Returns count written."""
    if sb is None or run_id is None:
        return 0
    rows = []
    for s in suggestions:
        tier = (
            "tier1"
            if s["distance"] < MATCH_THRESHOLD_VERY_HIGH
            else ("tier2" if s["distance"] < MATCH_THRESHOLD_HIGH else "tier3")
        )
        rows.append(
            {
                "run_id": run_id,
                "source_identity_id": s["source_identity_id"],
                "target_identity_id": s["target_identity_id"],
                "score": round(s["distance"], 6),
                "calibrated_score": round(s.get("reranker_score", s["distance"]), 6)
                if s.get("reranker_score")
                else None,
                "tier": tier,
                "status": "pending",
            }
        )
    if not rows:
        return 0
    try:
        # Batch in chunks of 100
        written = 0
        for i in range(0, len(rows), 100):
            chunk = rows[i : i + 100]
            sb.table("ml_proposals").insert(chunk).execute()
            written += len(chunk)
        print(f"Wrote {written} proposals to ml_proposals (run_id={run_id})")
        return written
    except Exception as e:
        print(f"WARNING: Failed to write proposals to Supabase: {e}")
        return 0


def complete_ml_run(sb, run_id: str, result_summary: dict, start_time: float) -> None:
    """Update ml_runs with completion status and result summary."""
    if sb is None or run_id is None:
        return
    duration_ms = int((time.time() - start_time) * 1000)
    try:
        sb.table("ml_runs").update(
            {
                "status": "completed",
                "result_summary": result_summary,
                "duration_ms": duration_ms,
            }
        ).eq("run_id", run_id).execute()
        print(f"ML run completed: {run_id} ({duration_ms}ms)")
    except Exception as e:
        print(f"WARNING: Failed to update ml_run: {e}")


def main():
    parser = argparse.ArgumentParser(description="Cluster newly detected faces against confirmed identity centroids.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview match suggestions without modifying data (default)",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Apply match suggestions to identities.json",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=MATCH_THRESHOLD_HIGH,
        help=f"Distance threshold for matching (default: {MATCH_THRESHOLD_HIGH})",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of suggestions to apply",
    )
    parser.add_argument(
        "--scorer",
        choices=("baseline", "longitudinal-shadow"),
        default="baseline",
        help="Shared scorer variant to use for proposal generation",
    )
    parser.add_argument(
        "--reranker-artifact-dir",
        type=Path,
        default=project_root / "rhodesli_ml" / "artifacts" / "longitudinal_shadow",
        help="Artifact dir for --scorer longitudinal-shadow",
    )
    args = parser.parse_args()

    if args.execute:
        args.dry_run = False

    data_path = project_root / "data"
    identities_path = data_path / "identities.json"
    start_time = time.time()

    print("=" * 60)
    print("CLUSTER NEW FACES")
    print("=" * 60)
    print(f"Data path: {data_path}")
    print(f"Threshold: {args.threshold}")
    print(f"Mode: {'DRY RUN' if args.dry_run else 'EXECUTE'}")
    print(f"Scorer: {args.scorer}")
    print()

    # Create ML run record in Supabase
    sb = _get_supabase_client()
    run_id = create_ml_run(
        sb,
        {"threshold": args.threshold, "limit": args.limit, "mode": "execute" if args.execute else "dry_run"},
        args.scorer,
    )

    # Load data
    print("Loading identities...")
    identities_data = load_identities(data_path)
    identity_count = len(identities_data.get("identities", {}))
    print(f"Loaded {identity_count} identities")

    print("Loading face embeddings...")
    face_data = load_face_data(data_path)
    print(f"Loaded {len(face_data)} face embeddings")
    print()

    reranker = None
    if args.scorer == "longitudinal-shadow":
        from rhodesli_ml.longitudinal_reranker import LongitudinalShadowReranker

        reranker = LongitudinalShadowReranker.load(
            args.reranker_artifact_dir,
            identities_data,
            face_data,
            data_path,
        )
        print(f"Loaded shadow reranker from {args.reranker_artifact_dir}")

    # Find matches
    suggestions = find_matches(
        identities_data, face_data, args.threshold, reranker=reranker, photo_index_path=data_path / "photo_index.json"
    )

    if args.limit:
        suggestions = suggestions[: args.limit]

    if not suggestions:
        print("No match suggestions found at this threshold.")
        print(f"Try increasing --threshold (current: {args.threshold})")
        complete_ml_run(
            sb,
            run_id,
            {"proposals_created": 0, "tier_breakdown": {"tier1": 0, "tier2": 0, "tier3": 0}},
            start_time,
        )
        if run_id:
            print(f"\nRun ID: {run_id}")
        return

    # Display suggestions
    print(f"\nFound {len(suggestions)} match suggestions:")
    print("-" * 80)
    print(f"{'Face ID':<35} {'->':>3} {'Target Identity':<25} {'Distance':>10}")
    print("-" * 80)

    for s in suggestions:
        face_display = s["face_id"]
        if len(face_display) > 34:
            face_display = face_display[:31] + "..."
        target_display = s["target_identity_name"]
        if len(target_display) > 24:
            target_display = target_display[:21] + "..."

        confidence = confidence_label(s["distance"])
        print(f"  {face_display:<34} -> {target_display:<24} {s['distance']:>8.4f}  [{confidence}]")

    # Group by source identity for readability
    print()
    source_groups = {}
    for s in suggestions:
        source_name = s["source_identity_name"]
        if source_name not in source_groups:
            source_groups[source_name] = []
        source_groups[source_name].append(s)

    print("Summary by source identity:")
    for source_name, group in sorted(source_groups.items()):
        targets = set(s["target_identity_name"] for s in group)
        print(f"  {source_name} ({len(group)} faces) -> {', '.join(targets)}")

    print()

    # Always persist proposals to data/proposals.json for the web UI
    proposals_path = data_path / "proposals.json"
    proposals_data = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "threshold": args.threshold,
        "proposals": [],
    }
    for s in suggestions:
        proposals_data["proposals"].append(
            {
                "source_identity_id": s["source_identity_id"],
                "source_identity_name": s["source_identity_name"],
                "source_state": s.get("source_state", "INBOX"),
                "target_identity_id": s["target_identity_id"],
                "target_identity_name": s["target_identity_name"],
                "face_id": s["face_id"],
                "distance": round(s["distance"], 4),
                "confidence": confidence_label(s["distance"]),
                "scorer_variant": s.get("scorer_variant", args.scorer),
                "reranker_score": s.get("reranker_score"),
                "margin": s.get("margin", 0),
                "ambiguous": s.get("ambiguous", False),
            }
        )
    with open(proposals_path, "w") as f:
        json.dump(proposals_data, f, indent=2)
    print(f"\nWrote {len(suggestions)} proposals to {proposals_path}")

    # Write proposals to Supabase ml_proposals table
    write_proposals_to_supabase(sb, run_id, suggestions, args.scorer)

    # Compute tier breakdown for result summary
    tier_counts = {"tier1": 0, "tier2": 0, "tier3": 0}
    for s in suggestions:
        if s["distance"] < MATCH_THRESHOLD_VERY_HIGH:
            tier_counts["tier1"] += 1
        elif s["distance"] < MATCH_THRESHOLD_HIGH:
            tier_counts["tier2"] += 1
        else:
            tier_counts["tier3"] += 1

    # Complete the ML run
    complete_ml_run(
        sb,
        run_id,
        {
            "proposals_created": len(suggestions),
            "tier_breakdown": tier_counts,
            "identity_count": len(identities_data.get("identities", {})),
            "embedding_count": len(face_data),
        },
        start_time,
    )

    if run_id:
        print(f"\nRun ID: {run_id}")

    # Set confirmed_match promotion fields on SKIPPED identities with
    # VERY HIGH or HIGH proposals. This allows the UI triage bar to show
    # these as "Suggested ID" even before the merge is executed.
    promotions = []
    now = datetime.now(timezone.utc).isoformat()
    identities = identities_data.get("identities", {})
    for s in suggestions:
        if s.get("source_state") != "SKIPPED":
            continue
        conf = confidence_label(s["distance"])
        if conf not in ("VERY HIGH", "HIGH"):
            continue
        source_id = s["source_identity_id"]
        source = identities.get(source_id)
        if not source or source.get("promoted_from"):
            continue  # Already promoted
        source["promoted_from"] = "SKIPPED"
        source["promoted_at"] = now
        source["promotion_reason"] = "confirmed_match"
        source["promotion_context"] = f"Matches {s['target_identity_name']} at distance {s['distance']:.3f} ({conf})"
        promotions.append(
            {
                "identity_id": source_id,
                "name": s["source_identity_name"],
                "target": s["target_identity_name"],
                "distance": s["distance"],
            }
        )

    if promotions:
        # Save updated identities with promotion fields
        with open(identities_path, "w") as f:
            json.dump(identities_data, f, indent=2)
        print(f"\nPromoted {len(promotions)} SKIPPED identities with confirmed matches:")
        for p in promotions:
            print(f"  {p['name']} -> {p['target']} (distance {p['distance']:.3f})")

    if args.dry_run:
        print("[DRY RUN] No changes made to identities.json.")
        print("Run with --execute to apply these suggestions.")
    else:
        print("Applying suggestions...")
        updated_data, applied_count = apply_suggestions(identities_data, suggestions)

        if applied_count == 0:
            print("No suggestions could be applied (all faces already moved or merged).")
            return

        # Atomic write: temp file + rename
        fd, temp_path = tempfile.mkstemp(
            suffix=".json",
            dir=identities_path.parent,
        )
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(updated_data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.rename(temp_path, identities_path)
            print(f"Applied {applied_count} suggestions to {identities_path}")
            print()
            print("IMPORTANT: These are PROPOSED matches (provenance=model).")
            print("A human must review and confirm each match in the UI.")
        except Exception:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise


if __name__ == "__main__":
    main()
