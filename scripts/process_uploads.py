#!/usr/bin/env python3
"""
Single-command upload processing pipeline for Rhodesli.

Lists staged production batches. The archived helper functions are retained for offline callers.

Usage:
    # Inventory available batches without publishing:
    python scripts/process_uploads.py --dry-run

The bulk publication runner is retired. Use the named-batch review runbook.

See docs/ops/PIPELINE.md for full documentation.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
PENDING_DIR = PROJECT_ROOT / "raw_photos" / "pending"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BACKUP_DIR = DATA_DIR / "backups"

# Load .env if it exists
env_path = PROJECT_ROOT / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("'\"")
            if key not in os.environ:
                os.environ[key] = value


def print_step(step_num: int, total: int, description: str):
    """Print a step header."""
    print()
    print(f"{'=' * 60}")
    print(f"  Step {step_num}/{total}: {description}")
    print(f"{'=' * 60}")
    print()


def prompt_continue(message: str = "Continue?") -> bool:
    """Ask user to continue. Returns True if yes."""
    try:
        response = input(f"{message} [y/n] ").strip().lower()
        return response in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        print("\nAborted.")
        return False


def run_script(args: list[str], description: str) -> subprocess.CompletedProcess:
    """Run a Python script and return the result."""
    cmd = [sys.executable] + args
    print(f"  Running: {' '.join(args)}")
    print()
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print(f"\n  ERROR: {description} failed (exit code {result.returncode})")
    return result


def count_photos_in_dir(directory: Path) -> int:
    """Count photo files in a directory (excluding metadata and JSON)."""
    if not directory.exists():
        return 0
    return sum(
        1 for f in directory.iterdir()
        if f.is_file()
        and not f.name.startswith("_")
        and f.suffix.lower() not in (".json", ".txt", ".md")
    )


def count_identities(path: Path) -> dict:
    """Count identities by state from an identities.json file."""
    if not path.exists():
        return {}
    with open(path) as f:
        data = json.load(f)
    identities = data.get("identities", {})
    counts = {"total": len(identities)}
    for identity in identities.values():
        state = identity.get("state", "UNKNOWN")
        counts[state] = counts.get(state, 0) + 1
    return counts


def count_photos(path: Path) -> int:
    """Count photos from a photo_index.json file."""
    if not path.exists():
        return 0
    with open(path) as f:
        data = json.load(f)
    return len(data.get("photos", {}))


def check_env_vars(dry_run: bool) -> list[str]:
    """Check required environment variables. Returns list of missing vars."""
    missing = []
    if not os.environ.get("RHODESLI_SYNC_TOKEN"):
        missing.append("RHODESLI_SYNC_TOKEN")
    if not dry_run:
        for var in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID",
                     "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME"):
            if not os.environ.get(var):
                missing.append(var)
    return missing


def create_backups() -> dict:
    """Create timestamped backups of data files. Returns backup paths."""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    backups = {}
    for filename in ("identities.json", "photo_index.json"):
        src = DATA_DIR / filename
        if src.exists():
            dest = BACKUP_DIR / f"{filename}.{timestamp}.bak"
            shutil.copy2(src, dest)
            backups[filename] = dest
            print(f"  Backed up: {filename} -> {dest.name}")

    return backups


def step_backup(interactive: bool) -> dict | None:
    """Step 1: Create pre-flight backups."""
    print_step(1, 9, "Creating pre-flight backups")
    backups = create_backups()
    if not backups:
        print("  WARNING: No data files found to back up.")
    return backups


def step_download(interactive: bool) -> int:
    """Step 2: Download staged photos. Returns count downloaded."""
    print_step(2, 9, "Downloading staged photos from production")

    result = run_script(
        ["scripts/download_staged.py", "--dest", str(PENDING_DIR)],
        "Download staged photos",
    )
    if result.returncode != 0:
        return -1

    photo_count = count_photos_in_dir(PENDING_DIR)
    if photo_count == 0:
        print("  No photos to process. Pipeline complete (nothing to do).")
    else:
        print(f"\n  {photo_count} photo(s) ready for processing in {PENDING_DIR}/")
    return photo_count


def step_ml_processing(interactive: bool) -> subprocess.CompletedProcess:
    """Step 3: Run face detection and embedding generation."""
    print_step(3, 9, "Running face detection (ML processing)")

    job_id = f"staged-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    # Check for metadata to get source/collection labels
    extra_args = []
    metadata_file = PENDING_DIR / "_metadata.json"
    if metadata_file.exists():
        try:
            with open(metadata_file) as f:
                meta = json.load(f)
            source = meta.get("source", "")
            collection = meta.get("collection", "")
            if source:
                extra_args.extend(["--source", source])
                print(f"  Source from metadata: {source}")
            if collection:
                extra_args.extend(["--collection", collection])
                print(f"  Collection from metadata: {collection}")
        except (json.JSONDecodeError, KeyError):
            pass

    args = [
        "-m", "core.ingest_inbox",
        "--directory", str(PENDING_DIR),
        "--job-id", job_id,
    ] + extra_args

    result = run_script(args, "Face detection")
    return result


def step_grouping(interactive: bool) -> subprocess.CompletedProcess:
    """Step 4: Group similar inbox faces into clusters (actual merges)."""
    print_step(4, 9, "Grouping similar inbox faces into clusters")

    result = run_script(
        ["scripts/group_inbox_faces.py", "--execute"],
        "Inbox face grouping",
    )
    return result


def step_auto_cluster(interactive: bool) -> subprocess.CompletedProcess:
    """Step 5: Run two-tier auto-clustering (AD-179).

    Tier 1 (distance < 0.85): auto-adds face as candidate on confirmed identity.
    Tier 2 (0.85 <= distance < 1.10): logs as suggestion for Discoveries UI.
    Also runs dedup to remove inbox identities that duplicate confirmed faces.
    """
    print_step(5, 9, "Running auto-clustering (dedup + Tier 1/Tier 2)")

    result = run_script(
        ["scripts/backfill_auto_cluster.py", "--execute"],
        "Auto-clustering",
    )
    return result


def step_clustering(interactive: bool) -> subprocess.CompletedProcess:
    """Step 6: Run clustering dry-run. ALWAYS pauses for review."""
    print_step(6, 9, "Running face clustering (proposals)")

    result = run_script(
        ["scripts/cluster_new_faces.py", "--dry-run"],
        "Face clustering",
    )
    if result.returncode != 0:
        return result

    print()
    print("  Review the clustering proposals above.")
    print("  These are PROPOSED matches — they will NOT be auto-applied.")
    print("  You can review and confirm them in the web UI after deployment.")
    print()

    if not prompt_continue("Continue with upload and deployment?"):
        print("\n  Pipeline paused. Your data and backups are safe.")
        print("  Re-run without --dry-run to resume from here.")
        sys.exit(0)

    return result


def step_upload_r2(interactive: bool) -> subprocess.CompletedProcess:
    """Step 7: Upload photos and crops to R2."""
    print_step(7, 9, "Uploading photos and crops to R2")

    if interactive and not prompt_continue("Upload to R2?"):
        print("  Skipped R2 upload.")
        return subprocess.CompletedProcess(args=[], returncode=1)

    result = run_script(
        ["scripts/upload_to_r2.py", "--execute"],
        "R2 upload",
    )
    return result


def step_push_production(interactive: bool) -> subprocess.CompletedProcess:
    """Step 8: Push updated data to production."""
    print_step(8, 9, "Pushing data to production")

    if interactive and not prompt_continue("Push data to production?"):
        print("  Skipped production push.")
        return subprocess.CompletedProcess(args=[], returncode=1)

    result = run_script(
        ["scripts/push_to_production.py"],
        "Push to production",
    )
    return result


def print_summary(
    before_ids: dict,
    before_photos: int,
    photo_count: int,
    backups: dict,
):
    """Print pipeline completion summary."""
    after_ids = count_identities(DATA_DIR / "identities.json")
    after_photos = count_photos(DATA_DIR / "photo_index.json")

    print()
    print("=" * 60)
    print("  Pipeline Complete!")
    print("=" * 60)
    print()
    print(f"  Downloaded:    {photo_count} photo(s)")
    print(f"  Identities:    {before_ids.get('total', '?')} -> {after_ids.get('total', '?')}")
    print(f"  Photos:        {before_photos} -> {after_photos}")
    print(f"  Confirmed:     {before_ids.get('CONFIRMED', 0)}")
    print(f"  Backups:       {len(backups)} file(s) in {BACKUP_DIR}/")
    print()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="List available staged batches.")
    parser.add_argument("--auto", action="store_true", help="Deprecated; bulk publication is closed.")
    args = parser.parse_args()
    if not args.dry_run:
        parser.error("Bulk publication is closed. Use the named-batch recovery runbook.")
    missing = check_env_vars(dry_run=True)
    if missing:
        parser.error(f"Missing environment variables: {', '.join(missing)}")
    result = run_script(["scripts/download_staged.py", "--dry-run"], "List staged jobs")
    sys.exit(result.returncode)

if __name__ == "__main__":
    main()
