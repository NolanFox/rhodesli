"""Explicit approvals and scoped exchange for the loopback curator desk."""

import hashlib
import io
import json
import re
import secrets
import time
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageOps

from scripts.curator_evidence import bounded_text, list_proposals, local_database, propose, stable_assets


PURPOSES = {
    "family_review": "Family review on this computer",
    "relative_copy": "Offline copy for a named relative",
    "private_handoff": "Private genealogy or storytelling handoff",
}
MAX_ITEMS = 12
MAX_DAYS = 30
_SCHEMA = """
CREATE TABLE IF NOT EXISTS approval (
    id TEXT PRIMARY KEY, collection_ref TEXT NOT NULL, batch_id TEXT NOT NULL,
    photo_id TEXT NOT NULL, asset_ref TEXT NOT NULL, purpose TEXT NOT NULL,
    credit TEXT NOT NULL, consent TEXT NOT NULL, approver TEXT NOT NULL, approved_at INTEGER NOT NULL,
    caption TEXT NOT NULL, caption_proposal TEXT NOT NULL, caption_revision INTEGER,
    caption_provenance TEXT NOT NULL, variant TEXT NOT NULL, image_sha256 TEXT NOT NULL,
    image BLOB NOT NULL, revoked_at INTEGER, authorized_destination TEXT NOT NULL,
    association_region TEXT NOT NULL, association_revision TEXT NOT NULL, person_ref TEXT NOT NULL,
    association_consent TEXT NOT NULL, private_label TEXT NOT NULL, handoff_context TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS approvals_collection ON approval(collection_ref, purpose, revoked_at);
CREATE TABLE IF NOT EXISTS invite (
    id TEXT PRIMARY KEY, code_hash TEXT NOT NULL UNIQUE, recipient TEXT NOT NULL,
    collection_ref TEXT NOT NULL, feedback_allowed INTEGER NOT NULL, mode TEXT NOT NULL,
    issued_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked_at INTEGER,
    session_hash TEXT UNIQUE, redeemed_at INTEGER
);
CREATE TABLE IF NOT EXISTS invite_item (
    invite_id TEXT NOT NULL REFERENCES invite(id), approval_id TEXT NOT NULL REFERENCES approval(id),
    position INTEGER NOT NULL, PRIMARY KEY(invite_id, approval_id)
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY, invite_id TEXT NOT NULL, approval_id TEXT NOT NULL,
    text TEXT NOT NULL, submitted_at INTEGER NOT NULL, outcome TEXT, reviewer TEXT,
    reviewed_text TEXT, review_note TEXT, reviewed_at INTEGER,
    UNIQUE(invite_id, approval_id),
    FOREIGN KEY(invite_id, approval_id) REFERENCES invite_item(invite_id, approval_id)
);
"""
_NAME = "curator-exchange.sqlite3"
_MIGRATIONS = {
    "approval": {
        column: "TEXT NOT NULL DEFAULT ''"
        for column in (
            "authorized_destination",
            "association_region",
            "association_revision",
            "person_ref",
            "association_consent",
            "private_label",
            "handoff_context",
        )
    },
    "invite": {"mode": "TEXT NOT NULL DEFAULT 'loopback'"},
}
_APPROVAL_FIELDS = (
    "id, collection_ref, batch_id, photo_id, asset_ref, purpose, credit, consent, approver, approved_at, "
    "caption, caption_proposal, caption_revision, caption_provenance, variant, image_sha256, revoked_at, "
    "authorized_destination, association_region, association_revision, person_ref, association_consent, private_label"
    ", instr(handoff_context, '\"evidence\":') > 0 AS has_source_evidence"
)


def _db(workspace, write=False):
    return local_database(workspace, _NAME, _SCHEMA, _MIGRATIONS, write=write, version=4)


