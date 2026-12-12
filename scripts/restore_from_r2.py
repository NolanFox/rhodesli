#!/usr/bin/env python3
"""
Restore data files from Cloudflare R2 backup.

Lists available backup dates and restores a specific backup to the data directory.
Volume generations require all five files and a matching manifest on each.
Historical daily backups may contain a subset. Only --allow-unverified permits
recovery of a daily set without metadata. The last stdout line of a restore
attempt is a JSON report with separate counts for each outcome.

Run with other volume writers and readers stopped. Individual renames do not
publish the set atomically. A failed publication rolls back. After a crash,
use --recover offline or let the next restore recover before fetching anything.
Leave .restore-from-r2 in place until recovery finishes. Confirmed override
attempts write a private receipt beside the data directory, in
.<directory>.restore-receipts/, including when verification or recovery fails.

Usage:
    # List available backups
    python scripts/restore_from_r2.py --list

    # Recover an interrupted restore locally, without R2 access
    python scripts/restore_from_r2.py --recover --data-dir /data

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
import fcntl
import hashlib
import json
import os
import stat
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

# Add project root for imports
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Reuse R2 client setup from backup script
from scripts.backup_to_r2 import get_bucket_name, get_r2_client
from scripts.backup_validation import validate_member
from scripts.backup_volume_to_r2 import (
    BACKUP_FILES,
    MANIFEST_KEY,
    file_integrity,
    get_backup_key,
    list_backup_dates,
    valid_generation,
    volume_manifest,
)


@dataclass
class RestoreReport:
    date: str
    status: str = "failed"
    verification: str = "none"
    restored_verified: int = 0
    restored_unverified: int = 0
    pinned: bool = False

    def record(self, outcome: "RestoreReport") -> None:
        self.status = outcome.status
        self.verification = outcome.verification
        self.restored_verified = outcome.restored_verified
        self.restored_unverified = outcome.restored_unverified
        self.pinned = outcome.pinned


def _is_daily_backup(date_str: str) -> bool:
    """Only the historical daily root permits subsets or pre-manifest recovery."""
    return get_backup_key(date_str, "") == f"backups/{date_str}/"


def _listed_files(client, bucket: str, date_str: str, *, strict_keys: bool) -> dict[str, int]:
    """Only exact keys may select a local filename. Never flatten a remote path."""
    if not valid_generation(date_str):
        raise ValueError("Invalid backup date or generation")

    allowed = {get_backup_key(date_str, name): name for name in BACKUP_FILES}
    sizes = {}
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=get_backup_key(date_str, "")):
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
) -> tuple[bool, dict]:
    """Validate the bytes on disk, including explicitly allowed legacy files."""
    if not _is_daily_backup(date_str):
        if sizes.keys() != set(BACKUP_FILES):
            raise ValueError("Volume generation must contain all five backup files")
        allow_unverified = False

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
            content = body.read()
            _directory(stage)
            if _regular(path) is not None:
                raise ValueError("Unexpected staged file")
            written = path.write_bytes(content)
            del content
            if written != size:
                raise ValueError(f"Length mismatch for {name}")
        data = path.read_bytes()
        if not data or len(data) != size:
            raise ValueError(f"Empty or incomplete staged file: {name}")
        validate_member(name, data)
        entries[name] = file_integrity(data)
        del data

    if manifest is None:
        if not entries or not allow_unverified:
            raise ValueError("No legacy snapshot to restore")
        return False, entries
    if manifest != volume_manifest(date_str, entries):
        raise ValueError("Backup date, membership, length or SHA-256 mismatch")
    return True, entries


_WORK = ".restore-from-r2"
_MARKER = "journal.json"


@dataclass
class _Journal:
    date: str
    allow_unverified: bool
    attempt: str = field(default_factory=lambda: uuid4().hex)
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: str = "preparing"
    verification: str = "none"
    # For each allowed name, original digest (None means absent) and staged digest.
    files: dict = field(default_factory=dict)
    error: str | None = None
    pinned: bool = False

    def report(self) -> RestoreReport:
        count = len(self.files) if self.status == "complete" else 0
        return RestoreReport(
            self.date,
            self.status,
            self.verification,
            count if self.verification == "verified" else 0,
            count if self.verification == "unverified" else 0,
            pinned=self.pinned,
        )


def _sync(directory: Path) -> None:
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _directory(path: Path, *, create=False) -> None:
    # Walk the supplied spelling before resolving anything, including before mkdir.
    for part in (*reversed(path.parents), path):
        try:
            mode = part.lstat().st_mode
        except FileNotFoundError:
            if not create:
                raise
            part.mkdir(mode=0o700)
            _sync(part.parent)
        else:
            if not stat.S_ISDIR(mode):
                raise ValueError("Refusing a symlink or non-directory in restore path")


def _regular(path: Path) -> os.stat_result | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Unsafe restore file: {path.name}")
    return info


@contextmanager
def _locked(root: Path):
    _directory(root, create=True)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)


def _check_location(root: Path, fd: int) -> None:
    _directory(root)
    if not os.path.samestat(root.lstat(), os.fstat(fd)):
        raise ValueError("Restore directory changed during operation")


def _store(path: Path, record: dict) -> None:
    """Persist a complete record before taking any action that depends on it."""
    temp = path.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    with temp.open("x", encoding="utf-8") as out:
        os.fchmod(out.fileno(), 0o600)
        json.dump(record, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, path)
    _sync(path.parent)


def _receipt(root: Path, journal: _Journal) -> None:
    if journal.allow_unverified:
        directory = root.parent / f".{root.name}.restore-receipts"
        _directory(directory, create=True)
        record = asdict(journal.report())
        record.update(
            allow_unverified=True,
            attempt=journal.attempt,
            error=journal.error,
            started_at=journal.started_at,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        _store(directory / f"{journal.attempt}.json", record)


def _digest(path: Path) -> str | None:
    if _regular(path) is None:
        return None
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _prepare(root: Path, entries: dict, journal: _Journal) -> None:
    stage = root / _WORK
    for name, entry in entries.items():
        dest, new = root / name, stage / name
        old = stage / f"old-{name}"
        info = _regular(dest)
        if _regular(new) is None:
            raise ValueError(f"Missing staged file for {name}")
        if info is not None:
            # Pin the original inode, including permissions, on the same filesystem.
            os.link(dest, old, follow_symlinks=False)
            with old.open("rb") as stream:
                os.fsync(stream.fileno())
        with new.open("rb") as stream:
            if info is not None:
                os.fchmod(stream.fileno(), info.st_mode & 0o777)
            os.fsync(stream.fileno())
        journal.files[name] = [_digest(old), entry["sha256"]]

    # The synced stage now contains the entire undo set, even for a crash
    # between a successful rename and the next Python instruction.
    journal.status = "publishing"
    _store(stage / _MARKER, asdict(journal))


def _rollback(root: Path, journal: _Journal) -> None:
    stage = root / _WORK
    for name, (before, after) in reversed(journal.files.items()):
        dest = root / name
        current = _digest(dest)
        if current == before:
            continue  # untouched, or already rolled back by an earlier recovery
        if current is not None and current != after:
            raise RuntimeError(f"Refusing to overwrite an unrelated change to {name}")
        if before is None:
            dest.unlink()
        else:
            old = stage / f"old-{name}"
            if _digest(old) != before:
                raise RuntimeError(f"Missing or damaged rollback file for {name}")
            # Keep the pinned copy until the rollback itself is durable.
            undo = stage / name
            undo.unlink(missing_ok=True)
            os.link(old, undo, follow_symlinks=False)
            os.replace(undo, dest)
    _sync(root)
    _sync(stage)


def _load_journal(path: Path) -> _Journal:
    record = json.loads(path.read_bytes())
    if isinstance(record, dict):
        record.setdefault("pinned", False)  # Earlier journals recorded no pin evidence.
    if not isinstance(record, dict) or record.keys() != {f.name for f in fields(_Journal)}:
        raise ValueError("Incomplete restore journal")
    journal = _Journal(**record)
    if (
        not valid_generation(journal.date)
        or type(journal.pinned) is not bool
        or (journal.pinned and journal.verification != "verified")
        or type(journal.allow_unverified) is not bool
        or not isinstance(journal.attempt, str)
        or len(journal.attempt) != 32
        or any(c not in "0123456789abcdef" for c in journal.attempt)
        or journal.status not in {"preparing", "publishing", "complete", "rolled_back", "failed"}
        or journal.verification not in {"none", "verified", "unverified"}
        or (journal.verification == "unverified" and not journal.allow_unverified)
        or not isinstance(journal.files, dict)
        or not journal.files.keys() <= set(BACKUP_FILES)
    ):
        raise ValueError("Invalid restore journal")
    if journal.status in {"publishing", "complete", "rolled_back"}:
        if not journal.files or journal.verification == "none":
            raise ValueError("Incomplete restore journal")
        for digests in journal.files.values():
            if not isinstance(digests, list) or len(digests) != 2:
                raise ValueError("Invalid restore journal entry")
            before, after = digests
            for digest in ([after] if before is None else [before, after]):
                if not isinstance(digest, str) or len(digest) != 64 or len(bytes.fromhex(digest)) != 32:
                    raise ValueError("Invalid restore digest")
    elif journal.files or journal.verification != "none":
        raise ValueError("Unexpected restore journal entries")
    return journal


def _finish(root: Path, fd: int, error: str = "Interrupted") -> RestoreReport | None:
    """Replay the on-disk decision. Safe to repeat after an interrupted rollback or cleanup."""
    _check_location(root, fd)
    stage = root / _WORK
    try:
        _directory(stage)
    except FileNotFoundError:
        return None
    marker = stage / _MARKER
    journal = None
    names = {item.name for item in stage.iterdir()}
    allowed = {_MARKER, marker.with_suffix(".tmp").name}
    if _regular(marker) is not None:
        journal = _load_journal(marker)
        allowed.update(BACKUP_FILES)
        allowed.update(f"old-{name}" for name in BACKUP_FILES)
        if not names <= allowed:
            raise ValueError("Unexpected restore journal contents")
        if journal.status in {"preparing", "publishing"}:
            journal.error = error
            if journal.status == "publishing":
                try:
                    _rollback(root, journal)
                except BaseException as exc:
                    journal.status = "recovery_required"
                    journal.error = type(exc).__name__
                    _receipt(root, journal)
                    raise
                journal.status = "rolled_back"
            else:
                journal.status = "failed"
            _store(marker, asdict(journal))
        else:
            # A previous writer may have stopped between rename and directory sync.
            _sync(stage)
        # A durable terminal decision must precede removal of any undo material.
        _receipt(root, journal)
        for name in BACKUP_FILES:
            (stage / name).unlink(missing_ok=True)
            (stage / f"old-{name}").unlink(missing_ok=True)
        _sync(stage)
        marker.unlink()
    elif not names <= allowed:
        raise ValueError("Missing restore journal, refusing to discard recovery files")
    # An empty stage can be left by a crash during creation or final removal.
    marker.with_suffix(".tmp").unlink(missing_ok=True)
    stage.rmdir()
    _sync(root)
    return journal.report() if journal else None


def recover_restore(data_dir: Path) -> RestoreReport | None:
    """Recover the pending local operation without contacting the backup provider."""
    root = data_dir.absolute()
    try:
        _directory(root)
    except FileNotFoundError:
        return None
    with _locked(root) as fd:
        return _finish(root, fd)


def restore_backup(client, bucket: str, date_str: str, data_dir: Path, *, manifest_sha256: str | None = None) -> int:
    """Return verified replacements only. Legacy recovery requires explicit CLI opt-in."""
    report = RestoreReport(date_str)
    _restore_snapshot(client, bucket, report, data_dir, allow_unverified=False, manifest_sha256=manifest_sha256)
    return report.restored_verified


def _restore_snapshot(client, bucket: str, report: RestoreReport, data_dir: Path, *, allow_unverified: bool, manifest_sha256: str | None = None) -> None:
    _restore(lambda: (client, bucket), report, data_dir, allow_unverified=allow_unverified,
             manifest_sha256=manifest_sha256)


@contextmanager
def _transaction(root: Path, fd: int, report: RestoreReport, journal: _Journal):
    """Use the durable decision even when interrupted just after a rename."""
    report.status = "recovery_required"
    recovered = _finish(root, fd)
    if recovered:
        print(f"Recovered previous restore: {recovered.status}", file=sys.stderr)
    report.status = "failed"
    stage = root / _WORK
    stage.mkdir(mode=0o700)
    try:
        os.fsync(fd)
        _store(stage / _MARKER, asdict(journal))
        _receipt(root, journal)
        yield stage
        os.fsync(fd)
        _sync(stage)
        journal.status = "complete"
        _store(stage / _MARKER, asdict(journal))
    except BaseException as exc:
        report.status = "recovery_required"
        try:
            result = _finish(root, fd, type(exc).__name__)
        except BaseException as recovery_error:
            if not isinstance(exc, Exception):
                print("Keep the journal and run --recover.", file=sys.stderr)
                raise exc from recovery_error
            raise
        if result:
            report.record(result)
        else:
            report.status = "failed"
        raise

    report.status = "recovery_required"
    result = _finish(root, fd)
    if not result or result.status != "complete":
        raise RuntimeError("Missing restore commit record")
    report.record(result)


def _restore(source, report: RestoreReport, data_dir: Path, *, allow_unverified: bool, manifest_sha256: str | None = None) -> None:
    """Hold the destination lock from recovery through receipt and cleanup."""
    root = data_dir.absolute()
    journal = _Journal(report.date, allow_unverified)
    replaced = 0
    try:
        if not valid_generation(report.date):
            raise ValueError("Invalid backup date or generation")
        with _locked(root) as fd, _transaction(root, fd, report, journal) as stage:
            client, bucket = source()
            sizes = _listed_files(client, bucket, report.date, strict_keys=allow_unverified)
            if not sizes:
                raise ValueError("No backup files found")
            for name in sizes:
                _regular(root / name)
            verified, entries = _stage_snapshot(
                client, bucket, report.date, sizes, stage, allow_unverified=allow_unverified
            )
            if manifest_sha256 is not None:
                digest = hashlib.sha256(volume_manifest(report.date, entries).encode()).hexdigest()
                if not verified or digest != manifest_sha256.lower():
                    raise ValueError("Snapshot does not match the separately retained manifest digest")
                journal.pinned = True
            journal.verification = "verified" if verified else "unverified"
            if not verified:
                print(
                    "WARNING: UNVERIFIED legacy restore. No manifest is available to check "
                    "file integrity or snapshot completeness. Existing files may be overwritten.",
                    file=sys.stderr,
                    flush=True,
                )
            _check_location(root, fd)
            _directory(stage)
            _prepare(root, entries, journal)
            for name in sizes:
                _check_location(root, fd)
                _directory(stage)
                dest = root / name
                before, after = journal.files[name]
                if _digest(dest) != before or _digest(stage / name) != after:
                    raise RuntimeError(f"File changed before publishing {name}")
                (stage / name).replace(dest)
                replaced += 1
    except Exception as exc:
        if report.status == "recovery_required":
            raise RuntimeError("Restore recovery required. Keep the journal and run --recover.") from exc
        if replaced:
            raise RuntimeError(f"Restore interrupted after {replaced} replacement(s): {report.status}") from exc
        print(f"  ERROR restoring backup: {exc}")
        return

    for name, size in sizes.items():
        print(f"  Restored ({report.verification}): {name} ({size / 1024:.1f} KB) -> {root / name}")


def _cli_source(date_str: str):
    bucket = get_bucket_name()
    client = get_r2_client()
    dates = list_backup_dates(client, bucket)
    if date_str not in dates:
        if dates:
            print(f"Available dates: {', '.join(dates[-5:])}")
        raise ValueError(f"No backup found for date {date_str}")
    return client, bucket


def main():
    parser = argparse.ArgumentParser(
        description="Restore R2 volume backups with manifest verification.", allow_abbrev=False
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--list",
        action="store_true",
        help="List available backup dates without restoring",
    )
    mode.add_argument(
        "--date",
        type=str,
        help="Backup date (YYYY-MM-DD) or exact generation returned by --list",
    )
    mode.add_argument(
        "--recover",
        action="store_true",
        help="Finish recovery of a pending local restore without contacting R2",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip confirmation prompt",
    )
    parser.add_argument(
        "--manifest-sha256",
        help="Require the SHA-256 from a trusted backup receipt retained outside the storage bucket",
    )
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help="Allow a daily backup only if every object lacks metadata. Integrity and completeness cannot be verified.",
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default=None,
        help="Path to data directory (default: DATA_DIR env var or data/)",
    )

    args = parser.parse_args()

    if args.manifest_sha256 is not None and (args.list or args.recover or args.allow_unverified):
        parser.error("--manifest-sha256 requires a verified restore with --date")

    if args.list:
        try:
            bucket = get_bucket_name()
            dates = list_backup_dates(get_r2_client(), bucket)
        except EnvironmentError as exc:
            sys.exit(f"ERROR: {exc}")
        if not dates:
            print("No backups found.")
        else:
            print(f"Available backups ({len(dates)}):")
            for d in dates:
                print(f"  {d}")
        return

    data_dir = Path(args.data_dir or os.getenv("DATA_DIR", "data/"))
    if not data_dir.is_absolute():
        data_dir = project_root / data_dir

    if args.recover:
        print(f"Recovering interrupted restore in {data_dir}")
    else:
        print(f"Restoring backup from {args.date} to {data_dir}")
    if not args.yes and input("This may overwrite existing files. Continue? [y/N] ").lower() != "y":
        print("Aborted.")
        return

    if args.recover:
        try:
            result = recover_restore(data_dir)
        except Exception as exc:
            sys.exit(f"ERROR: Recovery failed. Preserve the journal: {exc}")
        print(json.dumps(asdict(result) if result else {"status": "nothing_pending"}))
        return

    report = RestoreReport(args.date)
    try:
        _restore(lambda: _cli_source(args.date), report, data_dir, allow_unverified=args.allow_unverified,
                 manifest_sha256=args.manifest_sha256)
    except RuntimeError as exc:
        sys.exit(f"ERROR: {exc}")
    finally:
        print(json.dumps(asdict(report)))
    if report.status != "complete":
        sys.exit(1)


if __name__ == "__main__":
    main()
