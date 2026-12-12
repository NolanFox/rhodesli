"""Read existing positions and reference local crop files without generating images."""

import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from app.utils import generate_face_id, sanitize_stem


def box_coordinates(value):
    try:
        if isinstance(value, str):
            value = json.loads(value)
        if hasattr(value, "tolist"):
            value = value.tolist()
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            return None
        coords = [float(x) for x in value]
        if all(math.isfinite(x) for x in coords):
            return coords
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def read_positions(path, wanted):
    """Trusted local object-array mirror only. Project each row immediately.

    The archive counts every row per filename, including explicit IDs and
    malformed boxes. Skip ambiguous IDs instead of picking a position.
    """
    import numpy as np

    counts = Counter()
    positions = {}
    seen = set()
    with path.open("rb") as stream:
        # NumPy object arrays have no memory-mapped, column-selective reader.
        for entry in np.load(stream, allow_pickle=True):
            name = entry.get("filename")
            if not name:
                continue
            fid = entry.get("face_id") or generate_face_id(name, counts[name])
            counts[name] += 1
            if fid not in wanted:
                continue
            if fid in seen:
                positions.pop(fid, None)
                continue
            seen.add(fid)
            if Path(name).name == wanted[fid]:
                coords = box_coordinates(entry.get("bbox"))
                if coords:
                    positions[fid] = coords
    return positions


def crop_name(fid, available):
    if fid.startswith("inbox_") and fid + ".jpg" in available:
        return fid + ".jpg"
    stem, sep, index = fid.rpartition(":face")
    if not sep or not index.isdigit():
        return None
    pattern = re.compile(rf"{re.escape(sanitize_stem(stem))}_[\d.]+_{int(index)}\.jpg")
    choices = [name for name in available if pattern.fullmatch(name)]
    return choices[0] if len(choices) == 1 else None


def crop_reference(path):
    try:
        with path.open("rb") as src:
            digest = hashlib.file_digest(src, "sha256").hexdigest()
        with Image.open(path) as image:
            if image.format != "JPEG":
                return None
            image.verify()
        return {"path": str(path), "sha256": digest}
    except (OSError, ValueError, SyntaxError):
        return None


def display_box(coords, orientation, width, height):
    """Transform pixel edges using oriented dimensions, then clip in display space."""
    x, y, r, b = coords
    if x >= r or y >= b:
        return None
    if orientation in (5, 6, 7, 8):
        x, y, r, b = y, x, b, r
    if orientation in (2, 3, 6, 7):
        x, r = width - r, width - x
    if orientation in (3, 4, 7, 8):
        y, b = height - b, height - y
    return [x, y, r, b]


def attach_locations(root, rows):
    wanted = {f["id"]: r["filename"] for r in rows.values() for f in r["faces"]}
    path = root / "data/embeddings.npy"
    status = {"status": "missing"}
    positions = {}
    if path.is_file():
        try:
            projected = read_positions(path, wanted)
            with path.open("rb") as stream:
                status = {
                    "status": "read",
                    "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                    "modified": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                }
            positions = projected
        except Exception:
            # Damaged object-array files can raise different deserialization
            # exceptions. Never expose their payload or retain a partial read.
            status = {"status": "unreadable"}

    directory = (root / "app/static/crops").resolve()
    available = {p.name for p in directory.glob("*.jpg") if not p.is_symlink() and p.is_file()}
    clipped = 0
    for row in rows.values():
        for face in row["faces"]:
            fid = face["id"]
            name = crop_name(fid, available)
            face["crop"] = crop_reference(directory / name) if name else None
            coords = positions.get(fid) or box_coordinates(face["box"])
            face["box"] = None
            if coords:
                coords = display_box(coords, row["orientation"], row["width"], row["height"])
            if coords:
                x, y, right, bottom = coords
                box = [max(0, x), max(0, y), min(row["width"], right), min(row["height"], bottom)]
                if box[0] < box[2] and box[1] < box[3]:
                    clipped += box != coords
                    face["box"] = box
    status["clipped"] = clipped
    return status
