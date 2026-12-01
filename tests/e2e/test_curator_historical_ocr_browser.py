"""Replay a rights-cleared poster region through the ordinary offline curator desk."""

import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlencode

import pytest

from scripts.curator_reading import has_ocr
from scripts.evaluate_historical_ocr import FIXTURE, words
from tests.e2e.test_private_curator_browser import curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_historical_ocr_alternate_becomes_searchable_after_explicit_review(page, curator_browser_server, tmp_path):
    root = os.getenv("RHODESLI_PUBLIC_HISTORICAL_OCR_ROOT")
    if not root or not has_ocr():
        pytest.skip("Supply the checksum-pinned public fixtures and local Apple Vision to run this rehearsal.")
    asset = next(asset for asset in json.loads(FIXTURE.read_bytes())["assets"] if asset["file"] == "treidler.jpg")
    case = next(case for case in asset["regions"] if case["region"] == "food-agency")
    content = (Path(root) / asset["file"]).read_bytes()
    assert hashlib.sha256(content).hexdigest() == asset["sha256"]
    url, key, _ = curator_browser_server
    external = []

    def local_requests(route):
        if route.request.url.startswith(url + "/"):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    page.route("**/*", local_requests)
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files({"name": asset["file"], "mimeType": "image/jpeg", "buffer": content})
    for name, value in (("New collection name", "Public historical print rehearsal"), ("Source", asset["reproduction"]),
                        ("Custodian", "Library of Congress"), ("Reviewer", "Rehearsal reviewer")):
        page.get_by_label(name, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_text("Read text and find clues", exact=True).click()
    page.get_by_role("link", name="Compare a printed area").click()
    assert page.locator(".region-scan").evaluate("async image => { await image.decode(); return [image.naturalWidth, image.naturalHeight]; }") == asset["display_size"]
    for label, position in zip(("Left", "Top", "Right", "Bottom"), case["bounds"], strict=True):
        page.get_by_label(label, exact=True).fill(str(position))
    page.locator(".region-pane").screenshot(path=tmp_path / "historical-printed-area.png")
    page.get_by_role("button", name="Read both ways").click()
    page.get_by_text("Two different drafts are ready", exact=False).wait_for(timeout=60_000)
    page.get_by_role("link", name="Return to this scan").click()
    previous = page.url
    area_cards = page.locator("#context article").filter(has_text="Displayed pixel area")
    assert area_cards.count() == 2
    alternate = area_cards.filter(has_text="Enlarged crop alternative")
    baseline = area_cards.filter(has_text="Whole scan, limited to this area")
    assert words(alternate.locator("pre").first.inner_text()) == words(case["catalog_reference"])
    assert words(baseline.locator("pre").first.inner_text()) != words(case["catalog_reference"])
    assert alternate.get_by_role("heading", name="Transcription · Pending").is_visible()

    search_url = f"{url}/?{urlencode({'q': case['query']})}"
    page.goto(search_url)
    assert page.get_by_role("heading", name="No scans match these filters").is_visible()
    page.goto(previous)
    alternate.get_by_label("Reviewer", exact=True).fill("Rehearsal reviewer")
    alternate.get_by_role("button", name="Accept wording").click()
    page.get_by_role("heading", name="Transcription · Accepted").wait_for()
    page.goto(search_url)
    assert page.get_by_role("heading", name=asset["file"]).is_visible()
    assert not external
