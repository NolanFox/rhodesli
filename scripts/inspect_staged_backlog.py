#!/usr/bin/env python3
"""Inspect a saved staged-upload listing or an authorized local staging copy offline."""

import argparse
import hashlib
import json
import os
import re
import secrets
import stat
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from app.upload_staging import BATCH_LIMIT, FILE_LIMIT, IMAGE_FORMATS, ITEM_LIMIT


JOB_ID = re.compile(r"[0-9a-f]{8}|[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")
METADATA = "_metadata.json"
ROUTING_SIDECAR = "rhodes_inbox_slug.txt"
MEDIA_SUFFIXES = set(IMAGE_FORMATS) | {".zip"}
SNAPSHOT_SCHEMA = "rhodesli-staging-checksums/1"
REPORT_SCHEMA = "rhodesli-staging-inspection/1"
SIDECAR_LIMIT = 1024 * 1024
JSON_LIMIT = 32 * 1024 * 1024
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


@dataclass(frozen=True)
class StagedFile:
    size: int
    digest: str | None = None
    payload: bytes | None = None


class FileState(NamedTuple):
    device: int
    inode: int
    mode: int
    links: int
    size: int
    modified_ns: int
    changed_ns: int


def _absolute(path):
    if ".." in path.parts:
        raise ValueError("Traversal components are outside the staging inspection layout.")
    return path if path.is_absolute() else Path.cwd() / path


@contextmanager
def _open_directory(path):
    path = _absolute(path)
    descriptor = os.open(path.anchor, DIR_FLAGS)
    try:
        for component in path.parts[1:]:
            child = os.open(component, DIR_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def _token(file_stat):
    return FileState(
        file_stat.st_dev, file_stat.st_ino, file_stat.st_mode, file_stat.st_nlink,
        file_stat.st_size, file_stat.st_mtime_ns, file_stat.st_ctime_ns,
    )


def _entries(directory):
    return {
        name: _token(os.stat(name, dir_fd=directory, follow_symlinks=False))
        for name in sorted(os.listdir(directory))
    }


def _read_file(directory, name, expected, capture_limit):
    if not stat.S_ISREG(expected.mode) or expected.links != 1:
        raise ValueError("Only unlinked regular files are permitted in a staging inspection.")
    with os.fdopen(os.open(name, FILE_FLAGS, dir_fd=directory), "rb") as handle:
        if _token(os.fstat(handle.fileno())) != expected:
            raise ValueError("An input changed during inspection. Use a stable snapshot.")
        digest = hashlib.sha256()
        payload = bytearray() if capture_limit is not None and expected.size <= capture_limit else None
        size = 0
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
            if size > expected.size:
                raise ValueError("An input changed during inspection. Use a stable snapshot.")
            if payload is not None:
                payload.extend(chunk)
        if size != expected.size or _token(os.fstat(handle.fileno())) != expected:
            raise ValueError("An input changed during inspection. Use a stable snapshot.")
    return StagedFile(size, digest.hexdigest(), bytes(payload) if payload is not None else None)


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Repeated JSON keys are ambiguous.")
    return result


def _parse_json(payload):
    if payload is None:
        raise ValueError("A JSON input exceeded the inspection size limit.")
    return json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)


