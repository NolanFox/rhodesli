#!/usr/bin/env python3
"""
Restore data files from Cloudflare R2 backup.

Lists available backup dates and restores a specific backup to the data directory.
Restores require a matching volume manifest by default. Only --allow-unverified
permits recovery of an entire legacy set without metadata. The last stdout line
of a restore attempt is a JSON report with separate counts for each outcome.

Usage:
    # List available backups
    python scripts/restore_from_r2.py --list

    # Restore a specific backup
    python scripts/restore_from_r2.py --date 2026-03-07

    # Restore without confirmation prompt
    python scripts/restore_from_r2.py --date 2026-03-07 --yes

    # Restore to custom directory
    python scripts/restore_from_r2.py --date 2026-03-07 --data-dir /data

    # Recover a pre-manifest backup without integrity guarantees
    python scripts/restore_from_r2.py --date 2026-03-07 --allow-unverified

Required environment variables:
    R2_ACCOUNT_ID        - Cloudflare account ID
    R2_ACCESS_KEY_ID     - R2 API token access key
    R2_SECRET_ACCESS_KEY - R2 API token secret
    R2_BUCKET_NAME       - Name of the R2 bucket

Optional:
    DATA_DIR             - Path to data directory (default: data/)
"""

import argparse
import json
import os
import sys
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

# Add project root for imports
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Reuse R2 client setup from backup script
from scripts.backup_to_r2 import get_bucket_name, get_r2_client, list_backup_dates
from scripts.backup_volume_to_r2 import (
    BACKUP_FILES,
    BACKUP_PREFIX,
    MANIFEST_KEY,
    file_integrity,
    get_backup_key,
    volume_manifest,
)


@dataclass
class RestoreReport:
    date: str
    status: str = "failed"
    verification: str = "none"
    restored_verified: int = 0
    restored_unverified: int = 0


def _listed_files(client, bucket: str, date_str: str, *, strict_keys: bool) -> dict[str, int]:
    """Only exact keys may select a local filename. Never flatten a remote path."""
    if date.fromisoformat(date_str).isoformat() != date_str:
        raise ValueError("Expected a YYYY-MM-DD backup date")

    allowed = {get_backup_key(date_str, name): name for name in BACKUP_FILES}
    sizes = {}
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=f"{BACKUP_PREFIX}/{date_str}/"):
        for obj in page.get("Contents", []):
            name = allowed.get(obj["Key"])
            if name is None:
                if strict_keys:
                    raise ValueError("Unexpected key in backup listing")
                continue
            if name in sizes:
                raise ValueError(f"Duplicate backup entry for {name}")
            sizes[name] = obj["Size"]
    return sizes


def _stage_snapshot(
    client, bucket: str, date_str: str, sizes: dict[str, int], stage: Path, *, allow_unverified: bool
) -> bool:
    """Return True for a verified snapshot or False for an explicitly allowed legacy set."""
    manifest = None
    entries = {}
    for index, (name, size) in enumerate(sizes.items()):
        response = client.get_object(Bucket=bucket, Key=get_backup_key(date_str, name))
        path = stage / name
        with closing(response["Body"]) as body:
            # The old uploader supplied no metadata. Never downgrade malformed,
            # incomplete or unknown metadata to a legacy restore.
            metadata = response.get("Metadata", {})
            if not isinstance(metadata, dict) or response.get("MissingMeta", 0):
                raise ValueError(f"Invalid or incomplete backup metadata for {name}")
            expected = metadata.get(MANIFEST_KEY)
            if not metadata:
                if not allow_unverified:
                    raise ValueError(f"Unverified backup for {name} (missing volume manifest)")
            elif not isinstance(expected, str) or not expected:
                raise ValueError(f"Invalid volume manifest for {name}")
            if index and expected != manifest:
                raise ValueError("Backup objects have different manifests")
            manifest = expected
            if response.get("ContentLength", size) != size:
                raise ValueError(f"Listed and downloaded lengths disagree for {name}")
            written = path.write_bytes(body.read())
            if written != size:
                raise ValueError(f"Length mismatch for {name}")
        if manifest is not None:
            entries[name] = file_integrity(path.read_bytes())

    if manifest is None:
        return False
    if manifest != volume_manifest(date_str, entries):
        raise ValueError("Backup date, membership, length or SHA-256 mismatch")
    return True


