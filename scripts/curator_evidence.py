"""Source-bound evidence proposals in a restricted local preparation bundle."""

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


KINDS = (
    "transcription",
    "verso",
    "caption",
    "translation",
    "date_hypothesis",
    "location_hypothesis",
    "historical_context",
    "question",
)
PROVENANCE = ("human", "local_tool", "recipient_feedback")
CONFIDENCE = ("", "uncertain", "likely", "clear")


def bounded_text(value, label, *, maximum=4000, required=True):
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        raise ValueError(f"{label} must be text of at most {maximum} characters.")
    if required and not value.strip():
        raise ValueError(f"{label} is required.")
    return value


def _restricted_path(directory):
    directory = Path(directory).resolve(strict=True)
    if directory.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Choose a restricted directory outside the application checkout.")
    return directory


_LEDGER_VERSION = 3
_EVIDENCE_VERSION = 4


def _migrate(connection, schema, migrations, version, backfill):
    connection.executescript("BEGIN IMMEDIATE;\n" + schema)
    current = connection.execute("PRAGMA user_version").fetchone()[0]
    if current > version:
        raise ValueError("The local ledger requires a newer curator desk.")
    for table, additions in migrations.items():
        columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    if current < version and backfill:
        backfill(connection)
    connection.execute(f"PRAGMA user_version = {version}")
    connection.commit()


@contextmanager
def local_database(directory, name, schema, migrations, *, write=False, version=_LEDGER_VERSION, backfill=None):
    """Use the same restricted local custody as the existing bundle review ledger."""
    path = _restricted_path(directory) / name
    if write:
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        os.close(fd)
    elif not path.exists():
        yield None
        return
    if path.is_symlink():
        raise ValueError("The local ledger must be a regular file.")
    connection = sqlite3.connect(f"{path.as_uri()}?mode=rw&nofollow=1", uri=True)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    try:
        current = connection.execute("PRAGMA user_version").fetchone()[0]
        if current not in range(version + 1):
            raise ValueError("The local ledger requires a newer curator desk.")
        if current < version:
            _migrate(connection, schema, migrations, version, backfill)
        if write:
            connection.execute("BEGIN IMMEDIATE")
        else:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN")
        yield connection
        if write:
            connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def stable_assets(bundle, photo_id):
    """Resolve receipt-backed asset aliases pointing at one prepared photo."""
    bundle = _restricted_path(bundle)
    receipt = json.loads((bundle / "receipt.json").read_text(encoding="utf-8"))
    outcomes = {row["filename"]: row["sha256"] for row in receipt["input_outcomes"] if row["photo_id"] == photo_id}
    return [
        row
        for row in receipt["batch_manifest"]
        if row.get("asset_ref") and outcomes.get(row["filename"]) == row["sha256"]
    ]


_SCHEMA = """
CREATE TABLE IF NOT EXISTS proposal (
    id TEXT PRIMARY KEY, photo_id TEXT NOT NULL, source_photo_id TEXT NOT NULL,
    source_asset_ref TEXT NOT NULL, source_sha256 TEXT NOT NULL,
    kind TEXT NOT NULL, locator TEXT NOT NULL, verbatim TEXT NOT NULL,
    interpretation TEXT NOT NULL, provenance TEXT NOT NULL, author TEXT NOT NULL,
    method TEXT NOT NULL, confidence TEXT NOT NULL, feedback_ref TEXT NOT NULL,
    citation TEXT NOT NULL, source_excerpt TEXT NOT NULL,
    parent_proposal_id TEXT, parent_revision INTEGER, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS evidence_photo ON proposal(photo_id);
CREATE TABLE IF NOT EXISTS decision (
    revision INTEGER PRIMARY KEY, proposal_id TEXT NOT NULL REFERENCES proposal(id),
    outcome TEXT NOT NULL, reviewer TEXT NOT NULL, reviewed_text TEXT NOT NULL,
    reason TEXT NOT NULL, supersedes INTEGER REFERENCES decision(revision), reviewed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS evidence_revision ON decision(proposal_id, revision);
"""
_NAME = "curator-evidence.sqlite3"
_MIGRATIONS = {
    "proposal": {
        **{key: "TEXT NOT NULL DEFAULT ''" for key in ("feedback_ref", "citation", "source_excerpt")},
        "parent_proposal_id": "TEXT",
        "parent_revision": "INTEGER",
    }
}
_PROPOSAL_COLUMNS = (
    "id, photo_id, source_photo_id, source_asset_ref, source_sha256, kind, locator, verbatim, interpretation, "
    "provenance, author, method, confidence, feedback_ref, citation, source_excerpt, "
    "parent_proposal_id, parent_revision, created_at"
)
_DERIVED_KINDS = {"translation", "question"}
_SOURCE_KINDS = {"transcription", "verso"}
_SOURCE_FIELDS = ("photo_id", "source_photo_id", "source_asset_ref", "source_sha256")
_REVIEW_LOCATOR = re.compile(r"Reviewed transcription ([a-f0-9]{32}), revision ([1-9][0-9]{0,18})\Z")
_STALE_DRAFT = "The source inscription changed. Use the current reviewed wording to draft again."


