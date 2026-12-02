"""Navigate two GEDCOM versions, confirmed photographs, family records and the exact starting scan."""

import io

import pytest
from starlette.datastructures import UploadFile

from scripts.curator_desk_ui import item_url
from scripts.curator_workspace import CuratorWorkspace
from tests.e2e.test_private_curator_browser import curator_browser_server
from tests.test_curator_evidence_exchange import _jpeg
from tests.test_curator_person_research import seed

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_browse_confirmed_family_photos_and_return_to_filtered_verso(page, curator_browser_server, tmp_path):
    url, key, path = curator_browser_server
    desk = CuratorWorkspace(path)
    files = [
        UploadFile(io.BytesIO(_jpeg(color)), filename=name)
        for name, color in (
            ("postcard-front.jpg", "navy"),
            ("postcard-back.jpg", "ivory"),
            ("station.jpg", "brown"),
            ("garden.jpg", "green"),
        )
    ]
    desk.import_batch(
        files,
        {
            "collection_ref": "",
            "collection": "Garden family",
            "source": "Album entry",
            "custodian": "Private curator",
            "rights": "Operator practice",
            "review_approved_by": "Operator",
            "pair_sides": "yes",
        },
    )
    items = {i.title: i for i in desk.items()}
    front, back, station, old, parent, new = seed(desk, items)
    desk.review(
        items["garden.jpg"],
        "photo",
        "",
        "human_confirmed",
        "Third reviewer",
        "The numbered print corresponds to entry two.",
        person_ref=old["id"],
    )
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    start = item_url(
        front, {"q": "postcard", "collection": front.collection_ref}, side=back.primary["asset_ref"], anchor="#review"
    )
    page.goto(url + start)
    page.locator("#review").get_by_role("link", name="Photographs and family records").click()
    assert page.get_by_role("heading", name="Alex Valé", exact=True).is_visible()
    assert page.get_by_role("heading", name="Confirmed photographs (2)").is_visible()
    assert (
        page.locator("#photos article")
        .filter(has_text="garden.jpg")
        .get_by_text("The numbered print corresponds to entry two.")
        .is_visible()
    )
    assert page.get_by_text("Synthetic address book", exact=True).is_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    for thumbnail in page.locator("#photos img").all():
        assert thumbnail.evaluate("async im=>{im.loading='eager';await im.decode();return im.naturalWidth}") > 0
    page.screenshot(path=tmp_path / "person-record-phone.png")
    page.get_by_text("Compare this pointer across imports", exact=False).click()
    page.get_by_role("link", name="Riley Quinn", exact=False).click()
    assert page.get_by_role("heading", name="Confirmed photographs (0)").is_visible()
    assert page.get_by_text("Latest loaded reference", exact=False).is_visible()
    page.go_back()
    page.get_by_role("link", name="Rowan Vale (@I3@)").click()
    assert page.get_by_role("heading", name="Confirmed photographs (1)").is_visible()
    assert "Signed stamp on the back" not in page.locator("#photos").inner_text()
    assert page.get_by_text("Synthetic parish register", exact=True).is_visible()
    page.get_by_text("Reviewed sources on this scan", exact=False).click()
    assert page.get_by_text("At the station in June.").is_visible()
    page.locator("#photos article").first.screenshot(path=tmp_path / "relative-scan-source.png")
    with page.expect_popup() as opened:
        page.get_by_role("link", name="Open scan and evidence in a new tab").click()
    scan = opened.value
    assert scan.get_by_role("heading", name="station.jpg").is_visible() and "#context" in scan.url
    scan.close()
    page.get_by_role("link", name="Return to postcard-front.jpg").click()
    assert page.locator(".image-well img").get_attribute("alt") == "Back scan of postcard-back.jpg"
    assert "q=postcard" in page.url and page.get_by_text("Alex Valé", exact=True).is_visible()