def _read_json_file(path):
    with _open_directory(path.parent) as parent:
        expected = _token(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
        if expected.size > JSON_LIMIT:
            raise ValueError("A JSON input exceeded the inspection size limit.")
        item = _read_file(parent, path.name, expected, JSON_LIMIT)
        if _token(os.stat(path.name, dir_fd=parent, follow_symlinks=False)) != expected:
            raise ValueError("An input changed during inspection. Use a stable snapshot.")
    return _parse_json(item.payload)


def _plain_name(name):
    return (
        isinstance(name, str) and name not in ("", ".", "..") and not name.startswith(".")
        and "/" not in name and "\\" not in name and not any(ord(c) < 32 or ord(c) == 127 for c in name)
    )


def _media_name(name):
    return _plain_name(name) and Path(name).suffix.lower() in MEDIA_SUFFIXES


def _listing_path(path):
    if isinstance(path, str):
        parts = path.split("/")
        if len(parts) == 2 and JOB_ID.fullmatch(parts[0]) and _plain_name(parts[1]):
            return tuple(parts)
    raise ValueError("An inventory path is outside the staging job layout.")


def read_listing(listing):
    if not isinstance(listing, dict) or not isinstance(listing.get("files"), list):
        raise ValueError("Expected the saved staged-upload listing with its file list.")
    jobs = defaultdict(dict)
    size = 0
    for row in listing["files"]:
        job, name = _listing_path(row["path"])
        count = row["size_bytes"]
        if row["filename"] != name or name in jobs[job] or type(count) is not int or count < 0:
            raise ValueError("The staged listing contains an invalid or repeated file entry.")
        jobs[job][name] = StagedFile(count)
        size += count
    totals = (listing.get("total_files"), listing.get("total_size_bytes"))
    if any(type(value) is not int for value in totals) or totals != (len(listing["files"]), size):
        raise ValueError("The staged listing totals disagree with its entries.")
    return dict(jobs)


def read_local_copy(root):
    """Read stable regular files beneath the staging root without following links."""
    jobs, file_states = {}, {}
    with _open_directory(root) as root_fd:
        root_state = _token(os.fstat(root_fd))
        directories = _entries(root_fd)
        for job, directory_state in directories.items():
            if not JOB_ID.fullmatch(job) or not stat.S_ISDIR(directory_state.mode):
                raise ValueError("The staging root must contain only named job directories.")
            batch_fd = os.open(job, DIR_FLAGS, dir_fd=root_fd)
            try:
                if _token(os.fstat(batch_fd)) != directory_state:
                    raise ValueError("A job changed during inspection. Use a stable snapshot.")
                entries = _entries(batch_fd)
                files = {}
                for name, expected in entries.items():
                    if not _plain_name(name):
                        raise ValueError("A staged filename is outside the allowed job layout.")
                    files[name] = _read_file(batch_fd, name, expected, SIDECAR_LIMIT if name == METADATA else None)
                jobs[job], file_states[job] = files, entries
            finally:
                os.close(batch_fd)
        with _open_directory(root) as check_fd:
            if _token(os.fstat(check_fd)) != root_state or _entries(check_fd) != directories:
                raise ValueError("The staging root changed during inspection. Use a stable snapshot.")
            for job, entries in file_states.items():
                batch_fd = os.open(job, DIR_FLAGS, dir_fd=check_fd)
                try:
                    if _token(os.fstat(batch_fd)) != directories[job] or _entries(batch_fd) != entries:
                        raise ValueError("A job changed during inspection. Use a stable snapshot.")
                finally:
                    os.close(batch_fd)
    return jobs


def _classify_listing(files):
    issues = []
    if METADATA not in files or files[METADATA].size == 0:
        issues.append("missing_or_empty_metadata")
    media = [name for name in files if _media_name(name)]
    if not media or any(files[name].size == 0 for name in media):
        issues.append("missing_or_empty_media")
    extras = set(files) - set(media) - {METADATA, ROUTING_SIDECAR}
    if extras:
        issues.append("unexpected_files")
    return "listing_incomplete_or_malformed" if issues else "listing_structure_present", "unknown", issues, ()


def _declared_names(value):
    if not isinstance(value, list) or not value or not all(_media_name(name) for name in value):
        raise ValueError("Invalid declared originals.")
    if len(value) > ITEM_LIMIT or len(set(value)) != len(value):
        raise ValueError("Invalid declared originals.")
    return set(value)


def _classify_local(job, files):
    if METADATA not in files or files[METADATA].size == 0:
        return "incomplete", "unknown", ["missing_or_empty_metadata"], ()
    try:
        metadata = _parse_json(files[METADATA].payload)
        if not isinstance(metadata, dict) or metadata.get("job_id") != job:
            raise ValueError("Sidecar job mismatch.")
        if not isinstance(metadata.get("uploaded_at"), str) or not metadata["uploaded_at"].strip():
            raise ValueError("Missing upload time.")
    except (ValueError, RecursionError):
        return "malformed", "unknown", ["invalid_sidecar"], ()

    manifest = metadata.get("manifest")
    shape = "manifest" if "manifest" in metadata else "legacy"
    try:
        if shape == "manifest":
            if not isinstance(manifest, list) or not all(isinstance(item, dict) for item in manifest):
                raise ValueError("Invalid manifest structure.")
            declared = _declared_names([item.get("filename") for item in manifest])
            if "files" in metadata and _declared_names(metadata["files"]) != declared:
                raise ValueError("Declared filename sets disagree.")
            for item in manifest:
                size, digest = item.get("bytes"), item.get("sha256")
                if (type(size) is not int or not 0 < size <= FILE_LIMIT
                    or not isinstance(digest, str) or not SHA256.fullmatch(digest)
                    or not _plain_name(item.get("original_filename"))):
                    raise ValueError("Invalid manifest item.")
        else:
            declared = _declared_names(metadata.get("files"))
    except ValueError:
        return "malformed", shape, ["invalid_original_declarations"], ()

    issues = []
    if any(name not in files or files[name].size == 0 for name in declared):
        issues.append("missing_or_empty_declared_media")
    extras = set(files) - declared - {METADATA, ROUTING_SIDECAR}
    if extras:
        issues.append("unexpected_files")
    present = [files[name] for name in declared if name in files]
    if any(file.size > FILE_LIMIT for file in present) or sum(file.size for file in present) > BATCH_LIMIT:
        issues.append("raw_size_limit_exceeded")
    if shape == "manifest" and any(
        item["filename"] in files
        and (files[item["filename"]].size, files[item["filename"]].digest) != (item["bytes"], item["sha256"])
        for item in manifest
    ):
        issues.append("declared_checksum_or_size_mismatch")
    if issues:
        status = "incomplete" if issues == ["missing_or_empty_declared_media"] else "malformed"
        return status, shape, issues, ()
    notes = ["routing_sidecar_present"] if ROUTING_SIDECAR in files else []
    if shape == "manifest" and any(not name.startswith(f"{job}-") for name in declared):
        notes.append("manifest_filename_unrecognized_by_preparer")
    return "structurally_complete", shape, notes, tuple(sorted(file.digest for file in present))


def _summarize(jobs, local_bytes):
    by_status, by_shape, issues = Counter(), Counter(), Counter()
    original_digests, complete_batch_digests = defaultdict(list), defaultdict(list)
    rows = {}
    for job, files in jobs.items():
        status, shape, reasons, batch_digests = (
            _classify_local(job, files) if local_bytes else _classify_listing(files)
        )
        by_status[status] += 1
        by_shape[shape] += 1
        issues.update(reasons)
        rows[job] = {
            "structure": status, "metadata_shape": shape, "issues": reasons,
            "files": len(files), "bytes": sum(file.size for file in files.values()),
            "rights": "unverified_requires_review",
        }
        if local_bytes:
            for name, file in files.items():
                if file.size and _media_name(name):
                    original_digests[file.digest].append(job)
            if batch_digests:
                complete_batch_digests[batch_digests].append(job)

    duplicates = {"evidence": "unverified_listing"}
    if local_bytes:
        duplicate_groups = [members for members in original_digests.values() if len(members) > 1]
        known_complete_duplicates = [members for members in complete_batch_digests.values() if len(members) > 1]
        per_job_duplicates = Counter(job for members in duplicate_groups for job in members)
        for job, row in rows.items():
            row["media_files_sharing_digest"] = per_job_duplicates[job]
            row["other_jobs_with_same_complete_media_multiset"] = []
        for members in known_complete_duplicates:
            for job in members:
                rows[job]["other_jobs_with_same_complete_media_multiset"] = sorted(set(members) - {job})
        duplicates = {
            "evidence": "sha256_of_observed_nonempty_media_files",
            "duplicate_media_groups": len(duplicate_groups),
            "media_files_in_duplicate_groups": sum(map(len, duplicate_groups)),
            "jobs_with_duplicate_media": len(per_job_duplicates),
            "duplicate_complete_batch_media_multisets": len(known_complete_duplicates),
        }
    aggregate = {
        "schema": REPORT_SCHEMA,
        "input": "local_copy" if local_bytes else "saved_listing",
        "batch_count": len(jobs), "file_count": sum(row["files"] for row in rows.values()),
        "total_bytes": sum(row["bytes"] for row in rows.values()),
        "structure_counts": dict(sorted(by_status.items())), "metadata_shape_counts": dict(sorted(by_shape.items())),
        "issue_counts": dict(sorted(issues.items())),
        "byte_evidence": "local_sha256" if local_bytes else "unverified_listing",
        "rights": "unverified_requires_review", "media_decode": "not_checked",
        "duplicates": duplicates,
    }
    return aggregate, rows


def _checksums(jobs):
    return {
        "schema": SNAPSHOT_SCHEMA,
        "jobs": sorted(jobs),
        "files": [
            {"path": f"{job}/{name}", "size_bytes": file.size, "sha256": file.digest}
            for job, files in sorted(jobs.items()) for name, file in sorted(files.items())
        ],
    }


def _read_checksums(snapshot):
    if snapshot.get("schema") != SNAPSHOT_SCHEMA or not isinstance(snapshot.get("jobs"), list):
        raise ValueError("Expected a versioned local checksum snapshot.")
    declared_jobs = snapshot["jobs"]
    if not all(isinstance(job, str) and JOB_ID.fullmatch(job) for job in declared_jobs):
        raise ValueError("The checksum snapshot has invalid job markers.")
    jobs = set(declared_jobs)
    if len(jobs) != len(declared_jobs) or not isinstance(snapshot.get("files"), list):
        raise ValueError("The checksum snapshot contains repeated jobs or an invalid file list.")
    files = {}
    for row in snapshot["files"]:
        job, name = _listing_path(row["path"])
        key = (job, name)
        size, digest = row["size_bytes"], row["sha256"]
        if (job not in jobs or key in files or type(size) is not int or size < 0
            or not isinstance(digest, str) or not SHA256.fullmatch(digest)):
            raise ValueError("The checksum snapshot contains an invalid or repeated file entry.")
        files[key] = (size, digest)
    return jobs, files


def compare_backup(jobs, prior_snapshot):
    expected_jobs, expected = _read_checksums(prior_snapshot)
    actual = {(job, name): (file.size, file.digest) for job, files in jobs.items() for name, file in files.items()}
    differences = {
        "missing_jobs": len(expected_jobs - jobs.keys()),
        "extra_jobs": len(jobs.keys() - expected_jobs),
        "missing_files": len(expected.keys() - actual.keys()),
        "extra_files": len(actual.keys() - expected.keys()),
        "changed_files": sum(actual[key] != expected[key] for key in expected.keys() & actual.keys()),
    }
    return {"matches_operator_supplied_snapshot": not any(differences.values()), **differences}


def _write_private(path, payload, source_root):
    path = _absolute(path)
    if source_root is not None and path.is_relative_to(_absolute(source_root)):
        raise ValueError("Private outputs must stay outside the inspected staging root.")
    content = (json.dumps(payload, indent=2, ensure_ascii=True) + "\n").encode("ascii")
    with _open_directory(path.parent) as fd:
        directory = os.fstat(fd)
        if directory.st_uid != os.getuid() or directory.st_mode & 0o077:
            raise ValueError("Private outputs require an owner-only directory.")
        if any((parent / ".git").exists() for parent in (path.parent, *path.parent.parents)):
            raise ValueError("Private outputs must stay outside Git worktrees.")
        temporary = f".staging-inspection-{secrets.token_hex(12)}.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--listing", type=Path, help="Saved JSON from /api/sync/staged, without contacting the service")
    source.add_argument("--root", type=Path, help="Stable local staging or restored backup root")
    parser.add_argument("--write-private-map", type=Path, help="Create an owner-only per-job report outside Git")
    parser.add_argument("--record-snapshot", type=Path, help="Create an owner-only checksum reference from local bytes")
    parser.add_argument("--compare-backup", type=Path, help="Compare local bytes with a trusted prior checksum reference")
    args = parser.parse_args(argv)
    if args.listing is not None and (args.record_snapshot or args.compare_backup):
        parser.error("Checksum recording and comparison require a local staging copy.")
    try:
        local_bytes = args.root is not None
        jobs = read_local_copy(args.root) if local_bytes else read_listing(_read_json_file(args.listing))
        aggregate, rows = _summarize(jobs, local_bytes)
        if args.compare_backup:
            backup = compare_backup(jobs, _read_json_file(args.compare_backup))
            aggregate["backup_verification"] = backup
            if not backup["matches_operator_supplied_snapshot"]:
                print(json.dumps(aggregate, indent=2))
                return 1
        if args.write_private_map:
            _write_private(args.write_private_map, {"schema": REPORT_SCHEMA, "aggregate": aggregate, "jobs": rows}, args.root)
        if args.record_snapshot:
            _write_private(args.record_snapshot, _checksums(jobs), args.root)
    except (OSError, json.JSONDecodeError, UnicodeError, KeyError, TypeError, AttributeError, RecursionError):
        parser.error("Could not inspect stable, regular staging inputs or create the requested private output.")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(aggregate, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