def restore_backup(client, bucket: str, date_str: str, data_dir: Path) -> int:
    """Return verified replacements only. Legacy recovery requires explicit CLI opt-in."""
    report = RestoreReport(date_str)
    _restore_snapshot(client, bucket, report, data_dir, allow_unverified=False)
    return report.restored_verified


def _restore_snapshot(client, bucket: str, report: RestoreReport, data_dir: Path, *, allow_unverified: bool) -> None:
    """Stage the whole set first. Each replacement is atomic, but the group is not."""
    date_str = report.date
    try:
        sizes = _listed_files(client, bucket, date_str, strict_keys=allow_unverified)
        if not sizes:
            return
        if data_dir.is_symlink():
            raise ValueError("Refusing a symlink destination directory")
        data_dir.mkdir(parents=True, exist_ok=True)
        for name in sizes:
            dest = data_dir / name
            if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                raise ValueError(f"Unsafe destination for {name}")

        with TemporaryDirectory(dir=data_dir) as tmp:
            stage = Path(tmp)
            verified = _stage_snapshot(client, bucket, date_str, sizes, stage, allow_unverified=allow_unverified)
            report.verification = "verified" if verified else "unverified"
            if not verified:
                print(
                    "WARNING: UNVERIFIED legacy restore. No manifest is available to check "
                    "file integrity or snapshot completeness. Existing files may be overwritten.",
                    file=sys.stderr,
                    flush=True,
                )
            for name in sizes:
                dest = data_dir / name
                if dest.exists():
                    (stage / name).chmod(dest.stat().st_mode & 0o777)
            for name, size in sizes.items():
                dest = data_dir / name
                (stage / name).replace(dest)
                if verified:
                    report.restored_verified += 1
                else:
                    report.restored_unverified += 1
                print(f"  Restored ({report.verification}): {name} ({size / 1024:.1f} KB) -> {dest}")
        report.status = "complete"
    except Exception as e:
        restored = report.restored_verified + report.restored_unverified
        if restored:
            report.status = "partial"
            raise RuntimeError(f"Restore interrupted after {restored} replacement(s): {e}") from e
        print(f"  ERROR restoring backup: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Restore R2 volume backups with manifest verification.", allow_abbrev=False
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available backup dates without restoring",
    )
    parser.add_argument(
        "--date",
        type=str,
        help="Backup date to restore (YYYY-MM-DD format)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompt",
    )
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help="Allow a legacy set only if every object lacks metadata. Integrity and completeness cannot be verified.",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Path to data directory (default: DATA_DIR env var or data/)",
    )

    args = parser.parse_args()

    if not args.list and not args.date:
        parser.error("Either --list or --date is required")

    try:
        bucket = get_bucket_name()
        client = get_r2_client()
    except EnvironmentError as e:
        print(f"ERROR: {e}")
        sys.exit(1)

    if args.list:
        dates = list_backup_dates(client, bucket)
        if not dates:
            print("No backups found.")
        else:
            print(f"Available backups ({len(dates)}):")
            for d in dates:
                print(f"  {d}")
        return

    # Restore mode
    date_str = args.date

    # Verify backup exists
    dates = list_backup_dates(client, bucket)
    if date_str not in dates:
        print(f"ERROR: No backup found for date {date_str}")
        if dates:
            print(f"Available dates: {', '.join(dates[-5:])}")
        sys.exit(1)

    # Resolve data directory
    data_dir_str = args.data_dir or os.getenv("DATA_DIR", "data/")
    data_dir = Path(data_dir_str)
    if not data_dir.is_absolute():
        data_dir = project_root / data_dir

    print(f"Restoring backup from {date_str} to {data_dir}")

    if not args.yes:
        confirm = input("This will overwrite existing files. Continue? [y/N] ")
        if confirm.lower() != "y":
            print("Aborted.")
            return

    report = RestoreReport(date_str)
    try:
        _restore_snapshot(client, bucket, report, data_dir, allow_unverified=args.allow_unverified)
    except RuntimeError as e:
        sys.exit(f"ERROR: {e}")
    finally:
        print(json.dumps(asdict(report)))
    if report.status != "complete":
        sys.exit(1)


if __name__ == "__main__":
    main()
