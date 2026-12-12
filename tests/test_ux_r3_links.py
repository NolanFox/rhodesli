"""Archive URLs in visitor components. No form submissions."""

import pytest
from bs4 import BeautifulSoup
from fasthtml.common import to_xml


def _html(component):
    return BeautifulSoup(to_xml(component), "html.parser")


@pytest.mark.parametrize("slug,prefix", [(None, ""), ("rhodes", ""), ("prints", "/c/prints")])
def test_menu_and_sign_in_keep_archive(monkeypatch, slug, prefix):
    from app import main

    monkeypatch.setattr(main, "is_auth_enabled", lambda: True)
    links = main._public_nav_links(community_slug=slug)
    nav = _html(main._public_page_nav(links, community_slug=slug))
    counts = dict(confirmed=0, rejected=0, to_review=0, skipped=0)
    sidebar = _html(main.sidebar(counts, community_slug=slug, community={"slug": slug}))

    mobile = nav.select_one("#mobile-nav-overlay").extract()
    for menu in (nav, mobile, sidebar):
        for tool in ("compare", "estimate"):
            (link,) = menu.select(f'a[href$="/tools/{tool}"]')
            assert link["href"] == f"{prefix}/tools/{tool}"
        (login,) = menu.select('a[href*="/login"]')
        assert login["href"] == (f"{prefix}/login?next={prefix}/" if prefix else "/login")


def test_empty_archive_tools(monkeypatch):
    from app import main, page_routes

    monkeypatch.setattr(main, "_get_community_photo_ids", lambda community: set())
    monkeypatch.setattr(main, "_get_community_identity_ids", lambda community: None)
    landing = page_routes._community_landing_page({"slug": "prints"}, "prints")
    links = _html(landing[-1]).select('a[href*="/tools/"]')
    assert sorted(a["href"] for a in links) == ["/c/prints/tools/compare", "/c/prints/tools/estimate"]


@pytest.mark.parametrize("prefix", ["", "/c/prints"])
def test_comment_and_photo_annotation_posts(monkeypatch, prefix):
    from app import main, person_routes

    monkeypatch.setattr(main, "_load_person_comments", lambda: {"comments": {"sample": [{"id": "note"}]}})
    monkeypatch.setattr(main, "_load_annotations", lambda: {"annotations": {}})
    comments = _html(person_routes._person_comments_section("sample", is_admin=True, nav_prefix=prefix))
    comment_url = f"{prefix}/api/person/sample/comment"
    assert comments.select_one("form")["hx-post"] == comment_url
    assert comments.select_one("button[hx-post]")["hx-post"] == f"{comment_url}/note/hide"
    annotations = _html(main._photo_annotations_section("sample", nav_prefix=prefix))
    assert annotations.select_one("form")["hx-post"] == f"{prefix}/api/annotations/submit"


@pytest.mark.parametrize("prefix", ["", "/c/prints"])
def test_compare_tool_tabs(prefix):
    from app.main import compare_routes

    tabs = _html(compare_routes._tools_nav_bar(active_tool="compare", nav_prefix=prefix))
    assert sorted(link["href"] for link in tabs.select("a")) == [
        f"{prefix}/tools",
        f"{prefix}/tools/compare",
        f"{prefix}/tools/estimate",
        f"{prefix}/tools/search",
    ]
