"""Read-only byte census of a local checkout. Does not print paths or open files."""

import json
import os
from pathlib import Path
import stat
import sys

CORE = {"identities.json", "photo_index.json", "embeddings.npy", "date_labels.json", "photo_locations.json"}


def classify(path):
    if path.parts[0] != "data":
        return path.parts[0]
    if len(path.parts) == 2 and path.name in CORE:
        return "snapshot inputs"
    if path.parts[1] in {"backups", "auto_backups", "cleanup_backups"}:
        return "snapshot folders"
    if path.parts[1] in {"staging", "uploads", "inbox"}:
        return "ingest"
    if any(token in path.name for token in (".bak", "backup", ".preflight", "~Stashed")):
        return "extra copies"
    return "other data"


def measure(root):
    totals, seen = {}, set()
    skipped = 0
    for section in ("data", "raw_photos", "uploads", "app/static/crops"):
        base = root / section
        if base.is_symlink() or not base.is_dir():
            raise ValueError("Expected four local directories")
        for parent, dirs, files in os.walk(base, onerror=fail):
            parent = Path(parent)
            kept = [d for d in dirs if not (parent / d).is_symlink()]
            skipped += len(dirs) - len(kept)
            dirs[:] = sorted(kept)
            for name in sorted(files):
                path = parent / name
                info = path.lstat()
                key = info.st_dev, info.st_ino
                if not stat.S_ISREG(info.st_mode) or key in seen:
                    skipped += 1
                    continue
                seen.add(key)
                bucket = classify(path.relative_to(root))
                counts = totals.setdefault(bucket, dict(files=0, logical=0, blocks_bytes=0, over_4300000=0))
                counts["files"] += 1
                counts["logical"] += info.st_size
                counts["blocks_bytes"] += info.st_blocks * 512
                counts["over_4300000"] += info.st_size > 4_300_000
    return {"by_group": totals, "skipped": skipped}


def fail(error):
    raise error


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1])), indent=2))
