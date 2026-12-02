"""Project a curator's scan comparison into explicitly selected private source dossiers."""

from itertools import combinations
import re

from scripts import curator_similar
from scripts.curator_evidence import local_database
from scripts.curator_exchange import MAX_ITEMS

_TABLE = """CREATE TABLE IF NOT EXISTS handoff_scan_reviews(
    left_approval TEXT NOT NULL, right_approval TEXT NOT NULL, left_sha256 TEXT NOT NULL,
    right_sha256 TEXT NOT NULL, revision INTEGER NOT NULL, decision TEXT NOT NULL,
    PRIMARY KEY(left_approval,right_approval))"""


def selected_reviews(desk, approval_items):
    """Send the current decision only for a selected pair that a human has linked at least once."""
    result = []
    checked = set()
    with local_database(desk.workspace, curator_similar._LEDGER, curator_similar._SCHEMA, {}) as db:
        if db is None:
            return result
        for (left, first), (right, second) in combinations(sorted(approval_items), 2):
            if not curator_similar.eligible(first, second):
                continue
            pair, members = curator_similar._members(first, second)
            head = db.execute(
                "SELECT revision,decision FROM scan_review r WHERE pair_id=? AND members=? AND collection_ref=? "
                "AND EXISTS (SELECT 1 FROM scan_review prev WHERE prev.pair_id=r.pair_id "
                "AND prev.decision='same_scan') ORDER BY revision DESC LIMIT 1",
                (pair, members, first.collection_ref),
            ).fetchone()
            if not head:
                continue
            sources = []
            for approval, item in ((left, first), (right, second)):
                ref = item.primary["asset_ref"]
                if approval not in checked and desk.original(item, ref) is None:
                    raise ValueError("A selected scan no longer matches its original checksum.")
                checked.add(approval)
                sources.append({"approval_ref": approval, "original_sha256": item.primary["sha256"]})
            result.append(
                {
                    "members": sources,
                    "revision": head["revision"],
                    "decision": "same_scan" if head["decision"] == "same_scan" else "withdrawn",
                }
            )
    return result


def validated_rows(reviews, assets):
    """Require both complete source approvals in this receipt. Exclude all free-text fields."""
    if not isinstance(reviews, list) or len(reviews) > MAX_ITEMS * (MAX_ITEMS - 1) // 2:
        raise ValueError("Invalid number of scan comparisons.")
    seen = set()
    originals = {}
    by_id = {row["approval_ref"]: row for row in assets}
    result = []
    for review in reviews:
        if not isinstance(review, dict) or set(review) != {"members", "revision", "decision"}:
            raise ValueError("Unexpected scan comparison fields.")
        revision, decision, pair = review["revision"], review["decision"], review["members"]
        if (
            type(revision) is not int
            or not 0 < revision < 2**63
            or decision not in ("same_scan", "withdrawn")
            or not isinstance(pair, list)
            or len(pair) != 2
        ):
            raise ValueError("Invalid scan comparison revision, state or pair.")
        members = []
        for member in pair:
            if not isinstance(member, dict) or set(member) != {"approval_ref", "original_sha256"}:
                raise ValueError("Invalid scan comparison member.")
            approval, digest = member["approval_ref"], member["original_sha256"]
            row = by_id.get(approval) if isinstance(approval, str) else None
            if not row or row["derivative_type"] != "full_photo":
                raise ValueError("Both scan comparison members must be selected full photographs.")
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Invalid original scan checksum.")
            context = row.get("source_context") or {}
            if context.get("original_sha256", digest) != digest:
                raise ValueError("The scan comparison disagrees with the selected source checksum.")
            if originals.setdefault(approval, digest) != digest:
                raise ValueError("One approval names inconsistent original scan checksums.")
            members.append((approval, digest))
        (left, a), (right, b) = sorted(members)
        if a == b or by_id[left]["asset_ref"] == by_id[right]["asset_ref"] or (left, right) in seen:
            raise ValueError("Expected two distinct scans and one review of the pair.")
        seen.add((left, right))
        result.append((left, right, a, b, revision, decision))
    return result


def _available(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='handoff_scan_reviews'").fetchone()


def apply_reviews(db, rows, retired, *, execute):
    if not rows:
        return 0
    changed = 0
    available = _available(db)
    if execute and not available:
        db.execute(_TABLE)
    if available:
        for approval, digest in {
            (ref, sha) for left, right, a, b, _, _ in rows for ref, sha in ((left, a), (right, b))
        }:
            conflict = db.execute(
                "SELECT 1 FROM handoff_scan_reviews WHERE (left_approval=? AND left_sha256<>?) "
                "OR (right_approval=? AND right_sha256<>?) LIMIT 1",
                (approval, digest, approval, digest),
            ).fetchone()
            if conflict:
                raise ValueError("One approval names inconsistent original scan checksums.")
    for left, right, a, b, revision, decision in rows:
        if left in retired or right in retired:
            continue
        prior = (
            db.execute(
                "SELECT left_sha256,right_sha256,revision,decision FROM handoff_scan_reviews "
                "WHERE left_approval=? AND right_approval=?",
                (left, right),
            ).fetchone()
            if available
            else None
        )
        if prior and (prior[:2] != (a, b) or (prior[2] == revision and prior[3] != decision)):
            raise ValueError("The same scan comparison conflicts with earlier evidence.")
        if prior and prior[2] >= revision:
            continue
        changed += 1
        if execute:
            db.execute(
                "INSERT INTO handoff_scan_reviews VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(left_approval,right_approval) DO UPDATE SET revision=excluded.revision,decision=excluded.decision",
                (left, right, a, b, revision, decision),
            )
    return changed


def active_reviews(db):
    if not _available(db):
        return []
    return db.execute(
        "SELECT left_approval,right_approval,left_sha256,right_sha256,revision FROM handoff_scan_reviews "
        "WHERE decision='same_scan' AND left_approval NOT IN (SELECT id FROM withdrawals) "
        "AND right_approval NOT IN (SELECT id FROM withdrawals) ORDER BY left_approval,right_approval"
    ).fetchall()