def _hash_token(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _valid_token(token):
    return isinstance(token, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{43}", token))


def _selection(ids):
    if not 1 <= len(ids) <= MAX_ITEMS or len(set(ids)) != len(ids):
        raise ValueError(f"Select between 1 and {MAX_ITEMS} distinct approvals.")
    return ids


def collection_ref(bundle):
    data = json.loads((Path(bundle) / "receipt.json").read_text(encoding="utf-8"))
    return bounded_text(data.get("community_id"), "Collection reference", maximum=200)


def derivative_options(item):
    return [("photo", "Full-photo copy")] + [
        (f"crop:{region}", f"Region crop {i}") for i, region in enumerate(item.regions[1:], 1)
    ]


def derivative(item, variant):
    """Create a bounded JPEG from an explicitly selected photo surface or region crop."""
    if variant not in dict(derivative_options(item)):
        raise ValueError("Choose a photo or region from this item.")
    from scripts.curator_regions import active_crop

    if (region := variant.removeprefix("crop:")) in item.manual_region_ids:
        crop = active_crop(item.bundle, item.photo_id, region)
        if crop is None:
            raise ValueError("This marked region is no longer available for approval.")
        return crop
    bundle = item.bundle.resolve(strict=True)
    digests = set()
    if variant == "photo":
        folder = bundle / "raw_photos"
        path = bundle / item.photo["path"]
        digests = {row["sha256"] for row in stable_assets(bundle, item.photo_id)}
        if not digests:
            raise ValueError("The selected photo has no verified source asset.")
    else:
        folder = bundle / "crops"
        path = folder / f"{variant.removeprefix('crop:')}.jpg"
    if path.is_symlink() or path.resolve(strict=True).parent != folder:
        raise ValueError("The selected derivative source is outside this prepared bundle.")
    with path.open("rb") as source_file:
        if digests and hashlib.file_digest(source_file, "sha256").hexdigest() not in digests:
            raise ValueError("The selected photo no longer matches its intake receipt.")
        source_file.seek(0)
        with Image.open(source_file) as source:
            if source.width * source.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("The selected image is too large to make a local share copy.")
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1400, 1400))
    clean = Image.new("RGB", image.size)
    clean.paste(image)
    with io.BytesIO() as output:
        clean.save(output, format="JPEG", quality=84, optimize=True)
        return output.getvalue()


def _association(item, region, revision, consent, variant, purpose):
    if not any((region, revision, consent)):
        return ""
    if purpose != "private_handoff":
        raise ValueError("Genealogy associations are available for private handoff only.")
    if not region or not revision:
        raise ValueError("Choose a current human-confirmed association.")
    if variant.startswith("crop:") and region != variant.removeprefix("crop:"):
        raise ValueError("The approved genealogy association must match the selected region crop.")
    bounded_text(consent, "Association permission reference", maximum=500)
    current = item.head(region)
    if not current or current["state"] != "human_confirmed" or current["revision"] != revision:
        raise ValueError("The genealogy association has changed. Refresh and review the current revision.")
    return current["vault_person_ref"]


