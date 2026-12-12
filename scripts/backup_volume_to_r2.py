"""
Backup critical Railway volume data files to Cloudflare R2.

Each run writes a distinct UTC generation under volume-backups/. The old
backups/YYYY-MM-DD/ keys remain readable. Only a complete, read-back verified
generation can trigger pruning of backups older than seven days.

Railway startup uses upload-only mode. Reserve --execute for manual retention.
Dry-run by default; pass --execute to upload and prune or --upload-only to retain all history.

Usage:
    python scripts/backup_volume_to_r2.py           # dry-run
    python scripts/backup_volume_to_r2.py --execute  # upload, verify and prune
"""

import argparse
import datetime as dt
import hashlib
import json
import logging
import os
import re
import secrets
import stat
import sys
from collections.abc import Callable
from contextlib import closing, contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import monotonic

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.storage import (
    R2_BUCKET_NAME,
    _get_r2_client,
    can_write_r2,
)
from scripts.backup_validation import validate_member

logger = logging.getLogger(__name__)

# Storage configuration (mirrors init_railway_volume.py)
STORAGE_DIR = os.getenv("STORAGE_DIR")
if STORAGE_DIR:
    DATA_DIR = Path(os.path.join(STORAGE_DIR, "data"))
else:
    DATA_DIR = Path(os.getenv("DATA_DIR", "data"))

# Files to back up — critical data that lives on the Railway volume
BACKUP_FILES = [
    "identities.json",
    "photo_index.json",
    "embeddings.npy",
    "date_labels.json",
    "photo_locations.json",
]

# Legacy daily sets and immutable generations use separate roots.
BACKUP_PREFIX = "backups"
VOLUME_BACKUP_PREFIX = "volume-backups"
_GENERATION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{12}Z-[0-9a-f]{12})?")
MANIFEST_KEY = "volume-manifest-v1"

# Number of days of backups to keep
RETENTION_DAYS = 7


# An uploader's UTC clock can disagree with another's by more than retention.
# Register before the first PUT. Never hold this lock across storage I/O.
_writes_lock = Lock()
_local_writes = {}


@contextmanager
def _writing(bucket, generation):
    token = object()  # A colliding upload must not release another writer's protection.
    with _writes_lock:
        _local_writes[token] = (bucket, generation, float("inf"))
    try:
        yield
    finally:
        with _writes_lock:
            _local_writes[token] = (bucket, generation, monotonic())


def _protected_generations(bucket, retention_days):
    """Cover active writes and ones that finished while a listing was in flight."""
    window = timedelta(days=retention_days).total_seconds()
    lifetime = max(window, timedelta(days=RETENTION_DAYS).total_seconds())
    with _writes_lock:
        now = monotonic()
        protected = set()
        for token, (owner, generation, finished) in list(_local_writes.items()):
            if owner == bucket and now - finished <= window:
                protected.add(generation)
            if now - finished > lifetime:
                del _local_writes[token]
        return protected


def file_integrity(data: bytes) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def volume_manifest(date_str: str, entries: dict) -> str:
    """Canonical ASCII metadata for one snapshot. The five entries fit in one header."""
    return json.dumps({"date": date_str, "files": entries}, sort_keys=True, separators=(",", ":"))


def _generation_time(date_str: str) -> datetime:
    """Parse only canonical legacy days or UTC generations, including calendar checks."""
    if not isinstance(date_str, str) or not _GENERATION.fullmatch(date_str):
        raise ValueError("Invalid backup generation")
    timestamp, _, suffix = date_str.partition("Z-")
    fmt = "%Y-%m-%dT%H%M%S%f" if suffix else "%Y-%m-%d"
    return datetime.strptime(timestamp, fmt).replace(tzinfo=timezone.utc)


def valid_generation(date_str: str) -> bool:
    try:
        _generation_time(date_str)
    except ValueError:
        return False
    return True


def get_backup_key(date_str: str, filename: str) -> str:
    """Return an exact key, or the generation's listing prefix for an empty filename."""
    if not valid_generation(date_str):
        raise ValueError("Invalid backup generation")
    root = VOLUME_BACKUP_PREFIX if "T" in date_str else BACKUP_PREFIX
    return f"{root}/{date_str}/{filename}"


