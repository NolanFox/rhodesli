"""Mark synthetic regions with mouse, touch and numeric input in the real desk."""

from pathlib import Path

import pytest

from tests.e2e.test_private_curator_browser import _upload, curator_browser_server  # noqa: F401
from tests.test_curator_genealogy import GEDCOM
from tests.test_curator_regions import oriented_scan

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def _import(session, page):
    url, key, _ = session
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.get_by_role("link", name="Import scans").first.click()
    page.get_by_label("Images", exact=True).set_input_files([
        {"name": "synthetic-front.jpg", "mimeType": "image/jpeg", "buffer": oriented_scan()},
        _upload("synthetic-back.png", "PNG", "ivory"),
    ])
    for name, value in (("New collection name", "Synthetic group scan"), ("Source", "Fixture envelope"),
                        ("Custodian", "Fixture custodian"), ("Reviewer", "Fixture curator")):
        page.get_by_label(name, exact=True).fill(value)
    page.get_by_role("button", name="Import originals").click()
    page.get_by_role("heading", name="synthetic-front.jpg").wait_for()
    page.get_by_role("link", name="Back", exact=True).click()
    assert not page.get_by_role("link", name="Mark a person").count()
    page.get_by_role("link", name="Front", exact=True).click()
    page.get_by_role("link", name="Mark a person").click()
    page.get_by_role("heading", name="Mark a person").wait_for()


def _scan(page):
    image = page.locator(".region-scan")
    image.scroll_into_view_if_needed()
    assert image.evaluate("async image => { await image.decode(); return [image.naturalWidth, image.naturalHeight]; }") == [50, 80]
    return image.bounding_box()


def _pixels(box, x, y):
    return {"x": box["x"] + box["width"] * x, "y": box["y"] + box["height"] * y}


def _numbers(page):
    return tuple(int(page.get_by_label(field, exact=True).input_value()) for field in ("Left", "Top", "Right", "Bottom"))


def _current_region(page):
    return page.locator('#review .review-region[id^="review-manual-"]')


def test_browser_mouse_edit_link_confirm_undo_and_withdraw(page, curator_browser_server, tmp_path):
    _import(curator_browser_server, page)
    box = _scan(page)
    start, end = _pixels(box, .22, .20), _pixels(box, .68, .71)
    page.mouse.move(start["x"], start["y"])
    page.mouse.down()
    page.mouse.move(end["x"], end["y"], steps=6)
    page.mouse.up()
    bounds = _numbers(page)
    assert bounds == pytest.approx((11, 16, 34, 57), abs=1)
    assert page.locator("[data-region-draft]").is_visible()
    page.get_by_role("button", name="Save region for review").click()
    region = _current_region(page)
    region.wait_for()
    previous = region.get_attribute("id")
    assert page.url.endswith("#" + previous)
    crop = region.get_by_role("img", name="Region 1 crop")
    assert crop.evaluate("async image => { await image.decode(); return image.naturalWidth; }") == bounds[2] - bounds[0]
    page.reload()
    assert _current_region(page).get_attribute("id") == previous

    page.get_by_role("link", name="Mark a person").click()
    page.get_by_text("Manage marked regions").click()
    page.get_by_text("Mark 1 · Marked", exact=True).click()
    page.get_by_role("link", name="Edit bounds").click()
    assert _numbers(page) == bounds
    right = page.get_by_label("Right", exact=True)
    right.focus()
    right.press("ArrowUp")
    assert int(right.input_value()) == bounds[2] + 1
    page.get_by_role("button", name="Save replacement region").click()
    region = _current_region(page)
    region.wait_for()
    current = region.get_attribute("id")
    assert current != previous and page.url.endswith("#" + current)
    region.get_by_text("Record review", exact=True).click()
    region.get_by_role("link", name="Find person in GEDCOM").click()
    gedcom = tmp_path / "fixture.ged"
    gedcom.write_bytes(GEDCOM)
    page.get_by_label("GEDCOM file").set_input_files(gedcom)
    page.get_by_role("button", name="Load reference").click()
    page.get_by_label("Person name").fill("Casey Field")
    page.get_by_role("button", name="Find people").click()
    page.get_by_role("link", name="Use this record").click()
    region.get_by_text("Selected Casey Field", exact=False).wait_for()
    region.get_by_label("Evidence or review note").fill("Fixture caption confirms the sitter.")
    region.get_by_role("button", name="Confirm with evidence").click()
    region.get_by_text("Human confirmed", exact=True).wait_for()
    page.get_by_role("link", name="Mark a person").click()
    page.get_by_text("Manage marked regions").click()
    page.get_by_text("Mark 2 · Marked", exact=True).click()
    assert page.get_by_text("Undo the current human review before withdrawing this mark.").is_visible()
    assert not page.get_by_role("button", name="Withdraw mark").count()
    page.get_by_role("link", name="Return to this scan").click()
    region.get_by_role("button", name="Undo latest decision").click()
    region.get_by_text("No current human decision.").wait_for()
    page.get_by_role("link", name="Mark a person").click()
    page.get_by_text("Manage marked regions").click()
    page.get_by_text("Mark 2 · Marked", exact=True).click()
    page.get_by_role("button", name="Withdraw mark").click()
    page.get_by_text("Region withdrawn. The history was kept.", exact=True).wait_for()
    assert not page.locator(".region-box:not([data-region-draft])").count()
    page.get_by_text("Manage marked regions").click()
    page.get_by_text("Mark 1 · Withdrawn", exact=True).click()
    page.get_by_role("button", name="Restore mark").click()
    page.get_by_text("Region restored. You can review it again.", exact=True).wait_for()
    page.get_by_role("link", name="Return to this scan").click()
    assert _current_region(page).get_attribute("id") == previous