def approve(
    workspace,
    item,
    *,
    asset_ref,
    purpose,
    credit,
    consent,
    approver,
    caption_id="",
    caption_revision=None,
    variant="",
    expected_image_sha256="",
    authorized_destination="",
    association_region="",
    association_revision="",
    association_consent="",
    evidence_selection=(),
    include_association_note=False,
):
    asset = next((row for row in stable_assets(item.bundle, item.photo_id) if row["asset_ref"] == asset_ref), None)
    private_asset = next((row for row in item.assets if row["asset_ref"] == asset_ref), None)
    if asset is None or private_asset is None or private_asset["sha256"] != asset["sha256"]:
        raise ValueError("Select one stable asset belonging to this photo.")
    scope = collection_ref(item.bundle)
    if scope != item.collection_ref:
        raise ValueError("The photo's intake and preparation collection references disagree.")
    if purpose not in PURPOSES or not (caption_id or variant or evidence_selection or include_association_note):
        raise ValueError("Choose a permitted use and at least one reviewed item.")
    approved_caption = None
    if caption_id:
        approved_caption = next(
            (
                row
                for row in list_proposals(item.bundle, item.photo_id)
                if row["id"] == caption_id and row["kind"] == "caption" and row["state"] == "accepted"
            ),
            None,
        )
        if approved_caption is None:
            raise ValueError("This caption needs curator acceptance before sharing.")
        if caption_revision != approved_caption["decision"]["revision"]:
            raise ValueError("The caption was reviewed again. Reload and select the wording you want to approve.")
    credit = bounded_text(credit, "Source credit", maximum=500)
    consent = bounded_text(consent, "Permission reference", maximum=500)
    approver = bounded_text(approver, "Approver", maximum=150)
    if purpose in {"private_handoff", "relative_copy"}:
        name = "Authorized recipient name" if purpose == "relative_copy" else "Authorized destination"
        authorized_destination = bounded_text(
            authorized_destination, name, maximum=150 if purpose == "relative_copy" else 200
        ).strip()
    elif authorized_destination.strip():
        raise ValueError("Choose private handoff to approve a named export destination.")
    person_ref = _association(item, association_region, association_revision, association_consent, variant, purpose)
    projection = {}
    if evidence_selection or include_association_note:
        if purpose != "private_handoff":
            raise ValueError("Reviewed source details require a private genealogy handoff.")
        from scripts.curator_handoff_source import selected_evidence

        records = selected_evidence(item, evidence_selection)
        projection = {"original_sha256": asset["sha256"], "evidence": records}
        if include_association_note:
            if not person_ref:
                raise ValueError("Choose the reviewed identity and its separate permission before including its note.")
            projection["identification_note"] = item.head(association_region)["evidence"]
    if purpose == "private_handoff" and variant.startswith("crop:"):
        projection["crop_ref"] = variant.removeprefix("crop:")
    handoff_context = json.dumps(projection, ensure_ascii=False) if projection else ""
    image = reviewed_derivative(item, variant, expected_image_sha256) if variant else b""
    approval_id = uuid4().hex
    values = (
        approval_id,
        scope,
        item.batch_id,
        item.photo_id,
        asset_ref,
        purpose,
        credit,
        consent,
        approver,
        int(time.time()),
        approved_caption["decision"]["reviewed_text"] if approved_caption else "",
        caption_id,
        approved_caption["decision"]["revision"] if approved_caption else None,
        approved_caption["provenance"] if approved_caption else "",
        variant,
        hashlib.sha256(image).hexdigest() if image else "",
        image,
        authorized_destination,
        association_region,
        association_revision,
        person_ref,
        association_consent,
        " · ".join(
            part
            for part in (
                f"{private_asset['path']} ({private_asset['side']})",
                private_asset.get("album"),
                private_asset.get("branch"),
                private_asset.get("date"),
            )
            if part
        ),
        handoff_context,
    )
    with _db(workspace, write=True) as connection:
        connection.execute(
            "INSERT INTO approval (id, collection_ref, batch_id, photo_id, asset_ref, purpose, "
            "credit, consent, approver, approved_at, caption, caption_proposal, caption_revision, caption_provenance, "
            "variant, image_sha256, image, authorized_destination, association_region, association_revision, "
            "person_ref, association_consent, private_label, handoff_context)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            values,
        )
    return approval_id


def reviewed_derivative(item, variant, expected_sha256):
    """Require the same normalized bytes the curator was offered to preview."""
    try:
        image = derivative(item, variant)
    except OSError:
        raise ValueError("This preview is unavailable. Reload the sharing page and review a new copy.") from None
    if hashlib.sha256(image).hexdigest() != expected_sha256:
        raise ValueError("This image copy changed. Reload the sharing page and review the new preview.")
    return image


def list_approvals(workspace, scope):
    with _db(workspace) as connection:
        if connection is None:
            return []
        return [
            dict(row)
            for row in connection.execute(
                f"SELECT {_APPROVAL_FIELDS} FROM approval WHERE collection_ref = ? ORDER BY approved_at DESC, id",
                (scope,),
            )
        ]


