"""Pick a GEDCOM name without leaving the private curator's scan workflow."""

import pytest

from tests.e2e.test_private_curator_browser import _upload, curator_browser_server
from tests.test_curator_genealogy import GEDCOM

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_browser_find_person_return_to_exact_side_and_confirm(page, curator_browser_server, tmp_path):
    url, key, _ = curator_browser_server
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files(
        [
            _upload("synthetic-front.png", "PNG", "navy"),
            _upload("synthetic-back.png", "PNG", "ivory"),
        ]
    )
    for label, value in (
        ("New collection name", "Synthetic family album"),
        ("Source", "Fixture envelope"),
        ("Custodian", "Fixture custodian"),
        ("Reviewer", "Fixture curator"),
    ):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_role("link", name="Back", exact=True).click()
    page.get_by_role("link", name="Human review").click()
    review = page.locator("#review")
    review.get_by_text("Record review", exact=True).click()
    review.get_by_role("link", name="Find person in GEDCOM").click()
    path = tmp_path / "synthetic-reference.ged"
    path.write_bytes(GEDCOM)
    page.get_by_label("GEDCOM file").set_input_files(path)
    page.get_by_role("button", name="Load reference").click()
    page.get_by_label("Person name").fill("Vale Alex")
    page.get_by_role("button", name="Find people").click()
    page.get_by_text("2 matches.", exact=True).wait_for()
    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    older = page.locator("article").filter(has_text="ABT 1901")
    assert older.get_by_text("Casey Field", exact=False).is_visible()
    assert page.locator("article").filter(has_text="1927").count() == 1
    older.screenshot(path=tmp_path / "gedcom-person-result-phone.png")
    older.get_by_role("link", name="Use this record").click()
    review.get_by_text("Selected Alex Valé", exact=False).wait_for()
    assert review.get_by_label("Person record reference").input_value().startswith("gedcom:")
    assert review.get_by_label("Evidence or review note").input_value() == ""
    assert page.locator(".image-well img").get_attribute("alt") == "Back scan of synthetic-back.png"
    review.get_by_label("Evidence or review note").fill("The dated album page identifies the sitter by name.")
    review.get_by_role("button", name="Confirm with evidence").click()
    page.get_by_text("Review saved.", exact=True).wait_for()
    assert review.get_by_text("Human confirmed", exact=True).is_visible()
    assert review.get_by_text("Alex Valé", exact=True).is_visible()
    assert page.locator(".image-well img").get_attribute("alt") == "Back scan of synthetic-back.png"
    assert path.read_bytes() == GEDCOM
