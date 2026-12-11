"""Offline keyboard regression checks. Run python -m tests.acceptance.navigation_focus ASSET_CACHE."""

from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

from scripts.ux_date_fixture import photo_id, visitor
from scripts.ux_date_journey import ARCHIVE, ORIGIN, load_assets, routing


def check_menu(page):
    # The opener is inert while the dialog is open.
    toggle = page.locator('button[aria-label="Open navigation menu"]')
    menu = page.locator("#mobile-nav-overlay")
    expect(menu).to_have_count(1)
    toggle.press("Enter")
    close = menu.get_by_role("button", name="Close menu")
    links = menu.get_by_role("link")
    expect(close).to_be_focused()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Tab")
    expect(links.first).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(close).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(links.last).to_be_focused()
    page.keyboard.press("Tab")
    expect(close).to_be_focused()
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(toggle).to_be_focused()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    toggle.tap()
    expect(close).to_be_focused()
    close.tap()
    expect(toggle).to_be_focused()
    toggle.tap()
    page.touchscreen.tap(8, 100)
    expect(menu).to_be_hidden()
    expect(toggle).to_be_focused()


def check_focus(page, mobile):
    page.goto(ORIGIN + ARCHIVE + "/tools/search")
    page.keyboard.press("Tab")
    skip = page.locator('a[href="#main-content"]')
    expect(skip).to_be_focused()

    page.goto(ORIGIN + ARCHIVE + "/photo/" + photo_id(61))
    page.keyboard.press("Tab")
    expect(skip).to_be_focused()
    skip.click(trial=True)  # A sticky header must not cover the focused link.
    page.keyboard.press("Enter")
    expect(page.locator("#main-content")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_test_id("back-to-photos")).to_be_focused()
    if mobile:
        check_menu(page)  # Server-rendered navigation
        page.goto(ORIGIN + ARCHIVE + "/timeline")
        check_menu(page)  # Client-generated navigation


def main(cache):
    assets = load_assets(cache, fetch=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"])
        with visitor() as client:
            for width in (1440, 390):
                issues = []
                mobile = width < 768
                page = browser.new_page(
                    viewport={"width": width, "height": 800},
                    is_mobile=mobile,
                    has_touch=mobile,
                    service_workers="block",
                    reduced_motion="reduce",
                )
                page.route("**/*", routing(client, assets, issues))
                page.on("pageerror", lambda error: issues.append(str(error)))
                check_focus(page, mobile)
                page.close()
                assert not issues, issues
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
