"""Run one explicitly requested local rectangle pass per private desk."""

import fcntl
import hashlib
import os
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
from threading import Thread

_LOCK = ".region-detector.lock"
_DEADLINE_SECONDS = 300
_launch = subprocess.Popen


def detector_installed():
    weights = Path.home() / ".insightface/models/buffalo_l/det_10g.onnx"
    return weights.is_file() and all(find_spec(m) is not None for m in ("insightface", "cv2", "onnxruntime"))


def _key(item, asset):
    return (
        hashlib.sha256("\0".join((item.batch_id, item.photo_id, asset["asset_ref"], asset["sha256"])).encode())
        .hexdigest()
        .encode()
    )


def status(item, asset):
    """Check the inherited lock. The child may have outlived the server that launched it."""
    return worker_status(item.bundle.parents[2], _key(item, asset))


def worker_status(workspace, expected_key):
    from scripts.curator_workspace import CuratorWorkspace

    path = workspace / _LOCK
    if not path.exists():
        return "idle"
    # Serializing with the launch transaction ensures readers see the parent's
    # written scan key even before the child has executed its first instruction.
    with CuratorWorkspace(workspace).locked(), os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as lock:
        key = lock.read(64)
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return "running" if key == expected_key else "busy"
    return "ended" if key == expected_key else "idle"


def progress(item, asset, digest):
    """Return only the selected source's status and its first available rectangle."""
    from scripts.curator_region_hints import completed_size, prepared

    if asset["sha256"] != digest:
        raise ValueError("Reload this scan before checking its face detection.")
    state = status(item, asset)
    size = completed_size(item, asset)
    if size is None:
        return {"state": state}
    remaining = [r for r in prepared(item, asset, size) or [] if not r["hidden"]]
    return {"state": "ready", "remaining": len(remaining), "first": remaining[0]["id"] if remaining else None}


def start_locked(desk, item, asset, digest):
    """Called from the guarded /regions POST with the existing workspace write lock."""
    from scripts.curator_region_hints import completed_size
    from scripts.curator_regions import displayed_size

    if digest != asset["sha256"]:
        raise ValueError("Reload the scan before requesting face detection.")
    existing_size = completed_size(item, asset)
    if existing_size is not None:
        if existing_size != displayed_size(item):
            raise ValueError("The saved pass uses different scan dimensions. Check the original before continuing.")
        return
    if not detector_installed():
        raise ValueError("The local detector is unavailable on this Mac. You can still mark a person manually.")

    args = [
        sys.executable,
        "-m",
        "scripts.curator_region_hints",
        "--workspace",
        str(desk.workspace),
        "--batch",
        item.batch_id,
        "--photo",
        item.photo_id,
        "--asset",
        asset["asset_ref"],
        "--expected-sha256",
        digest,
        "--timeout",
        str(_DEADLINE_SECONDS),
        "--execute",
    ]
    launch_worker(desk, _key(item, asset), args)


def launch_worker(desk, key, args):
    """Reserve the existing detached CPU slot. Caller holds the desk write lock."""
    descriptor = os.open(desk.workspace / _LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "r+b", buffering=0) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        lock.write(key)
        os.fsync(descriptor)
        try:
            child = _launch(
                args,
                cwd=Path(__file__).resolve().parents[1],
                pass_fds=(descriptor,),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            raise ValueError("The local worker could not start. Reopen the scan to retry.") from None
        # Closing the parent's duplicate preserves the lock in the detached child.
        # Exiting or reaching the CLI's deadline releases it without a stale PID.
    Thread(target=child.wait, daemon=True).start()
    return True
