"""Prepare already downloaded CC0 Cleveland Museum of Art photographs for the local desk."""

import argparse
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlsplit

from scripts.curator_evidence import propose
from scripts.curator_workspace import CuratorWorkspace, checked_manifest

INSTITUTION = "The Cleveland Museum of Art"
RIGHTS = f"CC0 1.0 · {INSTITUTION} Open Access · https://www.clevelandart.org/open-access"


class CatalogText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _description(value):
    parser = CatalogText()
    parser.feed(value)
    return " ".join("".join(parser.parts).split())


def read_catalog(inventory):
    """Validate the per-item rights and digest against adjacent museum web derivatives."""
    payload = json.loads(inventory.read_bytes())
    if payload["institution"] != INSTITUTION or not 1 <= len(payload["records"]) <= 200:
        raise ValueError("Choose 1–200 records from the Cleveland Museum of Art catalog snapshot.")
    records = {}
    for entry in payload["records"]:
        row = entry["record"]
        if row["type"] != "Photograph" or row["share_license_status"] != "CC0":
            raise ValueError("Each image must be cataloged as a photograph with CC0 image rights.")
        if type(row["id"]) is not int or row["id"] < 1:
            raise ValueError("The museum object identifier must be a positive integer.")
        name = f'cma-{row["id"]}.jpg'
        if entry["filename"] != name or name in records:
            raise ValueError("Choose one correctly named derivative for each museum object.")
        asset = inventory.parent / name
        if asset.is_symlink():
            raise ValueError("Use a regular file for the local derivative.")
        page = urlsplit(row["url"])
        image = urlsplit(row["images"]["web"]["url"])
        if (
            page.scheme != "https" or page.hostname not in {"clevelandart.org", "www.clevelandart.org"}
            or page.path != f'/art/{row["accession_number"]}'
            or image.scheme != "https" or image.hostname != "openaccess-cdn.clevelandart.org"
            or not image.path.endswith("_web.jpg")
        ):
            raise ValueError("Catalog and web derivative URLs must refer to the institution.")
        with asset.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError(f"{name} differs from the catalog snapshot's derivative digest.")
        description = _description(row["description"] or "")
        if not description or not row["creditline"].strip():
            raise ValueError("Each catalog entry needs a source description and credit line.")
        records[name] = {**entry, "description": description}
    return payload["acquired_at"], records


def intake_manifest(catalog, *, collection, curator, collection_ref):
    _, records = catalog
    paths = {name: entry["sha256"] for name, entry in records.items()}
    batch = sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest()[:32]
    assets = []
    for name, entry in records.items():
        row = entry["record"]
        title = row["title"].strip()
        source = " · ".join((f'CMA {row["accession_number"]}', str(row["id"]), title,
                             row["url"], row["creditline"]))
        assets.append({
            "asset_ref": f'CMA:{row["id"]}', "path": name, "sha256": entry["sha256"],
            "source": source, "source_title": title, "date": row["creation_date"],
        })
    return checked_manifest({
        "schema": "private-photo-intake/1", "collection_ref": collection_ref, "batch_ref": batch,
        "collection": collection, "review_approved_by": curator, "approved_at": datetime.now(UTC).isoformat(),
        "source": f"{INSTITUTION} Open Access", "custodian": INSTITUTION, "rights": RIGHTS, "assets": assets,
    }, paths)


def stage_descriptions(workspace, catalog, *, collection_ref):
    """Copy institution descriptions into pending local drafts after an approved intake."""
    _, records = catalog
    desk = CuratorWorkspace(workspace)
    with desk.locked():
        items = {item.title: item for item in desk.items() if item.collection_ref == collection_ref}
        for name, entry in records.items():
            item = items.get(name)
            expected_ref = f'CMA:{entry["record"]["id"]}'
            if item is None or (item.primary["sha256"], item.primary["asset_ref"], item.primary["rights"]) != (
                entry["sha256"], expected_ref, RIGHTS,
            ):
                raise ValueError("Import the matching photos with the approved manifest before staging context.")
        for name, entry in records.items():
            item, row = items[name], entry["record"]
            description = entry["description"]
            digest = entry["sha256"]
            key = sha256(f'cma-description\0{row["id"]}\0{digest}\0{description}'.encode()).hexdigest()[:32]
            propose(item.bundle, item.photo_id, source_photo_id=item.photo_id, kind="historical_context",
                    locator="Museum catalog · Description field", verbatim="", interpretation=description,
                    provenance="local_tool", author=INSTITUTION, method="CMA Open Access catalog snapshot",
                    citation=f'{INSTITUTION}, {row["accession_number"]}, {row["url"]}',
                    source_excerpt=description, proposal_key=key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--workspace", type=Path, help="Stage descriptions after approved import into this workspace.")
    parser.add_argument("--collection", default="Cleveland Museum of Art · Historical photographs")
    parser.add_argument("--collection-ref", default="cma-historical-photograph-practice")
    parser.add_argument("--curator", default="Practice archive curator")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    catalog = read_catalog(args.inventory)
    manifest = intake_manifest(catalog, collection=args.collection, curator=args.curator,
                               collection_ref=args.collection_ref)
    if not args.execute:
        print(f'Validated {len(manifest["assets"])} photographs. Use --execute to write approved intake or stage drafts.')
    elif args.workspace:
        stage_descriptions(args.workspace, catalog, collection_ref=args.collection_ref)
        print(f'Staged catalog context for {len(manifest["assets"])} photographs for human review.')
    else:
        output = args.inventory.parent / "approved-intake.json"
        with output.open("x", encoding="utf-8") as target:
            target.write(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        print(output)


if __name__ == "__main__":
    main()
