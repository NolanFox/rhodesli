"""Receive reviewed Rhodesli evidence into private staging and prepare a genealogy preview.

Run python -m scripts.curator_handoff --help for commands. Writes require --execute.
"""

import argparse
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
from zipfile import BadZipFile, ZipFile

from PIL import Image

from scripts.curator_evidence import CONFIDENCE, KINDS, PROVENANCE, bounded_text
from scripts.curator_exchange import MAX_ITEMS

MAX_PACKET = 50 * 1024 * 1024
_DB = "handoff.sqlite3"
_SCHEMA = """
CREATE TABLE endpoint(collection_ref TEXT NOT NULL, destination TEXT NOT NULL);
CREATE TABLE approvals(id TEXT PRIMARY KEY, data TEXT NOT NULL, image BLOB);
CREATE TABLE withdrawals(id TEXT PRIMARY KEY);
"""
_ASSET_FIELDS = {
    "approval_ref",
    "asset_ref",
    "approved_caption",
    "caption_provenance",
    "caption_review",
    "consent",
    "source_credit",
    "sha256",
    "derivative",
    "derivative_type",
    "genealogy_association",
    "source_context",
    "crop_ref",
}


def _ref(value, length):
    if not isinstance(value, str) or not re.fullmatch(rf"[a-f0-9]{{{length}}}", value):
        raise ValueError("Invalid receipt reference or checksum.")
    return value


def _text(value, limit=4000):
    return bounded_text(value, "Receipt field", maximum=limit)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("A receipt field occurs twice.")
        obj[key] = value
    return obj


def _validate_asset(row):
    if not isinstance(row, dict) or set(row) - _ASSET_FIELDS:
        raise ValueError("Unsupported asset fields.")
    _ref(row["approval_ref"], 32)
    _text(row["asset_ref"], 200)
    _text(row["source_credit"], 500)
    kind = row["derivative_type"]
    if kind not in {None, "full_photo", "region_crop"} or bool(row["derivative"]) != bool(kind):
        raise ValueError("Expected the approved derivative type and file together.")
    consent = row["consent"]
    _text(consent["reference"], 500)
    _text(consent["approved_by"], 150)
    if type(consent["approved_at"]) is not int or not 0 <= consent["approved_at"] <= 253402300799:
        raise ValueError("Invalid approval timestamp.")
    if row["approved_caption"] is not None:
        _text(row["approved_caption"])
        review = row["caption_review"]
        _ref(review["proposal"], 32)
        if type(review["revision"]) is not int or review["revision"] < 1 or row["caption_provenance"] not in PROVENANCE:
            raise ValueError("Invalid caption review.")
    elif row["caption_review"] is not None or row["caption_provenance"] is not None:
        raise ValueError("Caption provenance must accompany approved wording.")
    if "crop_ref" in row:
        _text(row["crop_ref"], 200)
        if row["derivative_type"] != "region_crop":
            raise ValueError("The region reference must belong to a crop.")
    association = row["genealogy_association"]
    if association is not None:
        for field in ("person_ref", "region_ref", "review_revision", "association_permission"):
            _text(association[field], 500)
        if row.get("crop_ref") and row["crop_ref"] != association["region_ref"]:
            raise ValueError("The identification must refer to this approved crop.")
    context = row.get("source_context")
    if "source_context" in row:
        _ref(context["original_sha256"], 64)
        records = context["evidence"]
        note = context.get("identification_note")
        if note is not None:
            _text(note)
            if not association:
                raise ValueError("An identification note must accompany the consented association.")
        if not isinstance(records, list) or len(records) > 12 or not (records or note):
            raise ValueError("Invalid reviewed evidence selection.")
        for record in records:
            _ref(record["proposal"], 32)
            _ref(record["source_sha256"], 64)
            if (
                record["kind"] not in KINDS
                or record["provenance"] not in PROVENANCE
                or record["confidence"] not in CONFIDENCE
                or type(record["revision"]) is not int
                or record["revision"] < 1
            ):
                raise ValueError("Invalid reviewed evidence.")
            for key in ("source_asset_ref", "locator", "wording"):
                _text(record[key])
            bounded_text(record["citation"], "Citation", maximum=1200, required=False)
    if not any((row["derivative"], row["approved_caption"], context)):
        raise ValueError("An approval contains no reviewed material.")


