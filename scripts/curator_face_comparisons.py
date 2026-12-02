"""Private collection-scoped face references and opt-in, fingerprinted visual retrieval."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.curator_evidence import local_database


_VECTORS = """
CREATE TABLE IF NOT EXISTS profile (model TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vector (region TEXT PRIMARY KEY, crop_sha256 TEXT NOT NULL, value BLOB NOT NULL);
"""
_DECISIONS = """
CREATE TABLE IF NOT EXISTS comparison_event (
    revision INTEGER PRIMARY KEY, photo TEXT NOT NULL, region TEXT NOT NULL,
    reference TEXT NOT NULL, dismissed INTEGER NOT NULL, reviewer TEXT NOT NULL, at TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS comparison_latest ON comparison_event(photo, region, reference, revision);
"""


def local_model_profile():
    """Fingerprint the actual loaded CPU models used by the private offline importer."""
    from core.ingest_inbox import get_face_analyzer

    analyzer = get_face_analyzer()
    digests = []
    for task in ("detection", "recognition"):
        with Path(analyzer.models[task].model_file).open("rb") as weights:
            digests.append(file_digest(weights, "sha256").hexdigest())
    return "/".join(("buffalo_l", version("insightface"), *digests))


def _vectors(bundle, write=False):
    return local_database(bundle, "comparison-vectors.sqlite3", _VECTORS, {}, write=write, version=1)


def _crop(item, region):
    from scripts.curator_regions import active_crop

    if region in item.manual_region_ids:
        return active_crop(item.bundle, item.photo_id, region)
    path = item.crop(region)
    return path.read_bytes() if path else None


def _unit_vector(value):
    import numpy as np

    vector = np.asarray(value, dtype="<f4")
    if vector.shape != (512,) or not np.isfinite(vector).all() or abs(np.linalg.norm(vector) - 1) > .001:
        raise ValueError("The comparison index requires a finite normalized 512-dimensional embedding.")
    return vector


def _profile(db, model):
    row = db.execute("SELECT model FROM profile").fetchone()
    if not model or not model.strip():
        raise ValueError("Choose a known local model before indexing.")
    if row is None:
        if db.execute("SELECT 1 FROM vector LIMIT 1").fetchone():
            raise ValueError("This batch has vectors without a model profile. Its visual index was preserved.")
        db.execute("INSERT INTO profile VALUES (?)", (model,))
    elif row["model"] != model:
        raise ValueError("This batch uses a different local model. Its existing visual index was preserved.")


def index_fresh_intake(bundle, batch_id, model):
    """Read only the just-created private ingest and bind each vector to its displayed crop."""
    from core.embeddings_io import load_embeddings
    from scripts.curator_workspace import load_items

    faces = {r: item for item in load_items(bundle, batch_id) if not item.is_companion for r in item.regions[1:]}
    with _vectors(bundle, write=True) as db:
        _profile(db, model)
        for entry in load_embeddings(bundle / "data" / "embeddings.npy"):
            region = entry["face_id"]
            if region in faces and (crop := _crop(faces[region], region)):
                db.execute("INSERT INTO vector VALUES (?, ?, ?)",
                           (region, sha256(crop).hexdigest(), _unit_vector(entry["mu"]).tobytes()))


def index_existing_regions(bundle, batch_id, model, detector):
    """Add missing current crops under the named offline approval; require one detected sitter per crop."""
    from scripts.curator_workspace import load_items

    items = load_items(bundle, batch_id)
    with _vectors(bundle, write=True) as db, TemporaryDirectory(prefix=".comparison-", dir=bundle) as temp:
        _profile(db, model)
        existing = dict(db.execute("SELECT region, crop_sha256 FROM vector"))
        path = Path(temp) / "region.jpg"
        for item in items:
            if item.is_companion:
                continue
            for region in item.regions[1:]:
                crop = _crop(item, region)
                if not crop:
                    continue
                digest = sha256(crop).hexdigest()
                if region in existing:
                    if digest != existing[region]:
                        raise ValueError("A previously indexed crop changed. Restore its verified bytes before indexing.")
                    continue
                path.write_bytes(crop)
                faces, _, _ = detector(path, prefer_hybrid=False)
                if len(faces) == 1:
                    db.execute("INSERT INTO vector VALUES (?, ?, ?)",
                               (region, digest, _unit_vector(faces[0]["mu"]).tobytes()))


def _selected_vectors(bundle, regions):
    import numpy as np

    with _vectors(bundle) as db:
        if db is None:
            return "", {}
        profile = db.execute("SELECT model FROM profile").fetchone()
        if not profile or not profile["model"].strip():
            return "", {}
        vectors = {}
        for item, region in regions:
            row = db.execute("SELECT crop_sha256, value FROM vector WHERE region=?", (region,)).fetchone()
            if row and (crop := _crop(item, region)) and sha256(crop).hexdigest() == row["crop_sha256"]:
                vectors[region] = _unit_vector(np.frombuffer(row["value"], dtype="<f4"))
        return profile["model"], vectors


def index_count(bundle):
    with _vectors(bundle) as db:
        return db.execute("SELECT count(*) FROM vector").fetchone()[0] if db is not None else 0


@dataclass
class Candidate:
    item: object
    region: str
    head: dict
    reference: str
    count: int = 1
    other_photos: list["Candidate"] = field(default_factory=list)
    other_prints: list["Candidate"] = field(default_factory=list)
    distance: float | None = None
    dismissed: bool = False
    decision_revision: int | None = None
    review_history: list = field(default_factory=list)

    @property
    def other_sources_token(self):
        if not self.other_photos and not self.other_prints:
            return ""
        revisions = [
            [(row.item.key, row.item.primary["sha256"], row.region, row.head["revision"])
             for row in [source, *source.other_prints]]
            for source in [self, *self.other_photos]
        ]
        return sha256(json.dumps(revisions).encode()).hexdigest()


def _decisions(bundle, write=False):
    return local_database(bundle, "face-comparisons.sqlite3", _DECISIONS, {}, write=write, version=1)


def _capture_groups(desk, item, collection):
    """Follow active, source-bound reprint decisions. Exact copies share a digest."""
    from scripts.curator_similar import _LEDGER, _SCHEMA, _members

    by_key = {entry.key: entry for entry in collection}
    neighbors = defaultdict(set)
    with local_database(desk.workspace, _LEDGER, _SCHEMA, {}) as db:
        if db is not None:
            links = db.execute("""
                SELECT r.pair_id, r.members
                FROM scan_review r JOIN (
                    SELECT pair_id, MAX(revision) AS revision FROM scan_review
                    WHERE collection_ref = ? GROUP BY pair_id
                ) latest ON r.revision = latest.revision
                WHERE r.decision = 'same_scan'
            """, (item.collection_ref,))
            for row in links:
                a, b = (by_key.get(member["item"]) for member in json.loads(row["members"]))
                if a is None or b is None or _members(a, b) != (row["pair_id"], row["members"]):
                    continue
                left, right = a.primary["sha256"], b.primary["sha256"]
                neighbors[left].add(right)
                neighbors[right].add(left)
    # Give every connected source digest the same representative, including
    # exact-file duplicates on different intake records.
    groups = {}
    for entry in collection:
        digest = entry.primary["sha256"]
        if digest in groups:
            continue
        groups[digest] = digest
        pending = [digest]
        while pending:
            for neighbor in neighbors[pending.pop()]:
                if neighbor not in groups:
                    groups[neighbor] = digest
                    pending.append(neighbor)
    return {entry.key: groups[entry.primary["sha256"]] for entry in collection}


def comparison(desk, item, region):
    """Find current human region confirmations; with compatible vectors, keep the closest anchor per person."""
    if item.is_companion or region not in item.regions[1:]:
        raise ValueError("Choose a current person region on a photo.")
    profile, vectors = _selected_vectors(item.bundle, [(item, region)])
    probe = vectors.get(region)
    collection = [entry for entry in desk.items() if entry.collection_ref == item.collection_ref and not entry.is_companion]
    capture = _capture_groups(desk, item, collection)
    # Another mark on this item identifies a different region. A reprint may
    # label the probe itself; it says nothing about a person's other captures.
    excluded = {
        head["vault_person_ref"]
        for r in item.regions[1:]
        if r != region and (head := item.head(r)) and head["state"] == "human_confirmed"
    }
    anchors = defaultdict(list)
    by_bundle = defaultdict(list)
    for entry in collection:
        if capture[entry.key] == capture[item.key]:
            continue
        for r in entry.regions[1:]:
            head = entry.head(r)
            if not head or head["state"] != "human_confirmed" or head.get("provenance") != "human":
                continue
            ref = head["vault_person_ref"]
            if ref and ref not in excluded and (r in entry.manual_region_ids or entry.crop(r)):
                anchor = Candidate(entry, r, head, ref)
                anchors[ref].append(anchor)
                by_bundle[entry.bundle].append(anchor)
    if probe is not None:
        from core.identity_scoring import compute_min_distance

        for bundle, group in by_bundle.items():
            model, gallery = _selected_vectors(bundle, [(c.item, c.region) for c in group])
            if model != profile:
                continue
            for c in group:
                if c.region in gallery:
                    c.distance = compute_min_distance(probe, [gallery[c.region]])
    candidates = []
    for rows in anchors.values():
        rows.sort(key=lambda c: (c.distance is None, c.distance or 0, c.item.display_title, c.region))
        photos = {}
        for row in rows:
            group = capture[row.item.key]
            if group in photos:
                photos[group].other_prints.append(row)
            else:
                photos[group] = row
        best, *other_photos = photos.values()
        best.other_photos = other_photos
        best.count = len(rows)
        candidates.append(best)
    with _decisions(item.bundle) as db:
        if db is not None:
            has_note = any(row["name"] == "note" for row in db.execute("PRAGMA table_info(comparison_event)"))
            note_column = "note" if has_note else "'' AS note"
            events = db.execute(
                f"SELECT reference, dismissed, revision, reviewer, at, {note_column} FROM comparison_event "
                "WHERE photo=? AND region=? ORDER BY revision", (item.photo_id, region),
            )
            by_reference = {c.reference: c for c in candidates}
            for row in events:
                if c := by_reference.get(row["reference"]):
                    c.review_history.append(dict(row))
                    c.dismissed = bool(row["dismissed"])
                    c.decision_revision = row["revision"]
    candidates.sort(key=lambda c: (c.distance is None, c.distance or 0, c.reference))
    return candidates, any(c.distance is not None for c in candidates)


def set_dismissed(item, region, candidate, dismissed, reviewer, note=""):
    from scripts.curator_workspace import label

    reviewer = label(reviewer, "Reviewer", required=True, limit=150)
    if candidate.dismissed == dismissed:
        raise ValueError("This comparison has already changed. Reload to see its current state.")
    note = label(note, "Comparison note", limit=2000, multiline=True)
    with _decisions(item.bundle, write=True) as db:
        if not any(row["name"] == "note" for row in db.execute("PRAGMA table_info(comparison_event)")):
            db.execute("ALTER TABLE comparison_event ADD COLUMN note TEXT NOT NULL DEFAULT ''")
        db.execute(
            "INSERT INTO comparison_event(photo, region, reference, dismissed, reviewer, at, note) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (item.photo_id, region, candidate.reference, int(dismissed), reviewer, datetime.now(UTC).isoformat(), note),
        )
