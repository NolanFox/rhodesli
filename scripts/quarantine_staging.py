"""Plan, stream and verify a private custody copy of a pinned staging tree."""

import argparse
import fcntl
import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

from scripts.inspect_staged_backlog import (
    _parse_json, _read_checksums, _read_json_file, _summarize, _write_private, compare_backup, read_listing,
)
from scripts.staging_source_snapshot import FILE_FLAGS, SHA256, _open_directory, _read_file, _token, read_local_copy

LIVE_ORIGIN = "https://rhodesli.nolanandrewfox.com"
CHUNK = 64 * 1024


def plan(listing):
    jobs = read_listing(listing)
    total = listing["total_size_bytes"]
    return {"jobs": len(jobs), "files": len(listing["files"]), "original_bytes": total,
            "backup_and_separate_restore_bytes": 2 * total, "publication": "withheld"}


def listing_state(listing):
    read_listing(listing)
    return {row["path"]: (row["size_bytes"], row.get("uploaded_at")) for row in listing["files"]}


def private_dir(path, *, create=False):
    if any((parent / ".git").exists() for parent in (path, *path.parents)):
        raise ValueError("Choose a private destination outside Git.")
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    with _open_directory(path) as fd:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Custody directories must be owner-only.")


def source_reference(path, expected):
    if not SHA256.fullmatch(expected):
        raise ValueError("Supply the SHA-256 of the separate source reference.")
    with _open_directory(path.parent) as fd:
        state = _token(os.stat(path.name, dir_fd=fd, follow_symlinks=False))
        if state.size > 32 * 1024 * 1024:
            raise ValueError("Source reference too large.")
        ref = _read_file(fd, path.name, state, state.size)
    if ref.digest != expected:
        raise ValueError("The source reference digest changed.")
    data = _parse_json(ref.payload)
    _read_checksums(data)
    return data


def verify_reference(listing, snapshot):
    expected_jobs, files = _read_checksums(snapshot)
    jobs = read_listing(listing)
    sizes = {(job, name): item.size for job, rows in jobs.items() for name, item in rows.items()}
    if expected_jobs != jobs.keys() or sizes != {key: value[0] for key, value in files.items()}:
        raise ValueError("Source reference and saved listing disagree.")
    return files


def response(session, url):
    result = session.get(url, stream=True, timeout=(10, 60), allow_redirects=False)
    if result.status_code != 200 or result.headers.get("Content-Encoding", "identity") != "identity":
        result.close()
        raise ValueError(f"Unexpected source response (HTTP {result.status_code}).")
    return result


def check_remote_listing(session, base, expected):
    with response(session, base + "/api/sync/staged") as page:
        data = page.raw.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024 or listing_state(_parse_json(data)) != listing_state(expected):
        raise ValueError("The live listing differs from the approved inventory.")


def save_progress(path, state):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".progress-", delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(json.dumps(state, sort_keys=True).encode())
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    os.replace(temporary, path)
    with _open_directory(path.parent) as fd:
        os.fsync(fd)


def fetch_one(session, base, job, name, expected, job_fd, scratch):
    url = f"{base}/api/sync/staged/download/{job}/{quote(name, safe='')}"
    size, digest = expected
    with response(session, url) as remote, tempfile.NamedTemporaryFile(dir=scratch) as out:
        reported = remote.headers.get("Content-Length")
        if remote.headers.get("Transfer-Encoding") or reported is None or int(reported) != size:
            raise ValueError("Source length differs from its checksum record.")
        hasher = hashlib.sha256()
        remaining = size
        while remaining:
            chunk = remote.raw.read(min(remaining, CHUNK))
            if not chunk:
                raise ValueError("Incomplete source stream.")
            out.write(chunk)
            hasher.update(chunk)
            remaining -= len(chunk)
        if hasher.hexdigest() != digest:
            raise ValueError("Source bytes differ from the independent checksum record.")
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, name, dst_dir_fd=job_fd)


