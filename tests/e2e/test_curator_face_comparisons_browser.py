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


def test_two_museum_prints_share_one_reference_after_copy_review(page, curator_browser_server, tmp_path):
    """The independent museum catalogs name the same sitter on two prints of one pose."""
    import os
    from pathlib import Path
    import shutil

    from scripts.curator_regions import update_regions

    if not (archive := os.getenv("RHODESLI_DUMAS_PRACTICE")):
        pytest.skip("Requires the local Dumas museum teaching archive")
    url, key, workspace = curator_browser_server
    shutil.copytree(Path(archive), workspace, dirs_exist_ok=True)
    desk = CuratorWorkspace(workspace)
    sources = {i.title: i for i in desk.items()}
    # Hand-marked on the catalog scans using the 666x893, 434x625 and
    # 1688x2160 displayed source pixels, respectively.
    marks = {"cma-151356.jpg": ((666, 893), [195, 116, 485, 445]),
             "met-283117.jpg": ((434, 625), [145, 90, 301, 295]),
             "ph4998.jpg": ((1688, 2160), [529, 320, 1021, 960])}
    regions = {}
    for name, (size, bounds) in marks.items():
        item = sources[name]
        regions[name] = update_regions(item, asset_ref=item.primary["asset_ref"], digest=item.primary["sha256"],
                                       revision="0", action="propose", operator="Museum catalog exercise",
                                       bounds=list(map(str, bounds)), size=size)
        if name != "ph4998.jpg":
            photo = item.head("photo")
            desk.review(desk.find(item.batch_id, item.photo_id), regions[name], "", "human_confirmed",
                        "Museum catalog exercise", photo["evidence"], photo["vault_person_ref"])
    query = sources["ph4998.jpg"]
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(url)
    page.get_by_label("Access key").fill(key)
    page.get_by_role("button", name="Unlock").click()
    page.goto(f"{url}/?b={query.batch_id}&p={query.photo_id}")
    page.locator('[id="review-' + regions[query.title] + '"]').get_by_text("Compare with confirmed faces").click()
    card = page.get_by_role("article")
    details = card.locator("details").filter(has_text="other reference for this person")
    details.locator("summary").click()
    assert card.locator("img:visible").evaluate_all("async imgs => {await Promise.all(imgs.map(i => i.decode())); return imgs.length}") == 4
    links = card.get_by_role("link", name="Open reference photo", exact=False)
    assert links.count() == 2 and links.nth(0).get_attribute("href") != links.nth(1).get_attribute("href")
    for width in (375, 768, 1024):
        page.set_viewport_size({"width": width, "height": 812})
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        details.locator("summary").scroll_into_view_if_needed()
        page.screenshot(path=tmp_path / f"two-museum-prints-{width}.png")
    comparison_url = page.url
    first = sources["cma-151356.jpg"]
    page.goto(f"{url}/?b={first.batch_id}&p={first.photo_id}")
    page.get_by_text("Provenance and originals", exact=True).click()
    page.get_by_role("link", name="Find possible copies").click()
    assert page.get_by_role("heading", name="Compare scans").count() == 0
    page.get_by_role("link", name="Search for cropped or mounted prints").click()
    assert page.get_by_role("heading", name="Compare scans").count() == 1
    page.get_by_role("button", name="Same scan", exact=True).click()
    page.locator("p.status").get_by_text("Same scan", exact=True).wait_for()
    page.goto(comparison_url)
    card.get_by_text("2 confirmed regions · 1 source group after grouping known copies", exact=False).wait_for()
    assert card.get_by_role("link", name="Open reference photo", exact=False).count() == 1
    card.get_by_text("See 1 more source record for this photograph", exact=True).click()
    assert card.get_by_role("link", name="Open reference photo", exact=False).count() == 2
    assert card.get_by_role("link", name="Open source at www.metmuseum.org").get_attribute("href") == (
        "https://www.metmuseum.org/art/collection/search/283117"
    )
    page.set_viewport_size({"width": 375, "height": 812})
    card.get_by_text("See 1 more source record for this photograph", exact=True).scroll_into_view_if_needed()
    page.screenshot(path=tmp_path / "grouped-prints-both-catalogs.png")
    assert desk.find(query.batch_id, query.photo_id).head(regions[query.title]) is None
