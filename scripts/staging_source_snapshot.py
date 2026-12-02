"""Read-only, dependency-free staging checksum scanner for the source or restored copy."""

import argparse
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

JOB_ID = re.compile(r"[0-9a-f]{8}|[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")
METADATA = "_metadata.json"
SNAPSHOT_SCHEMA = "rhodesli-staging-checksums/1"
SIDECAR_LIMIT = 1024 * 1024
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


def _plain_name(name):
    return (
        isinstance(name, str) and name not in ("", ".", "..") and not name.startswith(".")
        and "/" not in name and "\\" not in name and not any(ord(c) < 32 or ord(c) == 127 for c in name)
    )


def read_local_copy(root, *, max_bytes=None, capture_metadata=True):
    """Read stable regular files beneath the staging root without following links."""
    jobs, file_states = {}, {}
    total_bytes = 0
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
                    total_bytes += expected.size
                    if max_bytes is not None and total_bytes > max_bytes:
                        raise ValueError("Source exceeds the approved byte ceiling.")
                    limit = SIDECAR_LIMIT if capture_metadata and name == METADATA else None
                    files[name] = _read_file(batch_fd, name, expected, limit)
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


def _checksums(jobs):
    return {
        "schema": SNAPSHOT_SCHEMA,
        "jobs": sorted(jobs),
        "files": [
            {"path": f"{job}/{name}", "size_bytes": file.size, "sha256": file.digest}
            for job, files in sorted(jobs.items()) for name, file in sorted(files.items())
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--max-bytes", type=int, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print("Dry run. Supply --execute to read and hash the named staging root.")
        return
    if args.max_bytes < 0:
        parser.error("The byte limit must be nonnegative.")
    jobs = read_local_copy(args.root, max_bytes=args.max_bytes, capture_metadata=False)
    print(json.dumps(_checksums(jobs), ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