def test_browser_touch_resize_alignment_and_numeric_without_scripts(browser, curator_browser_server, tmp_path):
    context = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    try:
        phone = context.new_page()
        _import(curator_browser_server, phone)
        box = _scan(phone)
        touch = context.new_cdp_session(phone)
        for event, point in (("touchStart", _pixels(box, .18, .15)), ("touchMove", _pixels(box, .75, .79)), ("touchEnd", None)):
            touch.send("Input.dispatchTouchEvent", {"type": event, "touchPoints": [point] if point else []})
        assert _numbers(phone) == pytest.approx((9, 12, 38, 64), abs=1)
        assert phone.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert phone.get_by_role("button", name="Save region for review").bounding_box()["height"] >= 44
        phone.set_viewport_size({"width": 390, "height": 500})
        bounds = _numbers(phone)
        box = _scan(phone)
        mark = phone.locator("[data-region-draft]").bounding_box()
        assert (mark["x"] - box["x"]) / box["width"] == pytest.approx(bounds[0] / 50, abs=.02)
        assert (mark["y"] - box["y"]) / box["height"] == pytest.approx(bounds[1] / 80, abs=.02)
        assert mark["width"] / box["width"] == pytest.approx((bounds[2] - bounds[0]) / 50, abs=.02)
        phone.set_viewport_size({"width": 375, "height": 812})
        phone.locator(".region-pane").screenshot(path=tmp_path / "manual-region-touch-phone.png")
        phone.get_by_role("button", name="Save region for review").click()
        region_id = _current_region(phone).get_attribute("id")
        phone.reload()
        assert _current_region(phone).get_attribute("id") == region_id
        phone.get_by_role("link", name="Mark a person").click()
        assert phone.locator(".region-box:not([data-region-draft])").count() == 1
        cookies = context.cookies()
        editor_url = phone.url
    finally:
        context.close()

    numeric = browser.new_context(java_script_enabled=False)
    try:
        numeric.add_cookies(cookies)
        page = numeric.new_page()
        page.goto(editor_url)
        for field, value in (("Left", "28"), ("Top", "9"), ("Right", "45"), ("Bottom", "22")):
            page.get_by_label(field, exact=True).fill(value)
        page.get_by_role("button", name="Save region for review").click()
        assert _current_region(page).count() == 2
        assert _current_region(page).first.get_attribute("id") == region_id
    finally:
        numeric.close()
