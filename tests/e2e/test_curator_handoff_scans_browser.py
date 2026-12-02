"""Download two independently cited museum scans through the private operator form."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlencode, urlsplit
from zipfile import ZipFile

import pytest
import yaml

from scripts.curator_workspace import CuratorWorkspace
from tests.e2e.test_private_curator_browser import curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_receive_reprint_decision_for_both_dumas_catalog_records(page, curator_browser_server, tmp_path):
    if not (source := os.getenv("RHODESLI_DUMAS_PRACTICE")):
        pytest.skip("Requires the cleared local Dumas museum teaching archive")
    url, key, workspace = curator_browser_server
    shutil.copytree(Path(source), workspace, dirs_exist_ok=True)
    originals = {item.title: item for item in CuratorWorkspace(workspace).items()}
    first, second = (originals[k] for k in ("cma-151356.jpg", "met-283117.jpg"))
    external = []

    def check_request(route):
        if urlsplit(route.request.url).hostname == "127.0.0.1":
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    page.route("**/*", check_request)
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    comparison = urlencode(
        {"b": first.batch_id, "p": first.photo_id, "target_batch": second.batch_id, "target_photo": second.photo_id}
    )
    page.goto(f"{url}/scan-comparisons?{comparison}")
    page.get_by_role("button", name="Same scan", exact=True).click()
    page.get_by_role("button", name="Undo latest decision").wait_for()

    dest = "Museum research desk"
    for item in (first, second):
        query = urlencode({"b": item.batch_id, "p": item.photo_id})
        page.goto(f"{url}/curator-evidence/exchange?{query}")
        form = page.locator('form[action="/curator-evidence/approve"]')
        choice = form.locator('select[name="variant"] option[value^="photo|"]').get_attribute("value")
        form.get_by_label("Image copy").select_option(choice)
        form.get_by_label("Permitted use").select_option("private_handoff")
        form.get_by_label("Authorized recipient or destination").fill(dest)
        form.get_by_label("Source credit shown with the item").fill(item.primary["source"])
        form.get_by_label("Permission reference", exact=True).fill("Museum open access, private research")
        form.get_by_label("Approved by").fill("Museum practice curator")
        form.locator("input[name=approved]").check()
        form.get_by_role("button", name="Save sharing approval").click()
    export = page.locator("#handoff form")
    boxes = export.locator('input[name="selected"]')
    assert boxes.count() == 2
    for checkbox in boxes.all():
        checkbox.check()
    include = export.get_by_label("Include reviewed Same scan links")
    assert not include.is_checked()
    include.check()
    export.get_by_label("Authorized destination").fill(dest)
    with page.expect_download() as pending:
        export.get_by_role("button", name="Download private packet").click()
    packet = tmp_path / "museum.zip"
    pending.value.save_as(packet)
    with ZipFile(packet) as z:
        raw = z.read("receipt.json")
    receipt = json.loads(raw)
    assert len(receipt["assets"]) == 2 and len(receipt["scan_reviews"]) == 1
    assert not any(x in raw for x in (b"PH4998", b"gedcom:", b"vault:"))
    receiver, snapshot = tmp_path / "receiver", tmp_path / "reading"
    cli = [sys.executable, "-m", "scripts.curator_handoff"]
    for command in (
        ["receive", str(packet), "--destination", dest],
        ["receive", str(packet), "--destination", dest],
        ["prepare", "--output", str(snapshot), "--story", "museum-prints"],
    ):
        subprocess.run([*cli, *command, "--workspace", str(receiver), "--execute"], check=True, capture_output=True)
    notes = list((snapshot / "sources").glob("*.md"))
    assert len(notes) == 2
    for note in notes:
        raw = note.read_text()
        data = yaml.safe_load(raw.split("---", 2)[1])
        (peer,) = data["same_scan_sources"]
        other = note.parent / (peer["source_id"] + ".md")
        assert other.exists() and other != note
        assert all(source_id in raw.split("---", 2)[2] for source_id in ("1983.198", "2005.100.371"))
        assert "PH4998" not in raw and data["genealogy_association"] is None
    assert not external