def _approve_selection(connection, scope, ids, purpose, fields):
    ids = _selection(ids)
    if connection is None:
        raise ValueError("There are no eligible approvals.")
    rows = connection.execute(
        f"SELECT {fields} FROM approval WHERE id IN ({','.join('?' for _ in ids)})"
        " AND collection_ref = ? AND purpose = ? AND revoked_at IS NULL",
        (*ids, scope, purpose),
    )
    found = {row["id"]: row for row in rows}
    if found.keys() != set(ids):
        raise ValueError("Every selected approval must be active, from this collection and for this purpose.")
    if purpose == "private_handoff":
        copies = {(r["asset_ref"], r["variant"]) for r in found.values()}
        if len(copies) != len(ids):
            raise ValueError("Pick one current approval per source copy.")
    elif len({found[id]["asset_ref"] for id in ids}) != len(ids):
        raise ValueError("Pick one approval per asset.")
    return [found[id] for id in ids]


def _issue(workspace, scope, approval_ids, *, recipient, days, feedback_allowed, mode):
    recipient = bounded_text(recipient, "Recipient name or label", maximum=150).strip()
    if type(days) is not int or not 1 <= days <= MAX_DAYS:
        raise ValueError(f"Choose an expiry between 1 and {MAX_DAYS} days.")
    invite_id, code, now = uuid4().hex, secrets.token_urlsafe(32), int(time.time())
    expires_at = now + days * 86400
    with _db(workspace, write=True) as connection:
        if mode == "portable":
            rows = _approve_selection(connection, scope, approval_ids, "relative_copy", _APPROVAL_FIELDS + ", image")
            for row in rows:
                if row["authorized_destination"] != recipient:
                    raise ValueError("Every selected copy must be approved for this named relative.")
                if row["image_sha256"] and hashlib.sha256(row["image"]).hexdigest() != row["image_sha256"]:
                    raise ValueError("An approved image no longer matches its receipt.")
        else:
            rows = _approve_selection(connection, scope, approval_ids, "family_review", "id, asset_ref")
        connection.execute(
            "INSERT INTO invite (id, code_hash, recipient, collection_ref, feedback_allowed, mode, issued_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (invite_id, _hash_token(code), recipient, scope, int(bool(feedback_allowed)), mode, now, expires_at),
        )
        connection.executemany(
            "INSERT INTO invite_item VALUES (?, ?, ?)",
            ((invite_id, approval_id, index) for index, approval_id in enumerate(approval_ids)),
        )
    return invite_id, code, expires_at, rows


def issue(workspace, scope, approval_ids, *, recipient, days, feedback_allowed=False):
    invite_id, code, _, _ = _issue(
        workspace,
        scope,
        approval_ids,
        recipient=recipient,
        days=days,
        feedback_allowed=feedback_allowed,
        mode="loopback",
    )
    return invite_id, code


def issue_portable(workspace, scope, approval_ids, *, recipient, days):
    return _issue(
        workspace, scope, approval_ids, recipient=recipient, days=days, feedback_allowed=True, mode="portable"
    )


def list_invites(workspace, scope):
    with _db(workspace) as connection:
        if connection is None:
            return []
        return [
            dict(row)
            for row in connection.execute(
                "SELECT id, recipient, mode, feedback_allowed, issued_at, expires_at, revoked_at, redeemed_at, "
                "(SELECT count(*) FROM invite_item WHERE invite_id = invite.id) AS item_count, "
                "(SELECT count(*) FROM feedback WHERE invite_id = invite.id) AS reply_count "
                "FROM invite WHERE collection_ref = ? ORDER BY issued_at DESC, id",
                (scope,),
            )
        ]


def revoke(workspace, scope, record_id, *, invite):
    table = "invite" if invite else "approval"
    with _db(workspace, write=True) as connection:
        result = connection.execute(
            f"UPDATE {table} SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ? AND collection_ref = ?",
            (int(time.time()), record_id, scope),
        )
        if result.rowcount != 1:
            raise ValueError("This approval or invitation is unavailable in the selected collection.")


def redeem(workspace, code):
    if not _valid_token(code):
        return None
    session = secrets.token_urlsafe(32)
    with _db(workspace, write=True) as connection:
        result = connection.execute(
            "UPDATE invite SET session_hash = ?, redeemed_at = ? "
            "WHERE code_hash = ? AND mode = 'loopback' AND redeemed_at IS NULL AND revoked_at IS NULL AND expires_at > ? "
            "AND EXISTS (SELECT 1 FROM invite_item i JOIN approval a ON a.id = i.approval_id "
            "WHERE i.invite_id = invite.id AND a.revoked_at IS NULL)",
            (_hash_token(session), int(time.time()), _hash_token(code), int(time.time())),
        )
        return session if result.rowcount == 1 else None