def _legacy_link(provenance, kind, locator):
    if provenance == "local_tool" and kind in _DERIVED_KINDS:
        match = _REVIEW_LOCATOR.fullmatch(locator)
        if match and (revision := int(match[2])) <= 2**63 - 1:
            return match[1], revision
    return None, None


def _backfill_legacy(connection):
    legacy = connection.execute(
        "SELECT id, provenance, kind, locator FROM proposal WHERE parent_proposal_id IS NULL "
        "AND provenance = 'local_tool' AND kind IN ('translation', 'question')"
    ).fetchall()
    updates = []
    for row in legacy:
        parent, revision = _legacy_link(row["provenance"], row["kind"], row["locator"])
        if parent:
            updates.append((parent, revision, row["id"]))
    connection.executemany(
        "UPDATE proposal SET parent_proposal_id = ?, parent_revision = ? WHERE id = ?",
        updates,
    )


def _evidence_db(bundle, *, write=False):
    return local_database(
        bundle,
        _NAME,
        _SCHEMA,
        _MIGRATIONS,
        write=write,
        version=_EVIDENCE_VERSION,
        backfill=_backfill_legacy,
    )


def _latest_decision(connection, proposal_id):
    return connection.execute(
        "SELECT * FROM decision WHERE proposal_id = ? ORDER BY revision DESC LIMIT 1", (proposal_id,)
    ).fetchone()


def _current_parent(connection, row):
    parent = connection.execute("SELECT * FROM proposal WHERE id = ?", (row["parent_proposal_id"],)).fetchone()
    if not parent or parent["kind"] not in _SOURCE_KINDS or any(parent[key] != row[key] for key in _SOURCE_FIELDS):
        return None
    if row["provenance"] == "human" and row["locator"] != parent["locator"]:
        return None
    revision = _latest_decision(connection, parent["id"])
    if not revision or revision["revision"] != row["parent_revision"] or revision["outcome"] != "accepted":
        return None
    wording, quote = revision["reviewed_text"], row["verbatim"]
    matches_source = quote == wording if row["kind"] == "translation" else quote in wording
    if not quote.strip() or not matches_source:
        return None
    return revision


def _row(connection, row):
    result = dict(row)
    decisions = [
        dict(decision)
        for decision in connection.execute(
            "SELECT * FROM decision WHERE proposal_id = ? ORDER BY revision DESC",
            (result["id"],),
        )
    ]
    latest = decisions[0] if decisions else None
    result["decision"] = latest
    result["decision_history"] = decisions[1:]
    result["state"] = latest["outcome"] if latest else "pending"
    linked = result["parent_proposal_id"] is not None or result["parent_revision"] is not None
    if linked and _current_parent(connection, result) is None:
        result["state"] = "stale"
    return result


