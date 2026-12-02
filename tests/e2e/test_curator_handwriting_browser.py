"""Replay a handwritten area and its distinct evidence choices in the real local desk."""

from hashlib import sha256
from pathlib import Path
import os
from urllib.parse import urlencode

import pytest
from playwright.sync_api import expect

from tests.e2e.test_private_curator_browser import _upload, curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]
LOC_ITEM = "https://www.loc.gov/item/mss1863000691/"


@pytest.mark.parametrize("historical", [False, True], ids=["synthetic-verso", "loc-whitman-draft"])
def test_manual_handwriting_preview_and_pending_review(historical, page, curator_browser_server, tmp_path):
    url, key, _ = curator_browser_server
    if historical:
        if not (source := os.getenv("RHODESLI_MANUSCRIPT_REHEARSAL")):
            pytest.skip("Supply a local copy of the checksum-pinned LOC Whitman scan and volunteer transcript.")
        original = (Path(source) / "whitman-005.jpg").read_bytes()
        reference = (Path(source) / "005.txt").read_bytes()
        assert sha256(original).hexdigest() == "b5eea6324237ee06e33927adbcb7892d4c4fc38daef8b5dc9891679c4509c3bc"
        assert sha256(reference).hexdigest() == "8781b76c95b892daedfda0a7957c5839987a389065b2c35de5c5b5a37686a253"
        assert reference.decode().splitlines()[:2] == ["My captain does not answer, his lips", "  are closed & still."]
        scans = [{"name": "whitman-005.jpg", "mimeType": "image/jpeg", "buffer": original}]
        name, bounds = "whitman-005.jpg", (150, 314, 1590, 470)
        # Operator read from the crop. The terminal mark differs from the published transcript.
        literal, expected = "My captain does not answer, his lips\n  are closed & still,", "My captain does not answer, his lips\n  are closed & still[,?]"
        locator, interpretation, query = "Digital page 005, first two ink lines", "The manuscript has a separate pencil insertion above.", "closed & still"
        kind = "Transcription"
    else:
        scans = [_upload("postcard-front.jpg", "JPEG", "darkgreen"), _upload("postcard-back.jpg", "JPEG", "ivory")]
        name, bounds = "postcard-back.jpg", (20, 25, 620, 165)
        literal, expected = "Read Ra\nThen below", "Read R[a?]\nThen below[illegible]"
        locator, interpretation, query = "Verso upper right, two lines", "May refer to a station.", "Then below"
        kind = "Verso note"
    external = []

    def local_only(route):
        if route.request.url.startswith(url + "/"):
            route.continue_()
        else:
            external.append(route.request.url)
            route.abort()

    page.context.route("**/*", local_only)
    page.set_viewport_size({"width": 375 if historical else 1280, "height": 900})
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files(scans)
    for label, value in (
        ("New collection name", "Handwriting rehearsal"), ("Source", LOC_ITEM if historical else "Synthetic note"),
        ("Custodian", "Library of Congress" if historical else "Fixture custodian"), ("Reviewer", "Rehearsal reviewer"),
    ):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    if not historical:
        page.get_by_role("link", name="Back", exact=True).click()
    page.get_by_role("link", name="Context and sharing").click()
    page.get_by_role("link", name="Transcribe handwriting").click()
    expect(page.get_by_role("heading", name="Transcribe handwriting")).to_be_visible()
    expect(page.locator(".handwriting-pane")).to_contain_text(name)
    full_image = page.locator(".region-scan")
    assert full_image.evaluate("async image => { await image.decode(); return image.naturalWidth; }") > 0
    if not historical:
        full_image.scroll_into_view_if_needed()
        source = full_image.bounding_box()
        page.mouse.move(source["x"] + 20, source["y"] + 15)
        page.mouse.down()
        page.mouse.move(source["x"] + 100, source["y"] + 70, steps=5)
        page.mouse.up()
        assert int(page.get_by_label("Left", exact=True).input_value()) > 0
    for label, value in zip(("Left", "Top", "Right", "Bottom"), bounds, strict=True):
        page.get_by_label(label, exact=True).fill(str(value))
    page.get_by_role("button", name="Preview selected area").click()
    canvas = page.get_by_role("img", name="Enlarged area of the source scan")
    expect(canvas).to_be_visible()
    fit = canvas.bounding_box()["width"]
    page.get_by_label("Zoom").select_option("fit2")
    assert abs(canvas.bounding_box()["width"] - 2 * fit) < 1
    xy = [bounds[2] - bounds[0], bounds[3] - bounds[1]]
    assert canvas.evaluate("canvas => [canvas.width, canvas.height]") == xy
    assert canvas.evaluate("canvas => canvas.getContext('2d').getImageData(20, 20, 1, 1).data[3]") == 255
    page.get_by_label("Zoom").select_option("1.5")
    page.get_by_label("Contrast").select_option("1.45")
    page.get_by_role("button", name="Rotate 90° clockwise").click()
    assert canvas.evaluate("canvas => [canvas.width, canvas.height]") == xy[::-1]
    assert canvas.evaluate("canvas => canvas.style.filter") == "contrast(1.45)"
    page.get_by_role("button", name="Reset view").click()
    assert canvas.evaluate("canvas => [canvas.width, canvas.height]") == xy
    page.get_by_label("Location on scan").fill(locator)
    editor = page.get_by_label("Literal transcription", exact=True)
    editor.fill(literal)
    selected = len(literal) - 1 if historical else literal.index("Ra") + 1
    editor.evaluate("(el, offset) => el.setSelectionRange(offset, offset + 1)", selected)
    page.get_by_role("button", name="Mark uncertain").click()
    if not historical:
        editor.evaluate("el => el.setSelectionRange(el.value.length, el.value.length)")
        page.get_by_role("button", name="Mark illegible").click()
    expect(editor).to_have_value(expected)
    page.get_by_label("Interpretation").fill(interpretation)
    assert page.evaluate("document.documentElement.scrollWidth") <= (375 if historical else 1280)
    page.screenshot(path=tmp_path / ("whitman-handwriting.png" if historical else "verso-handwriting.png"), full_page=True)
    page.get_by_role("button", name="Save transcription for review").click()
    card = page.locator("#context article").filter(has_text="Displayed pixel area")
    crop_link = card.get_by_role("link", name="Open saved crop (new tab)")
    expect(card.get_by_role("heading", name=f"{kind} · Pending")).to_be_visible()
    expect(card.get_by_label("Reviewed wording")).to_have_value(expected)
    expect(card).to_contain_text(interpretation)
    with page.expect_popup() as opened:
        crop_link.click()
    crop = opened.value
    assert crop.locator("img").evaluate("async image => { await image.decode(); return [image.naturalWidth, image.naturalHeight]; }") == xy
    crop.close()
    saved_url = page.url
    search_url = f"{url}/?{urlencode({'q': query})}"
    page.goto(search_url)
    expect(page.get_by_role("heading", name="No scans match these filters")).to_be_visible()
    page.goto(saved_url)
    card.get_by_label("Reviewer", exact=True).fill("Second rehearsal reviewer")
    card.get_by_role("button", name="Accept wording").click()
    expect(card.get_by_role("heading", name=f"{kind} · Accepted")).to_be_visible()
    with page.expect_popup() as opened:
        crop_link.click()
    crop = opened.value
    assert crop.locator("img").evaluate("async image => { await image.decode(); return [image.naturalWidth, image.naturalHeight]; }") == xy
    crop.close()
    page.goto(search_url)
    expect(page.locator("#scan-title")).to_have_text(name if historical else "postcard-front.jpg")
    unwanted = "pencil insertion" if historical else "refer to a station"
    page.goto(f"{url}/?{urlencode({'q': unwanted})}")
    expect(page.get_by_role("heading", name="No scans match these filters")).to_be_visible()
    assert not external
