"""Materialize a fresh, private review snapshot for the vault and its story exporter."""

from datetime import UTC, datetime
from hashlib import sha256
import ctypes
import errno
import json
import os
from pathlib import Path
import re
import tempfile
import sys

import yaml

from scripts import curator_genealogy
from scripts.curator_handoff import ledger, private_path
from scripts.curator_handoff_scans import active_reviews
from rhodesli_ml.importers.gedcom_parser import parse_gedcom


def _resolve_people(scope, rows, files):
    wanted = {
        a["genealogy_association"]["person_ref"]
        for a, _ in rows
        if a["genealogy_association"] and a["genealogy_association"]["person_ref"].startswith("gedcom:")
    }
    resolved = {}
    for path in files:
        with Path(path).open("rb") as doc:
            raw = doc.read(curator_genealogy.MAX_GEDCOM_BYTES + 1)
        text, _ = curator_genealogy._header_details(raw)
        digest = sha256(raw).hexdigest()
        # Hash and parse the same snapshot, even when the source export is being replaced.
        with tempfile.TemporaryDirectory(prefix="rhodesli-tree-") as temp:
            local = Path(temp) / "tree.ged"
            local.write_text(text, encoding="utf-8")
            parsed = parse_gedcom(str(local))
        for pointer, individual in parsed.individuals.items():
            ref = curator_genealogy._ref(scope, digest, pointer)
            if ref in wanted:
                resolved[ref] = {"gedcom_xref": pointer, "gedcom_sha256": digest, "display_name": individual.full_name}
    if files and wanted - resolved.keys():
        raise ValueError("Choose the exact local GEDCOM snapshot for each approved person record.")
    return resolved


def _frontmatter(data):
    return "---\n" + yaml.safe_dump(data, allow_unicode=True, sort_keys=False) + "---\n\n"


def _literal(text):
    """Render every approved caption as a literal string in the site's MDX compiler."""
    # JSON quoting keeps quotes, JSX and line-initial MDX import/export declarations in the string.
    return "{" + json.dumps(text, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e") + "}"


def _dossier(scope, source_id, row, person, image):
    context = row.get("source_context") or {}
    metadata = {
        "type": "source",
        "source_id": source_id,
        "source_class": "derivative_user_curated",
        "title": row["approved_caption"] or row["source_credit"],
        "audience": "private",
        "record_date": None,
        "provenance": {
            "obtained_from": "Rhodesli private handoff",
            "collection_id": scope,
            "filing_reference": row["asset_ref"],
            "source_credit": row["source_credit"],
        },
        "original_image": None,
        "derivative_image": image,
        "image_format": "jpeg" if image else None,
        "related_people": [],
        "related_hypotheses": [],
        "original_sha256": context.get("original_sha256") or row.get("scan_original_sha256"),
        "derivative_sha256": row["sha256"],
        "crop_ref": row.get("crop_ref"),
        "approval_ref": row["approval_ref"],
        "transfer_consent": row["consent"],
        "caption_review": row["caption_review"],
        "caption_provenance": row["caption_provenance"],
        "genealogy_association": person,
        "identification_note": context.get("identification_note"),
        "reviewed_evidence": context.get("evidence", []),
    }
    body = ["# Photograph evidence", "", row["source_credit"]]
    if related := row.get("same_scan_sources"):
        metadata["same_scan_sources"] = related
        body += [
            "",
            "## Other source for the same photograph",
            "",
            "The curator reviewed these scans as reproductions of the same photograph.",
        ]
        for other in related:
            body += ["", f"[Open the other source dossier]({other['source_id']}.md)", other["source_credit"]]

    if image:
        body += ["", f"![Approved photographic derivative]({image.removeprefix('sources/')})"]
    if row["approved_caption"]:
        body += ["", "## Reviewed caption", "", row["approved_caption"]]
    if person:
        body += ["", "## Human identification", "", person.get("display_name") or person["person_ref"]]
    for record in context.get("evidence", []):
        body += [
            "",
            "## " + record["kind"].replace("_", " ").capitalize(),
            "",
            record["wording"],
            "",
            "Source location — " + record["locator"],
        ]
        if record["citation"]:
            body.append(record["citation"])
    return _frontmatter(metadata) + "\n".join(body) + "\n"


def _source_copy(row):
    # Older packets may carry the exact region only in their separately consented association.
    association = row.get("genealogy_association") or {}
    region = None
    if row["derivative_type"] == "region_crop":
        region = row.get("crop_ref") or association.get("region_ref")
    return row["asset_ref"], row["derivative_type"], region


def _source_id(scope, row):
    key = sha256(json.dumps([scope, *_source_copy(row)], ensure_ascii=False).encode()).hexdigest()[:24]
    return f"photo-{key}"


