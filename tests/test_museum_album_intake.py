"""Verify that the offline museum intake keeps rights, credit and approval boundaries."""

from hashlib import sha256
import json

from bs4 import BeautifulSoup
from PIL import Image
import pytest
from starlette.testclient import TestClient

from scripts.curator_evidence import decide, list_proposals
from scripts.curator_workspace import CuratorWorkspace
from scripts.private_curator import create_app
from scripts.rehearsals.archive_album.museum_intake import INSTITUTION, intake_manifest, read_catalog, stage_descriptions


@pytest.mark.parametrize("legacy", [False, True], ids=["named-intake-field", "existing-unmodified-intake"])
def test_cc0_catalog_maps_to_private_manifest_and_pending_context(tmp_path, legacy):
    source = tmp_path / "sources"
    source.mkdir()
    image = source / "cma-1042.jpg"
    with Image.new("RGB", (350, 300), "teal") as fixture:
        fixture.save(image)
    record = {
        "type": "Photograph", "share_license_status": "CC0", "id": 1042, "accession_number": "1900.1",
        "url": "https://clevelandart.org/art/1900.1", "title": "Synthetic street · <detail> & view", "creditline": "Synthetic Fund",
        "images": {"web": {"url": "https://openaccess-cdn.clevelandart.org/1900.1/1900.1_web.jpg"}},
        "creation_date": "1895", "description": "<em>Under the bridge</em> &amp; by the road.",
    }
    entry = {"record": record, "filename": image.name, "sha256": sha256(image.read_bytes()).hexdigest()}
    payload = {"institution": INSTITUTION, "acquired_at": "2026-12-01T12:00:00Z", "records": [entry]}
    inventory = source / "source-inventory.json"
    inventory.write_text(json.dumps(payload))
    catalog = read_catalog(inventory)
    manifest = intake_manifest(catalog, collection="Practice", collection_ref="example", curator="Sample curator")
    assert manifest["assets"][0]["asset_ref"] == "CMA:1042"
    assert manifest["assets"][0]["source"].endswith("Synthetic Fund")
    assert manifest["assets"][0]["custodian"] == INSTITUTION
    assert manifest["assets"][0]["source_title"] == record["title"]
    if legacy:
        del manifest["assets"][0]["source_title"]
    approved = source / "approved-intake.json"
    approved.write_text(json.dumps(manifest))
    workspace = tmp_path / "desk"
    desk = CuratorWorkspace(workspace)
    desk.import_manifest(approved)
    stage_descriptions(workspace, catalog, collection_ref="example")
    stage_descriptions(workspace, catalog, collection_ref="example")
    photo, = desk.items()
    assert photo.title == image.name and photo.display_title == record["title"]
    original_intake = (photo.bundle / "intake.json").read_bytes()
    proposal, = list_proposals(photo.bundle, photo.photo_id)
    assert proposal["state"] == "pending"
    assert proposal["interpretation"] == "Under the bridge & by the road."
    assert "https://clevelandart.org/art/1900.1" in proposal["citation"]
    decide(photo.bundle, proposal["id"], outcome="accepted", reviewer="Practice reader",
           reviewed_text=proposal["interpretation"])
    app = create_app(workspace, port=8765, access_key="test-key")
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, client=("127.0.0.1", 32100)) as client:
        assert client.post("/unlock", data={"key": "test-key"}, headers={"Origin": origin}).status_code == 200
        review = BeautifulSoup(client.get("/", params={"q": "Synthetic street"}).text, "html.parser")
        assert review.select_one("#scan-title").text == record["title"]
        assert review.select_one(".queue-title").text == record["title"]
        assert image.name in review.select_one(".scan-head").text
        assert INSTITUTION in review.select_one(".scan-head").text
        assert "Synthetic Fund" in review.select_one(".provenance").text
        assert review.select_one("progress[aria-label='Identification review progress']")["value"] == "0"
        assert "Historical context · Accepted" in review.select_one("#context").text
        assert "No current human decision." in review.select_one("#review").text
        assert review.select_one("#scan-title detail") is None
        organizer = BeautifulSoup(client.get("/organize", params={
            "b": photo.batch_id, "p": photo.photo_id, "search": "Synthetic street",
        }).text, "html.parser")
        assert organizer.select_one(".filing-name span").text == record["title"]
        assert image.name in organizer.select_one(".filing-summary").text
        original_link = next(link for link in review.select(".provenance a") if link.text == image.name)
        assert client.get(original_link["href"]).content == image.read_bytes()
    assert (photo.bundle / "intake.json").read_bytes() == original_intake

    entry["sha256"] = "0" * 64
    inventory.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="differs from"):
        read_catalog(inventory)
    record["share_license_status"] = "Copyrighted"
    inventory.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="CC0 image rights"):
        read_catalog(inventory)
