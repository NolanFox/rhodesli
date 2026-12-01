"""Reversible album, branch, event and filing-order edits in a private workspace."""

from datetime import UTC, datetime
import json

from scripts.curator_evidence import bounded_text, local_database


FIELDS = {"album": "Album", "branch": "Family branch", "event": "Event or occasion", "sequence": "Album position"}
_NAME = "organization.sqlite3"
# -1 exhausts undo, 0 restores the original intake, positive values name a prior snapshot.
_CURSOR_SCHEMA = """
CREATE TABLE IF NOT EXISTS filing_undo (
    revision INTEGER PRIMARY KEY REFERENCES filing(revision), target INTEGER NOT NULL
)
"""
_SCHEMA = """
CREATE TABLE IF NOT EXISTS filing (
    revision INTEGER PRIMARY KEY, item TEXT NOT NULL, previous INTEGER REFERENCES filing,
    labels TEXT NOT NULL, editor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS filing_item_revision ON filing(item, revision);
"""


def ledger(workspace, *, write=False):
    return local_database(workspace, _NAME, _SCHEMA, {}, write=write)


def decorate(workspace, items):
    """Overlay catalog labels in memory. Related back scans follow their front's filing."""
    if not items:
        return items
    with ledger(workspace) as db:
        if db is None:
            return items
        # Filing is indexed by the immutable local batch and photo keys.
        latest = {row["item"]: (row["revision"], json.loads(row["labels"])) for row in db.execute(
            "SELECT f.* FROM filing f JOIN (SELECT item, MAX(revision) AS rev FROM filing GROUP BY item) h "
            "ON f.revision = h.rev"
        )}
    pairs = {(entry.batch_id, asset["pair_ref"]): entry.key for entry in items if not entry.is_companion
             for asset in entry.assets if asset.get("pair_ref")}
    for item in items:
        key = pairs.get((item.batch_id, item.primary.get("pair_ref")), item.key) if item.is_companion else item.key
        item.filing_revision, changes = latest.get(key, (0, {}))
        if changes:
            item.assets = [{**asset, **changes} for asset in item.assets]
    return items


def _undo_target(db, key, current):
    known = db.execute("SELECT target FROM filing_undo WHERE revision=?", (current,)).fetchone()
    if known is not None:
        return known["target"]
    # Early pilot ledgers recorded snapshots, without distinguishing Undo. Reconstruct
    # the effective stack once. Returning to the preceding state backs out that edit.
    stack = [(0, {})]
    for row in db.execute("SELECT revision, labels FROM filing WHERE item=? ORDER BY revision", (key,)):
        labels = json.loads(row["labels"])
        if len(stack) >= 2 and stack[-2][1] == labels:
            stack.pop()
        else:
            stack.append((row["revision"], labels))
        target = stack[-2][0] if len(stack) >= 2 else -1
        db.execute("INSERT OR IGNORE INTO filing_undo VALUES(?,?)", (row["revision"], target))
    return db.execute("SELECT target FROM filing_undo WHERE revision=?", (current,)).fetchone()["target"]


def _filing_updates(updates):
    if not updates or not updates.keys() <= FIELDS.keys():
        raise ValueError("Choose an organization field.")
    normalized = {}
    for field, value in updates.items():
        value = bounded_text(value, FIELDS[field], maximum=400, required=False).strip()
        if field == "sequence" and value:
            if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 999999:
                raise ValueError("Album position must be a whole number from 1 through 999999.")
            value = str(int(value))
        normalized[field] = value
    return normalized


def refile(workspace, selection, *, editor, updates=None, field=None, text="", undo=False):
    """Apply a filing edit atomically to all selected items or restore each previous snapshot."""
    editor = bounded_text(editor, "Curator", maximum=150).strip()
    if not 1 <= len(selection) <= 200:
        raise ValueError("Choose between 1 and 200 scans.")
    if not undo:
        updates = _filing_updates(updates if updates is not None else {field: text})
    with ledger(workspace, write=True) as db:
        db.execute(_CURSOR_SCHEMA)
        for key, expected in selection.items():
            head = db.execute("SELECT * FROM filing WHERE item=? ORDER BY revision DESC LIMIT 1", (key,)).fetchone()
            if (head["revision"] if head else 0) != expected:
                raise ValueError("A selected scan changed. Reopen Organize scans and check the selection.")
            previous = head["revision"] if head else None
            labels = json.loads(head["labels"]) if head else {}
            target = previous or 0
            if undo:
                restore = _undo_target(db, key, previous) if head else -1
                if restore < 0:
                    raise ValueError("A selected scan has no earlier filing to restore.")
                if restore == 0:
                    labels, target = {}, -1
                else:
                    earlier = db.execute("SELECT labels FROM filing WHERE item=? AND revision=?", (key, restore)).fetchone()
                    if earlier is None:
                        raise ValueError("This scan's filing history is incomplete.")
                    labels, target = json.loads(earlier["labels"]), _undo_target(db, key, restore)
            else:
                if all(labels.get(field) == value for field, value in updates.items()):
                    continue
                labels.update(updates)
            inserted = db.execute("INSERT INTO filing(item, previous, labels, editor, recorded_at) VALUES(?,?,?,?,?)",
                                  (key, previous, json.dumps(labels, ensure_ascii=False), editor, datetime.now(UTC).isoformat()))
            db.execute("INSERT INTO filing_undo VALUES(?,?)", (inserted.lastrowid, target))


def order_key(item):
    asset = item.primary
    position = asset.get("sequence", "")
    return (item.collection.casefold(), asset["album"].casefold(), int(position) if position else 1000000,
            item.batch_id, item.title.casefold())
