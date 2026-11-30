#!/usr/bin/env python3
"""
Download staged uploads from production for local ML processing.

Usage:
    # List what's staged without downloading
    python scripts/download_staged.py --dry-run

    # Copy one exact batch, preserving staged originals
    python scripts/download_staged.py --job-id JOB_ID --dest /path/to/restricted/workspace

Requires RHODESLI_SYNC_TOKEN in environment or .env file.
"""

import argparse
import json
import os
import re
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

# Load .env if it exists
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip("'\"")
            if key not in os.environ:
                os.environ[key] = value

SITE_URL = os.environ.get("RHODESLI_SITE_URL", "https://rhodesli.nolanandrewfox.com")
SYNC_TOKEN = os.environ.get("RHODESLI_SYNC_TOKEN", "")
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _get_ssl_context():
    """Get SSL context, using certifi certs if available (fixes macOS Python)."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch_json(endpoint: str) -> dict:
    """Fetch JSON from sync API endpoint."""
    import urllib.request
    import urllib.error

    url = f"{SITE_URL}{endpoint}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {SYNC_TOKEN}")
    ssl_ctx = _get_ssl_context()

    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl_ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            print("ERROR: Unauthorized. Check RHODESLI_SYNC_TOKEN is set correctly.")
        elif e.code == 503:
            print("ERROR: Sync API not configured on server.")
        elif e.code == 404:
            print(f"ERROR: Endpoint not found: {url}")
            print("  Is the latest code deployed?")
        else:
            print(f"ERROR: HTTP {e.code} from {url}")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"ERROR: Cannot reach {url}: {e.reason}")
        sys.exit(1)


def download_file(rel_path: str, dest_dir: Path, expected_bytes: int | None = None) -> bool:
    """Download a single file from staging. Returns True on success."""
    import urllib.request
    import urllib.error
    from urllib.parse import quote

    # URL-encode the path segments (spaces, special chars)
    encoded_path = "/".join(quote(seg, safe="") for seg in rel_path.split("/"))
    url = f"{SITE_URL}/api/sync/staged/download/{encoded_path}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {SYNC_TOKEN}")
    ssl_ctx = _get_ssl_context()

    # Determine local destination — use the filename only (flatten)
    filename = Path(rel_path).name
    local_path = dest_dir / filename

    if local_path.exists():
        print(f"  SKIP (exists): {filename}")
        return False

    try:
        with urllib.request.urlopen(req, timeout=120, context=ssl_ctx) as resp:
            content = resp.read() if expected_bytes is None else resp.read(expected_bytes + 1)
        if expected_bytes is not None and len(content) != expected_bytes:
            print(f"  ERROR downloading {rel_path}: incomplete response")
            return False
        dest_dir.mkdir(parents=True, exist_ok=True)
        with open(local_path, "wb") as f:
            f.write(content)
        size_kb = len(content) / 1024
        print(f"  Downloaded: {filename} ({size_kb:.0f} KB)")
        return True
    except urllib.error.HTTPError as e:
        print(f"  ERROR downloading {rel_path}: HTTP {e.code}")
        return False
    except Exception as e:
        print(f"  ERROR downloading {rel_path}: {e}")
        return False


def download_job(job_id: str, destination: Path, files: list[dict]) -> Path:
    """Download a complete named batch without flattening or changing remote state."""
    if not re.fullmatch(r"[0-9a-f]{8}|[0-9a-f]{32}", job_id):
        raise ValueError("Invalid job ID.")
    batch = destination / job_id
    if batch.exists():
        raise FileExistsError(f"Batch already exists: {batch}")
    selected = [entry for entry in files if Path(entry["path"]).parent == Path(job_id)]
    if not any(entry["path"] == f"{job_id}/_metadata.json" for entry in selected):
        raise ValueError("No staged manifest found for this job.")
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".download-", dir=destination) as temp:
        draft = Path(temp)
        for entry in selected:
            if not download_file(entry["path"], draft, entry["size_bytes"]):
                raise ValueError("Batch download incomplete; no local batch was accepted.")
        draft.rename(batch)
    return batch


def main():
    parser = argparse.ArgumentParser(
        description="Download staged uploads from production for local ML processing.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="List staged files without downloading")
    parser.add_argument("--dest", type=Path, help="Restricted local parent directory for the batch.")
    parser.add_argument("--job-id", help="Download one exact batch into DEST/JOB_ID.")
    args = parser.parse_args()
    if not args.dry_run and not (args.job_id and args.dest):
        parser.error("Use --dry-run to list jobs or specify both --job-id and --dest.")

    if not SYNC_TOKEN:
        print("ERROR: RHODESLI_SYNC_TOKEN not set.")
        print("  Set it in .env or export it:")
        print("  export RHODESLI_SYNC_TOKEN=your-token")
        sys.exit(1)

    # List staged files
    print(f"Checking staged files on {SITE_URL} ...")
    listing = fetch_json("/api/sync/staged")

    files = listing.get("files", [])
    if args.job_id and not args.dry_run:
        try:
            batch = download_job(args.job_id, args.dest, files)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(f"Batch copied to {batch}.")
        return
    if args.job_id:
        files = [entry for entry in files if Path(entry["path"]).parent == Path(args.job_id)]
    total_files = len(files)
    total_size = sum(entry["size_bytes"] for entry in files)

    if total_files == 0:
        print("No staged files to download.")
        return

    # Filter to actual photos (skip _metadata.json)
    photo_files = [f for f in files if not f["filename"].startswith("_")]
    metadata_files = [f for f in files if f["filename"].startswith("_")]
    photo_size = sum(f["size_bytes"] for f in photo_files)

    print(f"\nFound {len(photo_files)} photo(s) ({photo_size / 1024 / 1024:.1f} MB) "
          f"in {len(set(str(Path(f['path']).parent) for f in photo_files))} upload batch(es)")
    if metadata_files:
        print(f"  ({len(metadata_files)} metadata files will also be downloaded)")

    for f in photo_files:
        print(f"  {f['filename']} ({f['size_bytes'] / 1024:.0f} KB) — {f['uploaded_at'][:10]}")

    print("\nInventory only. No files copied.")

if __name__ == "__main__":
    main()
