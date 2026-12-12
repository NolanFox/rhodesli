#!/usr/bin/env python3
"""Legacy daily snapshots. Choose --dry-run, --upload-only or --prune.

--prune uploads and verifies a fresh daily set before expiring old daily keys.
Use backup_volume_to_r2.py for multiple snapshots on the same UTC day.
"""

import argparse
import hashlib
import os
import sys
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add project root for imports
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from scripts import backup_volume_to_r2 as volume

BACKUP_FILES = volume.BACKUP_FILES
# Bind the two legacy helper calls to one upload in this execution context.
_pending_upload = ContextVar("daily_upload", default=None)

MAX_BACKUP_AGE_DAYS = 30


def get_r2_client():
    """Create boto3 client for R2."""
    try:
        import boto3
    except ImportError:
        print("ERROR: boto3 is required. Install with: pip install boto3")
        sys.exit(1)

    account_id = os.getenv("R2_ACCOUNT_ID")
    access_key = os.getenv("R2_ACCESS_KEY_ID")
    secret_key = os.getenv("R2_SECRET_ACCESS_KEY")

    missing = []
    if not account_id:
        missing.append("R2_ACCOUNT_ID")
    if not access_key:
        missing.append("R2_ACCESS_KEY_ID")
    if not secret_key:
        missing.append("R2_SECRET_ACCESS_KEY")

    if missing:
        raise EnvironmentError(f"Missing required environment variables: {', '.join(missing)}")

    endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"

    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )


def get_bucket_name():
    """Get R2 bucket name from environment."""
    bucket_name = os.getenv("R2_BUCKET_NAME")
    if not bucket_name:
        raise EnvironmentError("Missing required environment variable: R2_BUCKET_NAME")
    return bucket_name


def backup_files(client, bucket: str, data_dir: Path, dry_run: bool = True) -> tuple[int, int]:
    """Validate the entire input before any PUT. Never replace a daily object."""
    _pending_upload.set(None)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    names = [name for _, name in volume.get_files_to_backup(data_dir)]
    skipped = len(BACKUP_FILES) - len(names)
    for name in BACKUP_FILES:
        if name not in names:
            print(f"  WARNING: {name} missing")
    if not names:
        return 0, skipped
    with volume._source_directory(data_dir) as directory:
        contents = {name: volume._read_input(directory, name) for name in names}
    if dry_run:
        for name in names:
            print(f"  Would upload {name}")
        return len(names), skipped
    if not {"identities.json", "photo_index.json"} <= set(names):
        raise ValueError("Both registries are required")
    if volume._listed_keys(client, bucket, today):
        raise ValueError("Daily backup already exists")
    entries = {name: volume.file_integrity(data) for name, data in contents.items()}
    manifest = volume.volume_manifest(today, entries)
    for name, data in contents.items():
        response = client.put_object(
            Bucket=bucket,
            Key=volume.get_backup_key(today, name),
            Body=data,
            IfNoneMatch="*",
            Metadata={volume.MANIFEST_KEY: manifest},
        )
        volume._check_response(response)
    if not skipped:
        _pending_upload.set((client, bucket, today, entries))
    return len(names), skipped


def _verify_upload(client, bucket):
    proof = _pending_upload.get()
    _pending_upload.set(None)
    if not proof or proof[0] is not client or proof[1] != bucket:
        raise ValueError("A new complete daily upload is required")
    _, _, day, entries = proof
    volume._verify_generation(client, bucket, day, entries, volume._StorageTimes())
    manifest = volume.volume_manifest(day, entries)
    volume.print_verified_receipt({"generation": day, "manifest_sha256": hashlib.sha256(manifest.encode()).hexdigest()})
    return day


def list_backup_dates(client, bucket: str) -> list[str]:
    """
    List all backup dates in R2 (YYYY-MM-DD format).

    Returns sorted list of date strings.
    """
    dates = set()
    paginator = client.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket, Prefix="backups/", Delimiter="/"):
        volume._check_response(page)
        for prefix_info in page.get("CommonPrefixes", []):
            # prefix_info["Prefix"] is like "backups/2026-03-07/"
            prefix = prefix_info["Prefix"]
            parts = prefix.strip("/").split("/")
            if len(parts) == 2 and prefix == f"backups/{parts[1]}/":
                dates.add(parts[1])

    return sorted(dates)


def prune_old_backups(client, bucket: str, dry_run: bool = True) -> int:
    """Explicit retention requires a complete read-back of this invocation's upload."""
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=MAX_BACKUP_AGE_DAYS)).strftime("%Y-%m-%d")
    expired = [
        d for d in list_backup_dates(client, bucket) if len(d) == 10 and volume.valid_generation(d) and d < cutoff
    ]
    if dry_run:
        for day in expired:
            print(f"  Would prune {day}")
        return len(expired)
    if not expired and not _pending_upload.get():
        return 0
    replacement = _verify_upload(client, bucket)
    if replacement != now.strftime("%Y-%m-%d"):
        raise ValueError("Daily backup date changed during upload")
    plan = []
    for day in expired:
        keys = []
        prefix = f"backups/{day}/"
        allowed = {prefix + name for name in BACKUP_FILES}
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            volume._check_response(page)
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key not in allowed:
                    raise ValueError("Unexpected daily backup key")
                allowed.remove(key)
                keys.append({"Key": key})
        if not keys:
            raise ValueError("Missing daily backup objects")
        plan.append(keys)
    for keys in plan:
        volume._check_response(client.delete_objects(Bucket=bucket, Delete={"Objects": keys}))
    return len(expired)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--upload-only", action="store_true")
    mode.add_argument("--prune", action="store_true", help="Upload, verify, then prune expired daily sets")
    parser.add_argument("--data-dir", type=Path, default=Path(os.getenv("DATA_DIR", "data/")))
    _pending_upload.set(None)
    args = parser.parse_args()
    root = project_root / args.data_dir
    try:
        if len(volume.get_files_to_backup(root)) != len(BACKUP_FILES):
            raise ValueError("Incomplete daily backup input")
        bucket = client = None
        if not args.dry_run:
            bucket, client = get_bucket_name(), get_r2_client()
        count, skipped = backup_files(client, bucket, root, args.dry_run)
        if skipped or count != len(BACKUP_FILES):
            raise ValueError("Incomplete daily backup")
        if args.prune:
            prune_old_backups(client, bucket, dry_run=False)
        elif args.upload_only:
            _verify_upload(client, bucket)
    except Exception as exc:
        sys.exit(f"Daily backup failed ({type(exc).__name__})")


if __name__ == "__main__":
    main()
