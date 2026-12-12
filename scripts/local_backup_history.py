"""Inspect local history, or explicitly prune managed copies on a quiescent volume."""

import argparse
import logging
import os
import re
import shutil
from collections import defaultdict
from pathlib import Path


def save_local_copy(source: Path, target: Path) -> None:
    """A timestamp collision must fail before the live file is replaced."""
    with source.open("rb") as src, target.open("xb") as dest:
        shutil.copyfileobj(src, dest)
        dest.flush()
        os.fsync(dest.fileno())


def warn_backup_space(root: Path) -> None:
    """Measure retained history without following links or blocking startup."""
    try:
        groups = [root / name for name in ("backups", "auto_backups", "cleanup_backups")]
        paths = [p for p in root.iterdir() if p.name.endswith(".bak") or ".bak." in p.name]
        for group in groups:
            if group.is_dir() and not group.is_symlink():
                paths.extend(group.iterdir())
        total = count = 0
        for path in paths:
            if path.is_symlink():
                continue
            files = path.rglob("*") if path.is_dir() else (path,)
            for item in files:
                if not item.is_symlink() and item.is_file():
                    total += item.stat().st_size
                    count += 1
        if paths:
            logging.warning("Local backup history retained: %d entries, %d files, %d bytes", len(paths), count, total)
    except OSError:
        logging.warning("Could not measure retained local backup history")


def prune_local(root: Path, group: str, keep: int, *, execute: bool = False) -> int:
    """Only timestamped auto sets and numbered backup files are managed here."""
    if keep < 1 or group not in ("auto_backups", "bak"):
        raise ValueError("Choose a managed group and retain at least one copy")
    directory = root if group == "bak" else root / group
    if root.is_symlink() or directory.is_symlink():
        raise ValueError("Refusing a linked backup directory")
    copies = defaultdict(list)
    for path in directory.iterdir():
        if path.is_symlink():
            continue
        if group == "bak":
            match = re.fullmatch(r"(.+)\.bak\.[0-9]+", path.name)
            if match and path.is_file():
                copies[match[1]].append(path)
        elif path.is_dir() and re.fullmatch(r"[0-9]{8}_[0-9]{6}(?:_[0-9]{6})?", path.name):
            members = list(path.iterdir())
            if members and all(p.is_file() and not p.is_symlink() for p in members):
                # A partial copy must never displace a more complete set.
                copies[tuple(sorted(p.name for p in members))].append(path)
    expired = []
    for versions in copies.values():
        versions.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
        expired.extend(versions[keep:])
    for path in expired:
        print(f"{'Pruning' if execute else 'Would prune'} {path.name}")
        if execute:
            if group == "bak":
                path.unlink()
            else:
                shutil.rmtree(path)
    return len(expired)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--group", choices=("auto_backups", "bak"), required=True)
    parser.add_argument("--keep", type=int, default=5)
    parser.add_argument("--execute", action="store_true", help="Delete listed older copies (default is preview)")
    args = parser.parse_args()
    prune_local(args.data_dir, args.group, args.keep, execute=args.execute)


if __name__ == "__main__":
    main()