@contextmanager
def _source_directory(path: Path):
    """Walk the original path one component at a time, pinning each directory."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor or ".", flags)
    try:
        parts = path.parts[1:] if path.anchor else path.parts
        for part in parts:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        yield directory
    finally:
        os.close(directory)


def get_files_to_backup(data_dir: Path | None = None) -> list[tuple[Path, str]]:
    """Get list of (path, filename) pairs for files that exist and should be backed up.

    Args:
        data_dir: Directory containing data files. Defaults to DATA_DIR.

    Returns:
        List of (full_path, filename) tuples for files that exist.
    """
    if data_dir is None:
        data_dir = DATA_DIR

    result = []
    try:
        with _source_directory(data_dir) as directory:
            for filename in BACKUP_FILES:
                try:
                    info = os.stat(filename, dir_fd=directory, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError(f"Unsafe backup input: {filename}")
                result.append((data_dir / filename, filename))
    except FileNotFoundError:
        return []
    return result


def _check_response(response) -> None:
    """Boto normally raises on request failures. Batch deletes can also fail on HTTP 200."""
    if isinstance(response, dict):
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode", 200)
        if not 200 <= status < 300 or response.get("Error") or response.get("Errors"):
            raise RuntimeError("Object storage reported a failed request or object operation")


def _pages(client, bucket: str, prefix: str, **options):
    """Finish a paged listing or fail, never treat a truncated page as the end."""
    seen = set()
    while True:
        page = client.list_objects_v2(Bucket=bucket, Prefix=prefix, **options)
        _check_response(page)
        yield page
        if not page.get("IsTruncated", False):
            return
        token = page.get("NextContinuationToken")
        if not isinstance(token, str) or not token or token in seen:
            raise ValueError("Incomplete backup listing")
        seen.add(token)
        options["ContinuationToken"] = token


def _backup_dates(client, bucket: str, times=None) -> list[str]:
    dates = set()
    for root in (BACKUP_PREFIX, VOLUME_BACKUP_PREFIX):
        for page in _pages(client, bucket, f"{root}/", Delimiter="/"):
            if times is not None and "ResponseMetadata" in page:
                times.required = True
            for item in page.get("CommonPrefixes", []):
                prefix = item["Prefix"]
                date_str = prefix.removeprefix(f"{root}/").removesuffix("/")
                if valid_generation(date_str) and prefix == get_backup_key(date_str, ""):
                    dates.add(date_str)
    return sorted(dates)


def list_backup_dates(client, bucket: str) -> list[str]:
    """Discover candidate generations. Restore must still verify their contents."""
    try:
        return _backup_dates(client, bucket)
    except Exception as exc:
        logger.warning("Failed to list backup prefixes: %s", exc)
        return []


class _StorageTimes:
    """Use only storage timestamps from the requests already needed for verification and pruning."""

    def __init__(self):
        self.required = False
        self.modified = {}

    def observe(self, key, item):
        if "LastModified" in item:
            self.required = True
            self.modified.setdefault(key, []).append(item["LastModified"])

    def bounds(self, keys):
        stamps = []
        for key in keys:
            if key not in self.modified:
                return None
            for stamp in self.modified[key]:
                if not isinstance(stamp, dt.datetime) or stamp.utcoffset() is None:
                    return None
                stamps.append(stamp.astimezone(timezone.utc))
        return min(stamps), max(stamps)


def _listed_keys(client, bucket: str, date_str: str, times=None) -> dict:
    prefix = get_backup_key(date_str, "")
    allowed = {get_backup_key(date_str, name) for name in BACKUP_FILES}
    keys = {}
    for page in _pages(client, bucket, prefix):
        if times is not None and "ResponseMetadata" in page:
            times.required = True
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key not in allowed or key in keys:
                raise ValueError(f"Unexpected or duplicate key for {date_str}")
            keys[key] = obj.get("Size")
            if times is not None:
                times.observe(key, obj)
    return keys


def _delete_keys(client, bucket: str, keys: dict, dry_run: bool) -> int:
    if dry_run:
        print(f"  [dry-run] Would delete {len(keys)} object(s)")
    elif keys:
        response = client.delete_objects(
            Bucket=bucket,
            Delete={"Objects": [{"Key": key} for key in keys], "Quiet": True},
        )
        _check_response(response)
    return len(keys)


def delete_backup_date(client, bucket: str, date_str: str, dry_run: bool = True) -> int:
    """Explicitly remove a single named backup, never keys outside the allowlist."""
    return _delete_keys(client, bucket, _listed_keys(client, bucket, date_str), dry_run)


class _PruneFailure(RuntimeError):
    """A deletion failed after zero or more full generations were removed."""

    def __init__(self, count: int, generation: str):
        super().__init__(f"Deletion of {generation} failed or was partial after {count} completed generations")
        self.count = count


def prune_old_backups(
    client,
    bucket: str,
    retention_days: int = RETENTION_DAYS,
    dry_run: bool = True,
    *,
    generation: str | None = None,
    entries: dict | None = None,
    on_verified: Callable[[], None] | None = None,
) -> int:
    """Require a full read-back against the local hashes before any live retention work."""
    if retention_days < 0:
        raise ValueError("Negative backup retention")
    times = _StorageTimes()
    if not dry_run:
        if not generation or not valid_generation(generation) or "T" not in generation or not entries:
            raise ValueError("Refusing to prune without a new generation and its local hashes")
        _verify_generation(client, bucket, generation, entries, times)
        manifest = volume_manifest(generation, entries)
        print_verified_receipt({
            "generation": generation, "manifest_sha256": hashlib.sha256(manifest.encode()).hexdigest()
        })
        if on_verified is not None:
            on_verified()
    dates = _backup_dates(client, bucket, times)
    if not dry_run and generation not in dates:
        raise ValueError("Verified generation absent from the backup listing")

    # Anchor the cutoff to the snapshot, even if the clock jumps during upload.
    now = _generation_time(generation) if generation else datetime.now(timezone.utc)
    replacement = None
    if not dry_run:
        replacement = times.bounds(get_backup_key(generation, name) for name in BACKUP_FILES)
        if replacement is not None:
            # A fast writer cannot move the cutoff past the first stored member.
            now = min(now, replacement[0])
    cutoff = now - timedelta(days=retention_days)
    plan = {}
    for date_str in dates:
        stamp = _generation_time(date_str)
        # Date-only backups could have been taken at the end of their UTC day.
        expired = stamp < cutoff if "T" in date_str else stamp.date() < cutoff.date()
        if not expired:
            continue
        keys = _listed_keys(client, bucket, date_str, times)
        if not keys:
            raise ValueError(f"Empty backup listing for {date_str}")
        plan[date_str] = keys

    # Bare key/size listings retain calendar semantics. Once storage exposes
    # timing or service metadata, a missing or ambiguous age cannot authorize
    # live expiry. Evaluate after ALL pages so a later page cannot change policy.
    protected = _protected_generations(bucket, retention_days)
    if not dry_run and times.required and replacement is None:
        logger.warning("Skipping retention without a reliable replacement timestamp")
        return 0
    if times.required:
        for date_str, keys in plan.items():
            bounds = times.bounds(keys)
            if bounds is None or bounds[1] >= cutoff:
                protected.add(date_str)
    elif not dry_run and protected.intersection(plan):
        # Even the calendar is unsafe if it would expire a known recent write.
        logger.warning("Skipping retention due to conflicting writer clocks")
        return 0
    if not times.required:
        # A clock jump can make every external write appear expired. Don't
        # expire any timestamped set without two other unexpired generations.
        previous = {date for date in dates if "T" in date and date != generation}
        if len(previous.difference(plan)) < 2:
            protected.update(previous)
    plan = {date: keys for date, keys in plan.items() if date not in protected}

    for completed, (date_str, keys) in enumerate(plan.items()):
        try:
            count = _delete_keys(client, bucket, keys, dry_run)
        except Exception as exc:
            raise _PruneFailure(completed, date_str) from exc
        if dry_run:
            print(f"  Would prune {date_str} ({count} objects)")
        else:
            logger.info("Pruned %s (%d objects)", date_str, count)
    return len(plan)


def _reject_constant(value: str):
    raise ValueError("Non-finite JSON constant")


def _read_input(directory: int, name: str) -> bytes:
    # Discovery and opening are separate. Recheck the opened file before reading.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Unsafe backup input: {name}")
        data = source.read()
        if len(data) != info.st_size:
            raise ValueError(f"Backup input changed size: {name}")
    validate_member(name, data)
    return data


def _verify_generation(client, bucket: str, generation: str, entries: dict, times: _StorageTimes) -> None:
    """Require all configured keys, lengths, canonical metadata and actual bytes."""
    if set(entries) != set(BACKUP_FILES) or any(item["size"] <= 0 for item in entries.values()):
        raise ValueError("Incomplete local snapshot")
    manifest = volume_manifest(generation, entries)
    expected = {get_backup_key(generation, name): item["size"] for name, item in entries.items()}
    if _listed_keys(client, bucket, generation, times) != expected:
        raise ValueError("Remote generation membership or size mismatch")

    for name in BACKUP_FILES:
        key = get_backup_key(generation, name)
        response = client.get_object(Bucket=bucket, Key=key)
        with closing(response["Body"]) as body, BytesIO() as payload:
            _check_response(response)
            if "ResponseMetadata" in response:
                times.required = True
            times.observe(key, response)
            if response.get("MissingMeta", 0) or response.get("Metadata") != {MANIFEST_KEY: manifest}:
                raise ValueError(f"Remote manifest mismatch: {name}")
            if response.get("ContentLength") != entries[name]["size"]:
                raise ValueError(f"Remote length mismatch: {name}")
            digest = hashlib.sha256()
            size = 0
            while chunk := body.read(1024 * 1024):
                size += len(chunk)
                if size > entries[name]["size"]:
                    raise ValueError(f"Excess remote bytes: {name}")
                digest.update(chunk)
                payload.write(chunk)
            if {"size": size, "sha256": digest.hexdigest()} != entries[name]:
                raise ValueError(f"Remote content mismatch: {name}")
            # Direct callers may have supplied matching hashes for invalid content.
            validate_member(name, payload.getvalue())


def run_backup(dry_run: bool = True, data_dir: Path | None = None, *, upload_only: bool = False) -> dict:
    """Upload one complete snapshot. PUT counts alone do not authorize pruning."""
    result = {"uploaded": 0, "pruned": 0, "errors": [], "skipped": []}
    if not can_write_r2():
        result["errors"].append("R2 write credentials not configured")
        return result

    try:
        files = get_files_to_backup(data_dir)
        present = {name for _, name in files}
        result["skipped"] = [name for name in BACKUP_FILES if name not in present]
        if not files:
            raise ValueError("No data files found")
        if result["skipped"]:
            raise ValueError("Incomplete snapshot, missing: " + ", ".join(result["skipped"]))
        if present != set(BACKUP_FILES) or len(files) != len(BACKUP_FILES):
            raise ValueError("Unexpected or duplicate snapshot member")
        # Validate before the first PUT and hash precisely the bytes we send.
        with _source_directory(DATA_DIR if data_dir is None else data_dir) as directory:
            contents = {name: _read_input(directory, name) for _, name in files}
        generation = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S%fZ-") + secrets.token_hex(6)
        result["generation"] = generation
        entries = {name: file_integrity(data) for name, data in contents.items()}
        manifest = volume_manifest(generation, entries)
        client = _get_r2_client()
    except Exception as exc:
        result["errors"].append(f"Cannot prepare snapshot: {exc}")
        return result

    with nullcontext() if dry_run else _writing(R2_BUCKET_NAME, generation):
        return _upload_snapshot(client, contents, entries, manifest, result, dry_run, upload_only)


def _upload_snapshot(client, contents, entries, manifest, result, dry_run, upload_only):
    generation = result["generation"]
    for name, data in contents.items():
        key = get_backup_key(generation, name)
        if dry_run:
            print(f"  [dry-run] Would upload: {name} ({len(data)} bytes)")
        else:
            try:
                response = client.put_object(
                    Bucket=R2_BUCKET_NAME,
                    Key=key,
                    Body=data,
                    ContentType="application/json" if name.endswith(".json") else "application/octet-stream",
                    Metadata={MANIFEST_KEY: manifest},
                    IfNoneMatch="*",
                )
                _check_response(response)
                print(f"  Uploaded: {name} ({len(data)} bytes)")
            except Exception as exc:
                result["errors"].append(f"Upload failed: {name}: {exc}")
                continue
        result["uploaded"] += 1

    if result["errors"] or result["uploaded"] != len(BACKUP_FILES):
        return result

    def record_digest():
        result["manifest_sha256"] = hashlib.sha256(manifest.encode()).hexdigest()

    try:
        if upload_only:
            if not dry_run:
                _verify_generation(client, R2_BUCKET_NAME, generation, entries, _StorageTimes())
                print(f"  Backup complete: {result['uploaded']} file(s) verified")
                record_digest()
                print_verified_receipt(result)
            return result
        result["pruned"] = prune_old_backups(
            client,
            R2_BUCKET_NAME,
            retention_days=RETENTION_DAYS,
            dry_run=dry_run,
            generation=generation,
            entries=entries,
            on_verified=record_digest,
        )
    except _PruneFailure as exc:
        result["pruned"] = exc.count
        result["errors"].append(str(exc))
    except Exception as exc:
        result["errors"].append(f"Verification or retention failed: {exc}")
    return result


def print_verified_receipt(result):
    """Emit just the restore pin for capture outside object storage."""
    if "manifest_sha256" in result:
        print(json.dumps({k: result[k] for k in ("generation", "manifest_sha256")}), flush=True)


def main():
    parser = argparse.ArgumentParser(description="Backup Railway volume data to R2")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true", help="Upload, verify and prune expired backups")
    mode.add_argument("--upload-only", action="store_true", help="Upload and verify without retention")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    result = run_backup(dry_run=not (args.execute or args.upload_only), upload_only=args.upload_only)
    if result["errors"]:
        phase = "retention" if "manifest_sha256" in result else "upload or verification"
        logger.error("Backup reported %d error(s) during %s", len(result["errors"]), phase)
        sys.exit(1)


if __name__ == "__main__":
    main()
