"""Conservative whole-scan suggestions and reversible local comparison reviews."""

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import sha256
from math import sqrt

from PIL import Image, ImageOps

from app.upload_staging import PIXEL_LIMIT
from scripts.curator_evidence import local_database
from scripts.curator_review_history import undo_step
from scripts.curator_workspace import label, media_path

MAX_IMAGES = 48
SCAN_SECONDS = 1.25
_LEDGER = "curator-similar.sqlite3"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS scan_review (
    revision INTEGER PRIMARY KEY, pair_id TEXT NOT NULL, collection_ref TEXT NOT NULL,
    members TEXT NOT NULL, decision TEXT NOT NULL,
    reviewer TEXT NOT NULL, note TEXT NOT NULL, reviewed_at TEXT NOT NULL,
    supersedes INTEGER REFERENCES scan_review(revision)
);
CREATE INDEX IF NOT EXISTS scan_pair_revision ON scan_review(pair_id, revision);
"""
# The original scan_review schema stays readable by older desks. Each undo
# appends a normal materialized row plus an explicit pointer in the same transaction.
_UNDO_TABLE = """
CREATE TABLE IF NOT EXISTS scan_review_undo (
    revision INTEGER PRIMARY KEY REFERENCES scan_review(revision),
    undo_of INTEGER NOT NULL REFERENCES scan_review(revision),
    restores INTEGER REFERENCES scan_review(revision),
    undo_by TEXT NOT NULL
)
"""
_DECISIONS = {"same_scan", "distinct", "undo"}


@dataclass(frozen=True)
class Signature:
    aspect: float
    luminance: tuple
    gradients: int


@lru_cache(maxsize=512)
def _signature(path, _file_size, _mtime, _asset_sha256):
    try:
        with Image.open(path) as image:
            if min(image.size) < 32 or image.width * image.height > PIXEL_LIMIT:
                return None
            image.draft("L", (128, 128))  # Cheap JPEG subsampling where supported.
            oriented = ImageOps.exif_transpose(image)
            width, height = oriented.size
            greys = oriented.convert("L")
            samples = greys.resize((16, 16), Image.Resampling.LANCZOS).tobytes()
            differences = greys.resize((9, 9), Image.Resampling.LANCZOS).tobytes()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None

    mean = sum(samples) / len(samples)
    spread = sqrt(sum((value - mean) ** 2 for value in samples) / len(samples))
    # Blank scans and smooth, low-detail cards lead to unstable signatures.
    changes = [
        differences[y * 9 + x] - differences[y * 9 + x + step]
        for step in (1, 9) for y in range(8) for x in range(8)
    ]
    if spread < 10 or sum(abs(change) for change in changes) / len(changes) < 5:
        return None
    bits = sum(1 << position for position, change in enumerate(changes) if change > 0)
    return Signature(width / height, tuple((value - mean) / spread for value in samples), bits)


def _on_source(item, extract):
    path = media_path(item.bundle.parent, f'originals/{item.primary["path"]}', {"originals"})
    if path is None:
        return None
    try:
        info = path.stat()
    except OSError:
        return None
    return extract(path, info.st_size, info.st_mtime_ns, item.primary["sha256"])


def signature(item):
    return _on_source(item, _signature)


def _method(framed):
    if framed:
        from scripts.curator_print_details import print_distance, source_features
        return lambda item: _on_source(item, source_features), print_distance
    return signature, similarity_distance


def similarity_distance(first, second):
    """Return a comparison distance only for close, similarly framed scans."""
    if first is None or second is None:
        return None
    if min(first.aspect, second.aspect) / max(first.aspect, second.aspect) < 0.93:
        return None
    gradient_changes = (first.gradients ^ second.gradients).bit_count()
    if gradient_changes > 22:
        return None
    error = sum((a - b) ** 2 for a, b in zip(first.luminance, second.luminance)) / len(first.luminance)
    if error > 0.32:
        return None
    return error + gradient_changes / 128


def eligible(first, second):
    return (
        first.key != second.key and first.collection_ref == second.collection_ref
        and not first.is_companion and not second.is_companion and first.primary["sha256"] != second.primary["sha256"]
    )


def search(desk, item, offset, *, framed=False, candidates=None):
    """Compare a bounded chunk of distinct-byte photographic fronts."""
    describe, distance_between = _method(framed)
    reference = describe(item)
    if reference is None:
        return [], 0, None, False
    deadline = time.monotonic() + SCAN_SECONDS
    if candidates is None:
        candidates = [other for other in desk.items() if eligible(item, other)]
    inspected = 0
    matches = []
    for candidate in candidates[offset:offset + MAX_IMAGES]:
        if inspected and time.monotonic() >= deadline:
            break
        inspected += 1
        distance = distance_between(reference, describe(candidate))
        if distance is not None:
            matches.append((distance, candidate))
    next_offset = offset + inspected
    return sorted(matches, key=lambda entry: (entry[0], entry[1].key)), inspected, (
        next_offset if inspected and next_offset < len(candidates) else None
    ), True


def _members(first, second):
    rows = sorted(
        ({"item": item.key, "asset_ref": item.primary["asset_ref"], "sha256": item.primary["sha256"]}
         for item in (first, second)),
        key=lambda row: row["item"],
    )
    members = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    pair = sha256(f"{first.collection_ref}\0{members}".encode()).hexdigest()
    return pair, members


def _latest(connection, pair):
    return connection.execute(
        "SELECT * FROM scan_review WHERE pair_id = ? ORDER BY revision DESC LIMIT 1", (pair,)
    ).fetchone()


def reviews(desk, item, candidates):
    with local_database(desk.workspace, _LEDGER, _SCHEMA, {}) as connection:
        if connection is None:
            return {}
        heads = {}
        for candidate in candidates:
            pair, _ = _members(item, candidate)
            if head := _latest(connection, pair):
                heads[candidate.key] = dict(head)
        return heads


def record(desk, first, second, *, action, expected, reviewer, note="", manually_selected=False, framed=False):
    if not eligible(first, second):
        raise ValueError("Choose two photographic scans with different bytes from this collection.")
    if action not in _DECISIONS:
        raise ValueError("Choose Same scan, Distinct scans or Undo.")
    if not manually_selected:
        describe, distance_between = _method(framed)
        distance = distance_between(describe(first), describe(second))
        if distance is None:
            raise ValueError("This pair is no longer a suggested comparison.")
    if not all(desk.original(item, item.primary["asset_ref"]) for item in (first, second)):
        raise ValueError("An original failed its recorded checksum.")
    reviewer = label(reviewer, "Reviewer", required=True, limit=150)
    note = label(note, "Review note", limit=2000, multiline=True)
    pair, members = _members(first, second)
    with local_database(desk.workspace, _LEDGER, _SCHEMA, {}, write=True) as connection:
        head = _latest(connection, pair)
        revision = head["revision"] if head else None
        if expected != revision:
            raise ValueError("The comparison changed. Reload it before saving.")
        undo_event = None
        if action == "undo":
            if not head or head["decision"] == "pending":
                raise ValueError("There is no active decision to undo.")
            connection.execute(_UNDO_TABLE)

            def lookup(event_revision):
                row = connection.execute(
                    "SELECT r.*, u.undo_of, u.restores FROM scan_review r "
                    "LEFT JOIN scan_review_undo u ON r.revision = u.revision "
                    "WHERE r.pair_id = ? AND r.revision = ?", (pair, event_revision),
                ).fetchone()
                return dict(row) if row else None

            revoked, previous = undo_step(lookup(revision), lookup, state_key="decision", empty_state="pending")
            undo_event = (revoked, previous["revision"] if previous else None, reviewer)
            action = previous["decision"] if previous else "pending"
            note = previous["note"] if previous else ""
            reviewer = previous["reviewer"] if previous else reviewer
        event = connection.execute(
            "INSERT INTO scan_review (pair_id, collection_ref, members, decision, reviewer, note, reviewed_at, supersedes)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (pair, first.collection_ref, members, action, reviewer, note, datetime.now(UTC).isoformat(), revision),
        )
        if undo_event:
            connection.execute("INSERT INTO scan_review_undo VALUES (?, ?, ?, ?)", (event.lastrowid, *undo_event))
    return action