def read_packet(path, destination, *, with_scan_reviews=False):
    path = Path(path)
    if path.stat().st_size > MAX_PACKET:
        raise ValueError("The transfer exceeds the private packet limit.")
    try:
        with ZipFile(path) as archive:
            files = archive.infolist()
            if (
                len(files) > MAX_ITEMS + 1
                or sum(info.file_size for info in files) > MAX_PACKET
                or len({info.filename for info in files}) != len(files)
            ):
                raise ValueError("Unexpected packet size or duplicate entries.")
            if archive.getinfo("receipt.json").file_size > 4 * 1024 * 1024:
                raise ValueError("Receipt exceeds the private packet limit.")
            data = json.loads(archive.read("receipt.json"), object_pairs_hook=_unique)
            if data["schema"] != "rhodesli-private-exchange/1" or data["purpose"] != "private_handoff":
                raise ValueError("Choose a Rhodesli private genealogy handoff.")
            if data["destination"] != _text(destination, 200):
                raise ValueError("This packet was approved for a different destination.")
            scope = _text(data["collection_ref"], 200)
            if type(data["exported_at"]) is not int or data["exported_at"] < 0:
                raise ValueError("Invalid export timestamp.")
            withdrawn = data.get("withdrawn_approvals", [])
            if not isinstance(withdrawn, list):
                raise ValueError("Invalid withdrawal list.")
            retired = {_ref(value, 32) for value in withdrawn}
            if len(retired) != len(withdrawn):
                raise ValueError("Duplicate withdrawal reference.")
            rows = data["assets"]
            if not isinstance(rows, list) or len(rows) > MAX_ITEMS or (not rows and not retired):
                raise ValueError("Invalid approval selection.")
            objects, used = {}, {"receipt.json"}
            for row in rows:
                _validate_asset(row)
                approval = row["approval_ref"]
                if approval in objects or approval in retired:
                    raise ValueError("Conflicting approval in this packet.")
                filename, image = row["derivative"], None
                if filename is not None:
                    if not re.fullmatch(r"photos/photo-[1-9][0-9]*\.jpg", filename) or filename in used:
                        raise ValueError("Unexpected derivative reference.")
                    image = archive.read(filename)
                    if hashlib.sha256(image).hexdigest() != _ref(row["sha256"], 64):
                        raise ValueError("Derivative differs from its approved checksum.")
                    with Image.open(io.BytesIO(image)) as im:
                        if (
                            im.format != "JPEG"
                            or max(im.size) > 1400
                            or im.getexif()
                            or any(key in im.info for key in ("exif", "xmp", "icc_profile", "comment"))
                        ):
                            raise ValueError("Expected a metadata-clean approved JPEG copy.")
                        im.load()
                    used.add(filename)
                elif row["sha256"] is not None:
                    raise ValueError("A derivative was missing.")
                # ZIP positions vary with selection. They do not change the approved content.
                objects[approval] = (
                    json.dumps({k: v for k, v in row.items() if k != "derivative"}, sort_keys=True, ensure_ascii=False),
                    image,
                )
            from scripts.curator_handoff_scans import validated_rows

            scan_reviews = validated_rows(data.get("scan_reviews", []), rows)
            if set(archive.namelist()) != used:
                raise ValueError("Packet contains unapproved files.")
    except (BadZipFile, KeyError, TypeError, UnicodeError, IndexError) as exc:
        raise ValueError("Malformed private handoff receipt.") from exc
    return (scope, objects, retired, scan_reviews) if with_scan_reviews else (scope, objects, retired)


def private_path(directory):
    path = Path(directory).expanduser().absolute()
    folder = path.resolve()
    checkout = Path(__file__).resolve().parents[1]
    if (
        path.is_symlink()
        or folder.is_relative_to(checkout)
        or folder in checkout.parents
        or any((ancestor / ".git").exists() for ancestor in (folder, *folder.parents))
    ):
        raise ValueError("Use a dedicated private folder outside every Git checkout.")
    return folder


