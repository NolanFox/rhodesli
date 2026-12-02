"""Review a stored detector rectangle without running ML in the browser process."""

import pytest

from scripts.curator_workspace import CuratorWorkspace
from scripts.curator_region_hints import prepare
from scripts.rehearsals.archive_album import compare_scrfd
from tests.e2e.test_curator_regions_browser import _import, _numbers
from tests.e2e.test_private_curator_browser import curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


@pytest.mark.parametrize("width", [375, 768])
def test_review_prepared_hints(page, curator_browser_server, tmp_path, monkeypatch, width):
    page.set_viewport_size({"width": width, "height": 812})
    _import(curator_browser_server, page)
    desk = CuratorWorkspace(curator_browser_server[2])
    item = next(item for item in desk.items() if not item.is_companion)
    weights = tmp_path / "det_10g.onnx"
    weights.write_bytes(b"synthetic detector")
    monkeypatch.setattr(compare_scrfd, "load_detector", lambda p: object())
    monkeypatch.setattr(
        compare_scrfd,
        "scan",
        lambda d, p: {"baseline": [{"bounds": [31, 4, 44, 14]}], "tile_additions": [{"bounds": [2, 24, 14, 37]}]},
    )
    assert prepare(desk, item, item.primary, weights) == 2
    page.reload()
    page.get_by_role("link", name="Inspect possible faces").click()
    assert _numbers(page) == (31, 4, 44, 14)
    detail = page.locator("canvas[data-hint-detail]")
    page.wait_for_function(
        "document.querySelector('[data-hint-detail]').getContext('2d').getImageData(72,72,1,1).data[0]>220"
    )
    assert page.evaluate("document.documentElement.scrollWidth") == width
    submit = page.get_by_role("button", name="Save region for review")
    assert submit.evaluate("b => b.getBoundingClientRect().bottom <= innerHeight")
    assert page.get_by_role("button", name="Dismiss this rectangle").is_visible()
    page.screenshot(path=str(tmp_path / "phone-hint.png"))
    page.get_by_role("link", name="Next rectangle").click()
    assert _numbers(page) == (2, 24, 14, 37)
    page.get_by_role("button", name="Dismiss this rectangle").click()
    page.reload()
    page.get_by_text("Dismissed rectangles (1)").click()
    page.get_by_role("button", name="Restore area at 2, 24").click()
    page.get_by_role("link", name="Inspect possible faces").click()
    page.get_by_role("link", name="Adjust rectangle").click()
    page.get_by_label("Right", exact=True).fill("43")
    page.get_by_role("link", name="Review adjusted area").click()
    assert page.url.endswith("#hint-detail")
    submit.click()
    assert page.get_by_alt_text("Region 1 crop").evaluate("async i=>{await i.decode();return i.naturalWidth}") == 12
    page.get_by_role("link", name="Mark a person").click()
    page.get_by_role("heading", name="Possible faces (1)").wait_for()
