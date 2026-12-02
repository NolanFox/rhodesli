"""Compare a curator-selected pair missed by whole-image matching and return to the filtered queue."""

import pytest
from playwright.sync_api import expect

from tests.e2e.test_private_curator_browser import _upload, curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_choose_unmatched_scan_and_undo(page, curator_browser_server):
    url, key, _ = curator_browser_server
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files([
        _upload("folio804.jpg", "JPEG", "navy"), _upload("print-b.jpg", "JPEG", "ivory"),
    ])
    for field, value in (("New collection name", "Practice"), ("Source", "Album A"),
                         ("Custodian", "Practice desk"), ("Reviewer", "Practice reviewer")):
        page.get_by_label(field, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_label("Search scans").fill("folio804")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_text("1 item in this view", exact=True)).to_be_visible()
    page.get_by_text("Provenance and originals", exact=True).click()
    page.get_by_role("link", name="Find possible copies").click()
    expect(page.get_by_text("This scan has too little detail", exact=False)).to_be_visible()
    page.get_by_role("link", name="Choose another scan").click()
    scan_search = page.get_by_label("Find a scan in this collection")
    scan_search.fill("unknown-file")
    page.get_by_role("button", name="Find scans").click()
    expect(page.get_by_text("No other scans match this search.")).to_be_visible()
    scan_search.fill("print-b")
    page.get_by_role("button", name="Find scans").click()
    page.get_by_role("link", name="print-b.jpg", exact=True).click()
    expect(page.get_by_text("You selected these two scans.")).to_be_visible()
    expect(page.locator(".compare-scan figcaption").filter(has_text="Album A")).to_have_count(2)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_role("button", name="Distinct scans").click()
    expect(page.locator(".status")).to_have_text("Distinct scans")
    page.reload()
    page.get_by_role("button", name="Undo latest decision").click()
    expect(page.locator(".status")).to_have_text("Unreviewed")
    page.get_by_role("link", name="Return to this scan").click()
    expect(page.get_by_label("Search scans")).to_have_value("folio804")
    expect(page.locator("#scan-title")).to_have_text("folio804.jpg")
