"""Finishing a local detector pass leaves an in-progress manual mark intact."""

import fcntl

import pytest

from scripts import curator_hint_jobs as jobs
from scripts.curator_region_hints import prepare
from scripts.curator_workspace import CuratorWorkspace
from scripts.rehearsals.archive_album import compare_scrfd
from tests.e2e.test_curator_regions_browser import _import
from tests.e2e.test_private_curator_browser import curator_browser_server  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_progress_updates_in_place_while_marking(page, curator_browser_server, tmp_path, monkeypatch):
    _import(curator_browser_server, page)
    desk = CuratorWorkspace(curator_browser_server[2])
    item = next(row for row in desk.items() if not row.is_companion)
    asset = item.primary
    with (desk.workspace / jobs._LOCK).open("w+b") as reservation:
        fcntl.flock(reservation, fcntl.LOCK_EX)
        reservation.write(jobs._key(item, asset))
        reservation.flush()
        page.reload()
        page.get_by_role("link", name="Check progress").wait_for()
        url = page.url
        for name, number in (("Left", "3"), ("Top", "4"), ("Right", "31"), ("Bottom", "36")):
            page.get_by_label(name, exact=True).fill(number)
        focused = page.get_by_label("Bottom", exact=True)
        assert focused.evaluate("el => el === document.activeElement")
        weights = tmp_path / "det_10g.onnx"
        weights.write_bytes(b"fixture weights")
        monkeypatch.setattr(compare_scrfd, "load_detector", lambda _: object())
        monkeypatch.setattr(
            compare_scrfd, "scan", lambda *_: {"baseline": [{"bounds": [4, 5, 17, 18]}], "tile_additions": []}
        )
        assert prepare(desk, item, asset, weights) == 1
    response = page.get_by_role("link", name="Inspect possible faces")
    response.wait_for(timeout=15000)
    assert page.url == url and focused.evaluate("el => el === document.activeElement")
    assert [page.get_by_label(k, exact=True).input_value() for k in ("Left", "Top", "Right", "Bottom")] == [
        "3",
        "4",
        "31",
        "36",
    ]
    assert page.locator("[data-region-draft]").is_visible()
    response.click()
    assert page.get_by_label("Left", exact=True).input_value() == "4"