def _session(connection, token):
    if connection is None or not _valid_token(token):
        return None
    return connection.execute(
        "SELECT id, feedback_allowed, expires_at FROM invite "
        "WHERE session_hash = ? AND mode = 'loopback' AND revoked_at IS NULL AND expires_at > ?",
        (_hash_token(token), int(time.time())),
    ).fetchone()


def recipient_view(workspace, session):
    with _db(workspace) as connection:
        active = _session(connection, session)
        if not active:
            return None
        items = connection.execute(
            "SELECT a.id, a.caption, a.credit, a.variant, f.id IS NOT NULL AS feedback_sent "
            "FROM invite_item i JOIN approval a ON a.id = i.approval_id "
            "LEFT JOIN feedback f ON f.approval_id = a.id AND f.invite_id = i.invite_id "
            "WHERE i.invite_id = ? AND a.revoked_at IS NULL ORDER BY i.position",
            (active["id"],),
        )
        return {"feedback_allowed": bool(active["feedback_allowed"]), "items": [dict(row) for row in items]}


def recipient_image(workspace, session, approval_id):
    with _db(workspace) as connection:
        active = _session(connection, session)
        if active:
            value = connection.execute(
                "SELECT a.image FROM invite_item i JOIN approval a ON a.id = i.approval_id "
                "WHERE i.invite_id = ? AND a.id = ? AND a.revoked_at IS NULL AND a.variant != ''",
                (active["id"], approval_id),
            ).fetchone()
            if value:
                return value["image"]
    return None


def close_session(workspace, token):
    if not _valid_token(token):
        return
    with _db(workspace, write=True) as connection:
        active = _session(connection, token)
        if active:
            connection.execute("UPDATE invite SET session_hash = NULL WHERE id = ?", (active["id"],))


def send_feedback(workspace, session, approval_id, text):
    text = bounded_text(text, "Suggestion", maximum=2000)
    with _db(workspace, write=True) as connection:
        active = _session(connection, session)
        if active is None or not active["feedback_allowed"]:
            raise ValueError("Private feedback is unavailable.")
        added = connection.execute(
            "INSERT INTO feedback (id, invite_id, approval_id, text, submitted_at) "
            "SELECT ?, i.invite_id, i.approval_id, ?, ? FROM invite_item i JOIN approval a ON a.id = i.approval_id "
            "WHERE i.invite_id = ? AND i.approval_id = ? AND a.revoked_at IS NULL "
            "ON CONFLICT(invite_id, approval_id) DO NOTHING",
            (uuid4().hex, text, int(time.time()), active["id"], approval_id),
        )
        if added.rowcount != 1:
            raise ValueError("This suggestion was already sent or the item is unavailable.")


def import_portable_feedback(workspace, scope, packet_id, token, suggestions):
    if not _valid_token(token):
        raise ValueError("This reply has an invalid packet receipt.")
    _selection([approval_id for approval_id, _ in suggestions])
    now = int(time.time())
    added = 0
    with _db(workspace, write=True) as connection:
        packet = connection.execute(
            "SELECT recipient FROM invite WHERE id = ? AND collection_ref = ? AND mode = 'portable' "
            "AND code_hash = ? AND revoked_at IS NULL AND expires_at > ?",
            (packet_id, scope, _hash_token(token), now),
        ).fetchone()
        if packet is None:
            raise ValueError("This reply is from an unavailable, expired or revoked packet in this collection.")
        for approval_id, text in suggestions:
            text = bounded_text(text, "Suggestion", maximum=2000)
            item = connection.execute(
                "SELECT f.text FROM invite_item i JOIN approval a ON a.id = i.approval_id "
                "LEFT JOIN feedback f ON f.approval_id = i.approval_id AND f.invite_id = i.invite_id "
                "WHERE i.invite_id = ? AND i.approval_id = ? AND a.collection_ref = ? "
                "AND a.purpose = 'relative_copy' AND a.authorized_destination = ? AND a.revoked_at IS NULL",
                (packet_id, approval_id, scope, packet["recipient"]),
            ).fetchone()
            if item is None:
                raise ValueError("A reply item is outside this packet or its permission was withdrawn.")
            if item["text"] is not None:
                if item["text"] != text:
                    raise ValueError("A different reply for one of these items was already imported.")
                continue
            connection.execute(
                "INSERT INTO feedback (id, invite_id, approval_id, text, submitted_at) VALUES (?, ?, ?, ?, ?)",
                (uuid4().hex, packet_id, approval_id, text, now),
            )
            added += 1
    return added


