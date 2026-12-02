"""Browser exercise of comparison, candidate-specific dismissal and human correction."""

import pytest

from scripts.curator_workspace import CuratorWorkspace
from tests.e2e.test_private_curator_browser import curator_browser_server  # noqa: F401
from tests.test_curator_face_comparisons import seed

pytestmark = [pytest.mark.e2e, pytest.mark.slow]


def test_private_region_review_on_phone(page, curator_browser_server, tmp_path):
    url, key, workspace = curator_browser_server
    desk = CuratorWorkspace(workspace)
    scans = seed(desk)
    reference = desk.find(scans["anchor"].batch_id, scans["anchor"].photo_id)
    ref_region, = reference.regions[1:]
    head = reference.head(ref_region)
    source_note = "Signed caption on anchor " + "e" * 120
    desk.review(reference, ref_region, head["revision"], "human_confirmed", "Test reviewer", source_note, "fixture:anchor")
    unknown = scans["unknown"]
    region, = unknown.regions[1:]
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.goto(f"{url}/?b={unknown.batch_id}&p={unknown.photo_id}")
    region_card = page.locator(f'[id="review-{region}"]')
    region_card.get_by_role("link", name="Compare with confirmed faces").click()
    page.get_by_role("heading", name="Compare faces").wait_for()
    assert page.get_by_role("article").count() == 2
    top = page.get_by_role("article").first
    assert top.get_by_role("heading", name="fixture:anchor").is_visible()
    assert top.get_by_text(source_note, exact=True).is_visible()
    assert top.get_by_role("img").evaluate_all("async images => { await Promise.all(images.map(i => i.decode())); return images.length }") == 2
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    views = page.get_by_role("navigation", name="Face comparisons")
    views.get_by_role("link", name="All references (2)").click()
    page.wait_for_load_state("load")
    assert views.locator('[aria-current="page"]').inner_text() == "All references (2)"
    assert views.locator("a").evaluate_all("""links => {
        const current = links.find(link => link.matches('[aria-current]'));
        return links.filter(link => link !== current).every(link =>
            getComputedStyle(link).backgroundColor !== getComputedStyle(current).backgroundColor);
    }""")
    zoom = top.get_by_role("link", name="Open full-size crop of region under review (new tab)")
    with page.expect_popup() as opened:
        zoom.click()
    popup = opened.value
    popup.wait_for_url(url + "/crop/**")
    assert popup.locator("img").evaluate("async img => { await img.decode(); return img.naturalWidth > 0 }")
    popup.close()
    for name in ("Return to this region", "Open reference photo · anchor.png"):
        assert page.get_by_role("link", name=name).bounding_box()["height"] >= 44
    page.screenshot(path=tmp_path / "synthetic-face-comparison.png")
    top.get_by_role("button", name="Rule out for this region").click()
    page.get_by_role("link", name="Ruled out (1)").click()
    top.get_by_role("button", name="Restore candidate").click()
    page.get_by_role("link", name="Visual suggestions (2)").click()
    top.get_by_label("Evidence for this identification").fill("Verso inscription independently supports this fixture.")
    top.get_by_role("button", name="Confirm this person").click()
    region_card.get_by_text("Human confirmed", exact=True).wait_for()
    page.reload()
    region_card.get_by_text("fixture:anchor", exact=True).wait_for()
    region_card.get_by_role("button", name="Undo latest decision").click()
    region_card.get_by_text("No current human decision.").wait_for()
    region_card.get_by_text("Record review", exact=True).click()
    region_card.get_by_label("Evidence or review note").fill("The inscription could refer to either sibling.")
    region_card.get_by_role("button", name="Keep unresolved").click()
    region_card.get_by_text("Reviewed · unresolved", exact=True).wait_for()
    reopened = CuratorWorkspace(workspace).find(unknown.batch_id, unknown.photo_id)
    assert reopened.head(region)["state"] == "unresolved"
    assert [r["state"] for r in reopened.history[region]] == ["human_confirmed", "retracted", "unresolved"]