@contextmanager
def ledger(directory, *, execute):
    folder = private_path(directory)
    if execute:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            raise ValueError("Choose a private receiving folder (mode 0700).")
    path = folder / _DB
    if path.is_symlink():
        raise ValueError("The receiver ledger must be a regular file.")
    if not path.exists() and not execute:
        db = sqlite3.connect(":memory:")
    else:
        if execute:
            os.close(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600))
        db = sqlite3.connect(path.as_uri() + ("?mode=rw" if execute else "?mode=ro"), uri=True)
    try:
        db.execute("BEGIN IMMEDIATE" if execute else "BEGIN")
        exists = db.execute("SELECT name FROM sqlite_master WHERE name='endpoint'").fetchone()
        if not exists:
            for statement in _SCHEMA.strip().split(";"):
                if statement.strip():
                    db.execute(statement)
        yield db
        if execute:
            db.commit()
    finally:
        db.close()


def receive(packet, workspace, destination, *, execute=False):
    from scripts.curator_handoff_scans import apply_reviews

    scope, objects, retired, reviews = read_packet(packet, destination, with_scan_reviews=True)
    with ledger(workspace, execute=execute) as db:
        endpoint = db.execute("SELECT * FROM endpoint").fetchone()
        if endpoint and endpoint != (scope, destination):
            raise ValueError("This receiver belongs to another archive collection or destination.")
        if not endpoint and execute:
            db.execute("INSERT INTO endpoint VALUES (?,?)", (scope, destination))
        added = 0
        previous = {r[0] for r in db.execute("SELECT id FROM withdrawals")}
        for approval, (data, image) in objects.items():
            existing = db.execute("SELECT data FROM approvals WHERE id=?", (approval,)).fetchone()
            if existing and existing[0] != data:
                raise ValueError("This approval reference already names different evidence.")
            if not existing and approval not in previous:
                added += 1
                if execute:
                    db.execute("INSERT INTO approvals VALUES (?,?,?)", (approval, data, image))
        review_count = apply_reviews(db, reviews, retired | previous, execute=execute)
        if execute:
            db.executemany("INSERT OR IGNORE INTO withdrawals VALUES (?)", ((r,) for r in retired))
        result = {"collection": scope, "new_approvals": added, "new_withdrawals": len(retired - previous)}
        if reviews:
            result["updated_scan_reviews"] = review_count
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    load = commands.add_parser("receive", help="Check and import a packet or withdrawal notice.")
    load.add_argument("packet", type=Path)
    load.add_argument("--destination", required=True)
    preview = commands.add_parser("prepare", help="Prepare private source dossiers and unapproved site staging.")
    preview.add_argument("--output", type=Path, required=True, help="New private snapshot directory")
    preview.add_argument("--story", required=True, help="Site story slug")
    preview.add_argument("--gedcom", type=Path, action="append", help="Exact local GEDCOM used in the curator desk")
    build = commands.add_parser(
        "render", help="Check and render one current, separately cleared story in a new folder."
    )
    build.add_argument("--snapshot", type=Path, required=True, help="Private snapshot with frozen editorial manifest")
    build.add_argument("--story", required=True)
    build.add_argument("--output", type=Path, required=True, help="New standalone preview directory")
    build.add_argument("--exporter", type=Path, required=True, help="Trusted vault scripts/story_export.py")
    build.add_argument("--site-code", type=Path, required=True, help="Trusted installed site checkout (read only)")
    for command in (load, preview, build):
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "receive":
            result = receive(args.packet, args.workspace, args.destination, execute=args.execute)
        elif args.action == "prepare":
            from scripts.curator_handoff_preview import prepare

            result = prepare(args.workspace, args.output, args.story, gedcom=args.gedcom, execute=args.execute)
        else:
            from scripts.curator_handoff_render import render

            result = render(
                args.workspace,
                args.snapshot,
                args.story,
                args.output,
                exporter=args.exporter,
                site_code=args.site_code,
                execute=args.execute,
            )
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(2, f"Handoff stopped: {exc}\n")
    print(json.dumps({"executed": args.execute, **result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