def list_feedback(workspace, scope, batch_id, photo_id):
    with _db(workspace) as connection:
        if connection is None:
            return []
        return [
            dict(row)
            for row in connection.execute(
                "SELECT f.*, i.recipient, a.asset_ref FROM feedback f JOIN invite i ON i.id = f.invite_id "
                "JOIN approval a ON a.id = f.approval_id WHERE a.collection_ref = ? AND a.batch_id = ? AND a.photo_id = ? "
                "ORDER BY f.submitted_at DESC, f.id",
                (scope, batch_id, photo_id),
            )
        ]


def review_feedback(workspace, scope, batch_id, photo_id, feedback_id, *, outcome, reviewer, text="", note=""):
    if outcome not in {"accepted", "rejected"}:
        raise ValueError("Choose Accept or Reject.")
    reviewer = bounded_text(reviewer, "Reviewer", maximum=150)
    note = bounded_text(note, "Review note", required=outcome == "rejected")
    text = bounded_text(text, "Reviewed wording") if outcome == "accepted" else ""
    with _db(workspace, write=True) as connection:
        result = connection.execute(
            "UPDATE feedback SET outcome = ?, reviewer = ?, reviewed_text = ?, review_note = ?, reviewed_at = ? "
            "WHERE id = ? AND outcome IS NULL AND approval_id IN "
            "(SELECT id FROM approval WHERE collection_ref = ? AND batch_id = ? AND photo_id = ?)",
            (outcome, reviewer, text, note, int(time.time()), feedback_id, scope, batch_id, photo_id),
        )
        if result.rowcount != 1:
            raise ValueError("This suggestion is unavailable or has already been reviewed.")


def promote_feedback(workspace, item, feedback_id, reviewed_at):
    feedback = next(
        (
            row
            for row in list_feedback(workspace, item.collection_ref, item.batch_id, item.photo_id)
            if row["id"] == feedback_id
        ),
        None,
    )
    if feedback is None or feedback["outcome"] != "accepted":
        raise ValueError("Accept this private suggestion before using it as caption evidence.")
    if feedback["reviewed_at"] != reviewed_at:
        raise ValueError("This feedback review is out of date. Reopen the sharing page.")
    key = hashlib.sha256(f"recipient-feedback/1\0{feedback_id}\0{item.photo_id}".encode()).hexdigest()[:32]
    return propose(
        item.bundle,
        item.photo_id,
        source_photo_id=item.photo_id,
        source_asset_ref=feedback["asset_ref"],
        locator="Private invitation feedback about this asset",
        kind="caption",
        verbatim=feedback["text"],
        interpretation=feedback["reviewed_text"],
        provenance="recipient_feedback",
        author=feedback["recipient"],
        proposal_key=key,
        feedback_ref=feedback_id,
        initial_review=(feedback["reviewer"], feedback["review_note"]),
    )


def _export_association(row, item):
    if not row["person_ref"]:
        return None
    current = item.head(row["association_region"]) if item and item.collection_ref == row["collection_ref"] else None
    if (
        not current
        or current["revision"] != row["association_revision"]
        or current["state"] != "human_confirmed"
        or current["vault_person_ref"] != row["person_ref"]
    ):
        raise ValueError(
            "An approved genealogy association changed. Withdraw the approval and review the new revision."
        )
    return {
        "person_ref": row["person_ref"],
        "region_ref": row["association_region"],
        "review_revision": row["association_revision"],
        "association_permission": row["association_consent"],
    }


