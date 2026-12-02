#!/usr/bin/env python3
"""Record a human review decision alongside a local, private photo bundle."""

import argparse
import fcntl
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


def record_decision(bundle, photo_id, *, region, reviewer, state, evidence, person_ref=None, supersedes=None,
                    validate_person_ref=None, allow_manual_region=False):
    """Append an immutable decision for a photo or one of its regions."""
    bundle = bundle.resolve()
    if Path(__file__).resolve().parents[1] in bundle.parents:
        raise ValueError("Store photo reviews outside the application checkout.")
    photo_index = json.loads((bundle / "data/photo_index.json").read_text(encoding="utf-8"))
    photo = photo_index["photos"].get(photo_id)
    if photo is None:
        raise ValueError("Unknown photo or region.")
    if region != "photo" and region not in photo.get("face_ids", []):
        from scripts.curator_regions import is_active_region

        if not allow_manual_region or not is_active_region(bundle, photo_id, region):
            raise ValueError("Unknown photo or region.")
    undo = state == "undo"
    if not reviewer.strip() or (not undo and not evidence.strip()):
        raise ValueError("Reviewer and documentary or first-hand evidence are required.")
    if not undo and state not in {"unresolved", "human_confirmed", "retracted"}:
        raise ValueError("Unknown review state.")
    if not undo and (state == "human_confirmed") != bool(person_ref):
        raise ValueError("Provide a vault person reference only for a human-confirmed decision.")
    annotation_id = hashlib.sha256(f"{photo_id}\0{region}".encode()).hexdigest()[:32]
    ledger = bundle / "reviews" / annotation_id
    ledger.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (ledger / ".revision.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        history = [json.loads(path.read_text(encoding="utf-8")) for path in ledger.glob("*.json")]
        by_revision = {decision["revision"]: decision for decision in history}
        superseded = {decision["supersedes"] for decision in history}
        heads = set(by_revision) - superseded
        if history and heads != {supersedes}:
            raise ValueError("Provide the current prior revision for this annotation.")
        if not history and (supersedes or state == "retracted" or undo):
            raise ValueError("Provide the prior revision for a correction or retraction.")

        undo_event = {}
        if undo:
            from scripts.curator_review_history import undo_step

            revoked, prior = undo_step(
                by_revision.get(supersedes), by_revision.get, state_key="state", empty_state="retracted"
            )
            undo_event = {"undo_of": revoked, "restores": prior["revision"] if prior else None, "undo_by": reviewer}
            state = prior["state"] if prior else "retracted"
            evidence = prior["evidence"] if prior else f"Undo revision {revoked}."
            person_ref = prior["vault_person_ref"] if prior else None
            reviewer = prior["reviewer"] if prior else reviewer
            if person_ref and validate_person_ref is not None:
                validate_person_ref(person_ref)

        revision = uuid4().hex
        decision = {
            "schema": "photo-review/1",
            "annotation_id": annotation_id,
            "revision": revision,
            "supersedes": supersedes,
            "photo_id": photo_id,
            "region": region,
            "reviewer": reviewer,
            "provenance": "human",
            "state": state,
            "evidence": evidence,
            "vault_person_ref": person_ref,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            **undo_event,
        }
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=ledger, delete=False) as file:
            json.dump(decision, file, indent=2)
            name = file.name
        os.replace(name, ledger / f"{revision}.json")
        return annotation_id, revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("photo_id")
    parser.add_argument("--region", default="photo")
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--state", required=True, choices=("unresolved", "human_confirmed", "retracted"))
    parser.add_argument("--evidence", required=True, help="Private source reference or note.")
    parser.add_argument("--vault-person-ref")
    parser.add_argument("--supersedes")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print("Dry run. Use --execute to record this decision in a private review bundle.")
        return
    annotation_id, revision = record_decision(
        args.bundle, args.photo_id, region=args.region, reviewer=args.reviewer, state=args.state,
        evidence=args.evidence, person_ref=args.vault_person_ref, supersedes=args.supersedes,
    )
    print(f"Recorded annotation {annotation_id}, revision {revision}.")


if __name__ == "__main__":
    main()