def accepted_readings(bundle):
    """Read current searchable wording once per batch, retaining the existing parent-revision checks."""
    accepted = {}
    with _evidence_db(bundle) as connection:
        if connection is None:
            return accepted
        rows = connection.execute(
            "SELECT p.*, d.reviewed_text FROM proposal p JOIN decision d ON d.proposal_id = p.id "
            "WHERE p.kind != 'question' AND d.outcome = 'accepted' AND d.revision = "
            "(SELECT max(revision) FROM decision WHERE proposal_id = p.id) ORDER BY p.created_at, p.id"
        )
        for row in rows:
            if (row["parent_proposal_id"] is not None or row["parent_revision"] is not None) and not _current_parent(connection, row):
                continue
            kind = row["kind"].replace("_", " ")
            fields = accepted.setdefault(row["photo_id"], [])
            fields.append((f"Reviewed {kind}", row["reviewed_text"]))
            if row["citation"]:
                fields.append(("Cited reference", row["citation"]))
    return accepted


def list_proposals(bundle, photo_id):
    with _evidence_db(bundle) as connection:
        if connection is None:
            return []
        rows = connection.execute("SELECT * FROM proposal WHERE photo_id = ? ORDER BY created_at, id", (photo_id,))
        return [_row(connection, row) for row in rows]


def propose(
    bundle,
    photo_id,
    *,
    source_photo_id,
    locator,
    kind,
    verbatim,
    interpretation,
    provenance,
    author,
    method="",
    confidence="",
    source_asset_ref="",
    proposal_key=None,
    feedback_ref="",
    initial_review=None,
    citation="",
    source_excerpt="",
    parent_proposal_id=None,
    parent_revision=None,
):
    if not stable_assets(bundle, photo_id):
        raise ValueError("The selected photo does not have a private intake asset reference.")
    sources = stable_assets(bundle, source_photo_id)
    if not source_asset_ref and len(sources) == 1:
        source_asset_ref = sources[0]["asset_ref"]
    source = next((row for row in sources if row["asset_ref"] == source_asset_ref), None)
    if source is None:
        raise ValueError("Select a source asset from this preparation batch.")
    if kind not in KINDS or provenance not in PROVENANCE or confidence not in CONFIDENCE:
        raise ValueError("Choose a proposal type, provenance and confidence from the form.")
    locator = bounded_text(locator, "Evidence locator", maximum=500)
    legacy_parent, legacy_revision = _legacy_link(provenance, kind, locator)
    if parent_proposal_id is None and parent_revision is None:
        parent_proposal_id, parent_revision = legacy_parent, legacy_revision
    if parent_proposal_id is not None or parent_revision is not None:
        if (
            (provenance != "local_tool" and (provenance, kind) != ("human", "question"))
            or kind not in _DERIVED_KINDS
            or not isinstance(parent_proposal_id, str)
            or not re.fullmatch(r"[a-f0-9]{32}", parent_proposal_id)
            or type(parent_revision) is not int
            or not 1 <= parent_revision <= 2**63 - 1
            or legacy_parent
            and (legacy_parent, legacy_revision) != (parent_proposal_id, parent_revision)
        ):
            raise ValueError("A derived draft needs a valid reviewed inscription reference.")
    author = bounded_text(author, "Author", maximum=150)
    method = bounded_text(method, "Reading method or tool version", maximum=300, required=provenance == "local_tool")
    source_excerpt = bounded_text(source_excerpt, "Quoted passage from the reference", required=False)
    citation = bounded_text(
        citation,
        "Reference title and page or record locator",
        maximum=1200,
        required=kind == "historical_context" or bool(source_excerpt),
    )
    verbatim = bounded_text(verbatim, "Verbatim text", required=kind in {"transcription", "verso", "translation"})
    interpretation = bounded_text(
        interpretation,
        "Interpretation",
        required=kind
        in {"caption", "translation", "date_hypothesis", "location_hypothesis", "historical_context", "question"},
    )
    if proposal_key is not None and not (isinstance(proposal_key, str) and re.fullmatch(r"[0-9a-f]{32}", proposal_key)):
        raise ValueError("The import key must contain 32 lowercase hexadecimal characters.")
    if provenance == "recipient_feedback":
        if (
            kind != "caption"
            or not isinstance(feedback_ref, str)
            or not re.fullmatch(r"[0-9a-f]{32}", feedback_ref)
            or not isinstance(initial_review, tuple)
            or len(initial_review) != 2
        ):
            raise ValueError("Private feedback evidence requires a current, moderated caption suggestion.")
        reviewer = bounded_text(initial_review[0], "Reviewer", maximum=150)
        review_note = bounded_text(initial_review[1], "Review note", required=False)
    elif feedback_ref or initial_review:
        raise ValueError("An invitation feedback reference requires a moderated private suggestion.")
    values = (
        proposal_key or uuid4().hex,
        photo_id,
        source_photo_id,
        source_asset_ref,
        source["sha256"],
        kind,
        locator,
        verbatim,
        interpretation,
        provenance,
        author,
        method,
        confidence,
        feedback_ref,
        citation,
        source_excerpt,
        parent_proposal_id,
        parent_revision,
        datetime.now(UTC).isoformat(),
    )
    with _evidence_db(bundle, write=True) as connection:
        if parent_proposal_id is not None:
            linked = {
                "photo_id": photo_id,
                "source_photo_id": source_photo_id,
                "source_asset_ref": source_asset_ref,
                "source_sha256": source["sha256"],
                "kind": kind,
                "provenance": provenance,
                "locator": locator,
                "verbatim": verbatim,
                "parent_proposal_id": parent_proposal_id,
                "parent_revision": parent_revision,
            }
            if _current_parent(connection, linked) is None:
                raise ValueError(_STALE_DRAFT)
        if proposal_key is not None:
            existing = connection.execute(
                f"SELECT {_PROPOSAL_COLUMNS} FROM proposal WHERE id = ?", (proposal_key,)
            ).fetchone()
            if existing:
                if tuple(existing)[:-1] != values[:-1]:
                    raise ValueError("This import key already belongs to different proposal content.")
                return _row(connection, existing)
        connection.execute(
            f"INSERT INTO proposal ({_PROPOSAL_COLUMNS}) VALUES ({', '.join('?' for _ in values)})",
            values,
        )
        if initial_review:
            _append_decision(connection, values[0], "accepted", reviewer, interpretation, review_note, None)
        return _row(connection, connection.execute("SELECT * FROM proposal WHERE id = ?", (values[0],)).fetchone())