def export_bundle(workspace, scope, approval_ids, *, destination, lookup=None, withdrawals_only=False, scan_desk=None):
    """Create a scoped private ZIP containing only re-encoded approvals and a hash receipt."""
    destination = bounded_text(destination, "Authorized destination", maximum=200).strip()
    output = io.BytesIO()
    with _db(workspace) as connection, ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        rows = [] if withdrawals_only else _approve_selection(
            connection, scope, approval_ids, "private_handoff", _APPROVAL_FIELDS + ", image, handoff_context"
        )
        withdrawn = [row[0] for row in connection.execute(
            "SELECT id FROM approval WHERE collection_ref=? AND authorized_destination=? "
            "AND purpose='private_handoff' AND revoked_at IS NOT NULL ORDER BY id", (scope, destination)
        )] if connection is not None else []
        if withdrawals_only and (approval_ids or not withdrawn):
            raise ValueError("No withdrawals are available for that destination.")
        receipt = {
            "schema": "rhodesli-private-exchange/1",
            "purpose": "private_handoff",
            "collection_ref": scope,
            "destination": destination,
            "exported_at": int(time.time()),
            "withdrawn_approvals": withdrawn,
            "assets": [],
        }
        scan_items = []
        for index, row in enumerate(rows, 1):
            if destination != row["authorized_destination"]:
                raise ValueError("Every selected approval must match this authorized destination.")
            item = lookup(row["batch_id"], row["photo_id"]) if lookup else None
            if scan_desk is not None and row["variant"] == "photo":
                if item is None or item.collection_ref != scope:
                    raise ValueError("Reopen the selected source scans to include their comparison.")
                if row["asset_ref"] == item.primary["asset_ref"] and not item.is_companion:
                    scan_items.append((row["id"], item))
            association = _export_association(row, item)
            context = json.loads(row["handoff_context"]) if row["handoff_context"] else {}
            crop_ref = context.pop("crop_ref", "")
            if context:
                from scripts.curator_handoff_source import check_current

                check_current(item, context)
            if row["caption_proposal"]:
                if not item or not any(entry["id"] == row["caption_proposal"] and entry["state"] == "accepted"
                                       and entry["decision"]["revision"] == row["caption_revision"]
                                       for entry in list_proposals(item.bundle, item.photo_id)):
                    raise ValueError("The approved caption changed. Review its current wording and approve again.")
            digest = row["image_sha256"]
            filename = None
            if digest:
                if hashlib.sha256(row["image"]).hexdigest() != digest:
                    raise ValueError("An approved copy no longer matches its receipt.")
                filename = f"photos/photo-{index}.jpg"
                archive.writestr(filename, row["image"])
            receipt["assets"].append(
                {
                    "asset_ref": row["asset_ref"],
                    "approval_ref": row["id"],
                    "approved_caption": row["caption"] or None,
                    "caption_provenance": row["caption_provenance"] or None,
                    "caption_review": {"proposal": row["caption_proposal"], "revision": row["caption_revision"]}
                    if row["caption_proposal"]
                    else None,
                    "derivative": filename,
                    "sha256": digest or None,
                    "source_credit": row["credit"],
                    "derivative_type": (
                        "region_crop"
                        if row["variant"].startswith("crop:")
                        else "full_photo"
                        if row["variant"]
                        else None
                    ),
                    "genealogy_association": association,
                    **({"crop_ref": crop_ref} if crop_ref else {}),
                    **({"source_context": context} if context else {}),
                    "consent": {
                        "reference": row["consent"],
                        "approved_by": row["approver"],
                        "approved_at": row["approved_at"],
                    },
                }
            )
        if len(scan_items) > 1:
            from scripts.curator_handoff_scans import selected_reviews

            reviews = selected_reviews(scan_desk, scan_items)
            if reviews:
                receipt["scan_reviews"] = reviews
        archive.writestr("receipt.json", json.dumps(receipt, ensure_ascii=False, indent=2))
    return output.getvalue()