def capture(destination, listing, snapshot, reference_hash, byte_limit, *, session, base=LIVE_ORIGIN):
    parts = urlsplit(base)
    if base != LIVE_ORIGIN and not (parts.scheme == "http" and parts.hostname == "127.0.0.1"
                                    and parts.netloc == f"127.0.0.1:{parts.port}" and not (parts.path or parts.query or parts.fragment)):
        raise ValueError("Use the canonical HTTPS archive or an explicit loopback rehearsal.")
    files = verify_reference(listing, snapshot)
    if sum(s[0] for s in files.values()) > byte_limit:
        raise ValueError("The approved transfer ceiling is too small.")
    private_dir(destination, create=True)
    with _open_directory(destination) as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        progress = destination / "transfer.json"
        listing_bytes = json.dumps(listing_state(listing), sort_keys=True, separators=(",", ":")).encode()
        binding = {"source_sha256": reference_hash, "listing_sha256": hashlib.sha256(listing_bytes).hexdigest(),
                   "source_origin": base, "byte_limit": byte_limit}
        if progress.exists():
            record = _read_json_file(progress)
            if any(record.get(k) != v for k, v in binding.items()):
                raise ValueError("This custody operation is pinned to a different authorization.")
        else:
            if list(destination.iterdir()):
                raise ValueError("Choose a new private custody directory.")
            record = dict(binding, reserved_bytes=0)
            save_progress(progress, record)
        reserved = record.get("reserved_bytes")
        if type(reserved) is not int or not 0 <= reserved <= byte_limit:
            raise ValueError("Invalid transfer accounting.")
        payload = destination / "originals"
        private_dir(payload, create=True)
        check_remote_listing(session, base, listing)
        for (job, name), expected in files.items():
            batch = payload / job
            private_dir(batch, create=True)
            target = batch / name
            if target.exists() or target.is_symlink():
                with _open_directory(batch) as fd:
                    current = _token(os.stat(name, dir_fd=fd, follow_symlinks=False))
                    if current.size != expected[0] or _read_file(fd, name, current, None).digest != expected[1]:
                        raise ValueError("An existing custody file failed verification.")
                continue
            if record["reserved_bytes"] + expected[0] > byte_limit:
                raise ValueError("The transfer budget is exhausted. Preserve the partial custody copy.")
            record["reserved_bytes"] += expected[0]
            save_progress(progress, record)
            with _open_directory(batch) as job_fd:
                fetch_one(session, base, job, name, expected, job_fd, destination)
        check_remote_listing(session, base, listing)
        jobs = read_local_copy(payload)
        result = compare_backup(jobs, snapshot)
        if not result["matches_operator_supplied_snapshot"]:
            raise ValueError("The custody copy differs from the source.")
        summary, classifications = _summarize(jobs, True)
        receipt = dict(result, source_sha256=reference_hash, summary=summary, publication="withheld")
        review_path = destination / "custody-review.json"
        if not review_path.exists():
            _write_private(review_path, {"jobs": classifications, "publication": "withheld"}, payload)
        receipt_path = destination / "verified.json"
        if not receipt_path.exists():
            _write_private(receipt_path, receipt, payload)
        elif _read_json_file(receipt_path) != receipt:
            raise ValueError("The completed custody receipt differs.")
        return receipt


def restore(source, target, snapshot, reference_hash):
    private_dir(source)
    private_dir(target.parent)
    if target.exists() or target.is_symlink() or source.resolve() in target.resolve().parents:
        raise ValueError("Choose a different new restore directory.")
    verified = _read_json_file(source / "verified.json")
    if verified.get("source_sha256") != reference_hash or not verified.get("matches_operator_supplied_snapshot"):
        raise ValueError("Complete source custody verification first.")
    original = source / "originals"
    if not compare_backup(read_local_copy(original), snapshot)["matches_operator_supplied_snapshot"]:
        raise ValueError("Custody changed before restore.")
    target.mkdir(mode=0o700)
    # Only copy independently listed files. A failed or interrupted restore has no verified receipt.
    files = _read_checksums(snapshot)[1]
    restored = target / "originals"
    restored.mkdir(mode=0o700)
    for (job, name), (size, digest) in files.items():
        directory = restored / job
        private_dir(directory, create=True)
        with _open_directory(original / job) as src_dir, _open_directory(directory) as dst_dir:
            before = _token(os.stat(name, dir_fd=src_dir, follow_symlinks=False))
            if before.size != size or not stat.S_ISREG(before.mode) or before.links != 1:
                raise ValueError("Custody source is no longer the pinned regular file.")
            with os.fdopen(os.open(name, FILE_FLAGS, dir_fd=src_dir), "rb") as src:
                if _token(os.fstat(src.fileno())) != before:
                    raise ValueError("The source changed before restore.")
                with tempfile.NamedTemporaryFile(dir=target) as dst:
                    remaining, hasher = size, hashlib.sha256()
                    while remaining:
                        chunk = src.read(min(remaining, CHUNK))
                        if not chunk:
                            raise ValueError("Custody source ended before its recorded length.")
                        dst.write(chunk)
                        hasher.update(chunk)
                        remaining -= len(chunk)
                    if hasher.hexdigest() != digest or _token(os.fstat(src.fileno())) != before:
                        raise ValueError("Custody source changed during restore.")
                    dst.flush()
                    os.fsync(dst.fileno())
                    os.link(dst.name, name, dst_dir_fd=dst_dir)
    result = compare_backup(read_local_copy(target / "originals"), snapshot)
    if not result["matches_operator_supplied_snapshot"]:
        raise ValueError("Restored files differ from the source.")
    receipt = dict(result, source_sha256=reference_hash, publication="withheld")
    _write_private(target / "verified-restore.json", receipt, target / "originals")
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listing", type=Path, required=True)
    parser.add_argument("--source-checksums", type=Path)
    parser.add_argument("--source-sha256")
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--restore-to", type=Path)
    parser.add_argument("--max-transfer-bytes", type=int)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    listing = _read_json_file(args.listing)
    budget = plan(listing)
    if not args.execute:
        print(json.dumps(budget))
        return
    if not (args.destination and args.source_checksums and args.source_sha256):
        parser.error("Execution requires a destination and an independently pinned source checksum file.")
    snapshot = source_reference(args.source_checksums, args.source_sha256)
    verify_reference(listing, snapshot)
    if args.restore_to:
        result = restore(args.destination, args.restore_to, snapshot, args.source_sha256)
    else:
        token = os.environ.get("RHODESLI_SYNC_TOKEN")
        if not token or args.max_transfer_bytes is None:
            parser.error("Streaming requires RHODESLI_SYNC_TOKEN and an approved cumulative payload limit.")
        with requests.Session() as session:
            session.trust_env = False
            session.headers.update({"Authorization": f"Bearer {token}", "Accept-Encoding": "identity"})
            result = capture(args.destination, listing, snapshot, args.source_sha256, args.max_transfer_bytes, session=session)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    os.umask(0o077)
    main()