def _append_decision(connection, proposal_id, outcome, reviewer, text, reason, prior_revision):
    connection.execute(
        "INSERT INTO decision (proposal_id, outcome, reviewer, reviewed_text, reason, supersedes, reviewed_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (proposal_id, outcome, reviewer, text, reason, prior_revision, datetime.now(UTC).isoformat()),
    )


def decide(bundle, proposal_id, *, outcome, reviewer, reviewed_text="", reason="", prior_revision=None):
    if outcome not in {"accepted", "rejected", "undo"}:
        raise ValueError("Choose Accept, Reject or Undo.")
    reviewer = bounded_text(reviewer, "Reviewer", maximum=150)
    reason = bounded_text(reason, "Review note", required=outcome == "rejected")
    reviewed_text = bounded_text(reviewed_text, "Reviewed wording") if outcome == "accepted" else ""
    with _evidence_db(bundle, write=True) as connection:
        proposed = connection.execute("SELECT * FROM proposal WHERE id = ?", (proposal_id,)).fetchone()
        if not proposed:
            raise ValueError("Proposal is no longer available.")
        row = _row(connection, proposed)
        if row["state"] == "stale":
            raise ValueError(_STALE_DRAFT)
        current = row["decision"]
        if prior_revision != (current["revision"] if current else None):
            raise ValueError("This proposal was reviewed since you opened it. Reload to continue.")
        if outcome == "undo":
            if not current or current["outcome"] == "pending":
                raise ValueError("Choose a proposal with a current review to undo.")
            previous = row["decision_history"][0] if row["decision_history"] else None
            outcome = previous["outcome"] if previous else "pending"
            reviewed_text = previous["reviewed_text"] if previous else ""
            reason = f"Undid review revision {current['revision']}."
            if previous and previous["reason"]:
                reason += "\n" + previous["reason"]
        _append_decision(connection, proposal_id, outcome, reviewer, reviewed_text, reason, prior_revision)
        return _row(connection, proposed)