def _write_snapshot(root, story, scope, rows, people, version, *, empty_date=None):
    sources = root / "sources"
    staging = root / "export_staging" / story
    approved = staging / "approved"
    (sources / "_images").mkdir(parents=True)
    approved.mkdir(parents=True)
    assets, story_body = [], []
    edition = "Photo evidence " + version[:20]
    date = "1970-01-01"
    for row, image in rows:
        # Keep filenames stable when a corrected permission replaces an earlier approval.
        name = _source_id(scope, row)
        association = row["genealogy_association"]
        person = {**association, **people.get(association["person_ref"], {})} if association else None
        image_name = name + ".jpg"
        if image:
            (sources / "_images" / image_name).write_bytes(image)
            (approved / image_name).write_bytes(image)
            assets.append(
                {
                    "id": name,
                    "source": image_name,
                    "target": image_name,
                    "rights": row["consent"]["reference"],
                    "people": None,
                    "pixel_review": "pending",
                    "publication_permission": "pending",
                }
            )
            story_body.append(f"![Reviewed photograph](/stories/{story}/{image_name})")
        if row["approved_caption"]:
            story_body.append(_literal(row["approved_caption"]))
        story_body.append("Credit — " + _literal(row["source_credit"]))
        date = max(date, datetime.fromtimestamp(row["consent"]["approved_at"], UTC).date().isoformat())
        dossier = _dossier(scope, name, row, person, "sources/_images/" + image_name if image else None)
        (sources / (name + ".md")).write_text(dossier, encoding="utf-8")
    metadata = {
        "title": "Photograph review",
        "dek": "Photographs selected for editorial review.",
        "status": "preview",
        "date": date if rows else (empty_date or datetime.now(UTC).date().isoformat()),
        "evidencePacketVersion": edition,
        "theme": "Photographic evidence",
        "people": [],
    }
    mdx = _frontmatter(metadata) + "\n\n".join(story_body or ["No current photo approvals."]) + "\n"
    (approved / (story + ".mdx")).write_text(mdx, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "manifest_version": version,
        "status": "draft",
        "assets": assets,
        "story_text": [
            {
                "slug": story,
                "evidence_packet": edition,
                "privacy_review": "pending",
                "publication_permission": "pending",
                "sha256": sha256(mdx.encode()).hexdigest(),
                "people": None,
            }
        ],
    }
    (staging / "export-manifest.yaml").write_text(
        yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def current_edition(db):
    endpoint = db.execute("SELECT * FROM endpoint").fetchone()
    if not endpoint:
        raise ValueError("Receive a private handoff first.")
    rows = [
        (json.loads(data), image)
        for data, image in db.execute(
            "SELECT data,image FROM approvals WHERE id NOT IN (SELECT id FROM withdrawals) ORDER BY id"
        )
    ]
    keys = {_source_copy(r) for r, _ in rows}
    if len(keys) != len(rows):
        raise ValueError(
            "Multiple active approvals cover the same source copy. Send its superseded approval withdrawals."
        )
    by_approval = {row["approval_ref"]: row for row, _ in rows}
    reviews = active_reviews(db)
    for left, right, a, b, revision in reviews:
        for current, other_id, own_digest, other_digest in ((left, right, a, b), (right, left, b, a)):
            row, other = by_approval[current], by_approval[other_id]
            row.setdefault("same_scan_sources", []).append(
                {
                    "source_id": _source_id(endpoint[0], other),
                    "source_credit": other["source_credit"],
                    "original_sha256": other_digest,
                    "review_revision": revision,
                }
            )
            row["scan_original_sha256"] = own_digest
    edition = [endpoint, [r["approval_ref"] for r, _ in rows]]
    if reviews:
        edition.append(reviews)
    version = sha256(json.dumps(edition).encode()).hexdigest()
    return endpoint, rows, version


def promote_new(stage, output):
    # rename() may overwrite a newly created empty directory. Ask the kernel to publish
    # the fully prepared sibling only if the destination still has no directory entry.
    libc = ctypes.CDLL(None, use_errno=True)
    source, target = os.fsencode(stage), os.fsencode(output)
    if sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        result = libc.renamex_np(source, target, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        result = libc.renameat2(-100, source, -100, target, 1)  # AT_FDCWD, RENAME_NOREPLACE
    else:
        raise ValueError("This system cannot atomically publish a new preview directory.")
    if result != 0:
        error = ctypes.get_errno()
        if error in (errno.EEXIST, errno.ENOTEMPTY):
            raise ValueError("Another operation already created this snapshot destination.")
        raise OSError(error, os.strerror(error), str(output))


def prepare(workspace, output, story, *, gedcom=None, execute=False):
    if not isinstance(story, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", story):
        raise ValueError("Choose a lowercase site story slug.")
    output = private_path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new private snapshot folder outside the archive checkout.")
    files = [gedcom] if isinstance(gedcom, (str, Path)) else gedcom or []
    with ledger(workspace, execute=False) as db:
        endpoint, rows, version = current_edition(db)
    resolved = _resolve_people(endpoint[0], rows, files)
    if execute:
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output.parent, prefix=".handoff-") as tmp:
            stage = Path(tmp) / "snapshot"
            stage.mkdir(mode=0o700)
            _write_snapshot(stage, story, endpoint[0], rows, resolved, version)
            promote_new(stage, output)
    return {"active_approvals": len(rows), "resolved_people": len(resolved), "version": version, "site_status": "draft"}
