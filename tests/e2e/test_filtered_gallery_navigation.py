"""The real public gallery and photo routes with a synthetic local catalog."""

import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import expect

from app.utils import generate_photo_id
from tests.e2e.conftest import _find_free_port, _wait_for_server

pytestmark = pytest.mark.e2e
QUERY = "River & regatta"
ALBUM = "Synthetic Album"
FILES = ("alpha.jpg", "bravo.jpg", "charlie.jpg", "delta.jpg", "echo.jpg")
PAGED_FILES = tuple(f"page{index:02}.jpg" for index in range(25))
PHOTO = {name: f"/photo/{generate_photo_id(name)}" for name in FILES}
SITE_URL = "https://rhodesli-fixture.invalid"


@pytest.fixture(scope="module")
def gallery_server(tmp_path_factory):
    """Give the synthetic catalog its own server, independent of the session browser archive."""
    data = tmp_path_factory.mktemp("synthetic-gallery") / "data"
    data.mkdir()
    raw = data.parent / "raw_photos"
    raw.mkdir()
    photos, documents = {}, []
    for index, name in enumerate((*FILES, *PAGED_FILES)):
        photo_id = generate_photo_id(name)
        collection = "Paged Album" if name in PAGED_FILES else "Other Album" if name == "echo.jpg" else ALBUM
        photos[photo_id] = {
            "path": f"raw_photos/{name}",
            "face_ids": [],
            "collection": collection,
            "width": 320,
            "height": 240,
            "upload_date": f"2025-01-{index + 1:02}",
        }
        documents.append({
            "photo_id": photo_id,
            "searchable_text": QUERY if name in {"alpha.jpg", "charlie.jpg", "echo.jpg"} else name,
        })
        with Image.new("RGB", (320, 240), (24 + index * 5, 60, 95)) as image:
            ImageDraw.Draw(image).text((20, 110), name, fill="white")
            image.save(raw / name)
    (data / "photo_index.json").write_text(json.dumps({"schema_version": 1, "photos": photos, "face_to_photo": {}}))
    (data / "photo_search_index.json").write_text(json.dumps({"documents": documents}))
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = {
        "PORT": str(port), "HOST": "127.0.0.1", "DEBUG": "false", "PROCESSING_ENABLED": "false",
        "PYTHONUNBUFFERED": "1", "STORAGE_MODE": "local", "DATA_SOURCE": "json", "SITE_URL": SITE_URL,
        "DATA_DIR": str(data), "PHOTOS_DIR": str(raw), "RHODESLI_SKIP_DOTENV": "1", "NO_ALBUMENTATIONS_UPDATE": "1",
    }
    project = Path(__file__).resolve().parents[2]
    with (data.parent / "server.log").open("w") as log, subprocess.Popen(
        [sys.executable, "app/main.py"], cwd=project, env=env, stdout=log, stderr=log,
    ) as server:
        try:
            _wait_for_server(base_url)
            yield base_url
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()


@pytest.mark.parametrize("mobile", [False, True], ids=["desktop", "mobile"])
def test_filtered_album_next_and_return(gallery_server, browser, mobile):
    params = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True} if mobile else {}
    with browser.new_context(**params) as context:
        page = context.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(gallery_server + "/") else route.abort())
        page.goto(gallery_server + "/photos")
        started = perf_counter()
        page.get_by_text("Filters and sort", exact=True).click()
        page.locator('select[name="filter_collection"]').select_option(ALBUM)
        page.locator('select[name="sort_by"]').select_option("upload_newest")
        page.get_by_role("searchbox", name="Search photos").fill(QUERY)
        page.get_by_role("button", name="Apply filters").click()
        entries = page.locator("#photo-grid a")
        expect(entries).to_have_count(2)
        expect(entries.nth(0)).to_have_attribute("href", PHOTO["charlie.jpg"])
        expect(entries.nth(1)).to_have_attribute("href", PHOTO["alpha.jpg"])
        filtered_url = page.url

        with page.expect_request(lambda req: req.is_navigation_request() and req.url.endswith(PHOTO["charlie.jpg"])) as opened:
            entries.nth(0).click()
        next_photo = page.get_by_title("Next photo", exact=True)
        back = page.get_by_test_id("back-to-filtered-photos")
        print(f"open={perf_counter() - started:.3f}s next={next_photo.get_attribute('href')} back={back.text_content().strip()}")
        expect(next_photo).to_have_attribute("href", PHOTO["alpha.jpg"])
        assert QUERY not in opened.value.headers.get("referer", "")
        assert "search_q" not in opened.value.headers.get("referer", "")
        state = page.evaluate("JSON.stringify(history.state)")
        assert "search_q" not in state and QUERY not in state
        expect(page.locator('meta[property="og:url"]')).to_have_attribute("content", SITE_URL + PHOTO["charlie.jpg"])
        expect(page.locator("#share-photo-btn")).to_have_attribute("data-share-url", SITE_URL + PHOTO["charlie.jpg"])
        assert page.locator("img.photo-hero").evaluate("async img => { await img.decode(); return img.naturalWidth; }") == 320
        assert page.get_by_title("Previous photo", exact=True).count() == 0
        expect(back).to_be_visible()
        page.reload()
        expect(next_photo).to_have_attribute("href", PHOTO["alpha.jpg"])
        if mobile:
            next_photo.tap()
        else:
            page.keyboard.press("ArrowRight")
        expect(page).to_have_url(gallery_server + PHOTO["alpha.jpg"])
        expect(page.get_by_title("Previous photo", exact=True)).to_have_attribute("href", PHOTO["charlie.jpg"])
        assert page.get_by_title("Next photo", exact=True).count() == 0
        back.click()
        expect(page).to_have_url(filtered_url)
        expect(page.get_by_role("searchbox", name="Search photos")).to_have_value(QUERY)
        print(f"next-and-return={perf_counter() - started:.3f}s")
        assert parse_qs(urlsplit(page.url).query)["filter_collection"] == [ALBUM]

        direct = context.new_page()
        direct.route("**/*", lambda route: route.continue_() if route.request.url.startswith(gallery_server + "/") else route.abort())
        direct.goto(gallery_server + PHOTO["charlie.jpg"])
        expect(direct.get_by_test_id("back-to-photos")).to_have_attribute("href", "/photos")
        expect(direct.get_by_title("Next photo", exact=True)).to_have_attribute("href", PHOTO["delta.jpg"])


def test_context_across_lazy_loading_boundary_and_single_result(gallery_server, browser):
    with browser.new_context() as context:
        page = context.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(gallery_server + "/") else route.abort())
        page.goto(gallery_server + "/photos?filter_collection=Paged+Album&sort_by=filename_az")
        cards = page.locator("#photo-grid a")
        expect(cards).to_have_count(24)
        cards.last.click()
        expect(page.get_by_title("Next photo", exact=True)).to_have_attribute(
            "href", f"/photo/{generate_photo_id(PAGED_FILES[-1])}",
        )
        page.get_by_title("Next photo", exact=True).click()
        expect(page.locator("[data-photo-position]")).to_have_text("Photo 25 of 25")
        page.get_by_test_id("back-to-filtered-photos").click()
        expect(cards).to_have_count(24)

        page.goto(gallery_server + "/photos?filter_collection=Synthetic+Album&search_q=delta.jpg")
        expect(cards).to_have_count(1)
        cards.first.click()
        expect(page.locator("#public-photo-carousel")).to_be_hidden()
        expect(page.get_by_test_id("back-to-filtered-photos")).to_be_visible()
