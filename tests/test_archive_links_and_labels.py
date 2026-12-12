"""Visitor links and count labels. All archive records are synthetic."""

from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup
from fasthtml.common import to_xml


@pytest.mark.parametrize("requested,prefix", [("", ""), ("/c/rhodes", ""), ("/c/prints", "/c/prints")])
def test_search_keeps_archive_in_header_form_and_canonical(client, monkeypatch, auth_disabled, requested, prefix):
    from app import main, supabase_data

    monkeypatch.setattr(
        supabase_data,
        "get_community_by_slug",
        lambda slug: dict(id=slug, slug=slug, name="Prints & Maps", is_public=True),
    )
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda community: set())
    path = f"{requested}/tools/search"
    response = client.get(path, params={"q": "glass & film"})
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    (canonical,) = page.select('link[rel="canonical"]')
    url = urlsplit(canonical["href"])
    assert url.path == f"{prefix}/tools/search"
    assert parse_qs(url.query) == {"q": ["glass & film"]}
    assert page.select_one("nav a")["href"] == f"{prefix}/"
    assert ("Prints & Maps" in page.nav.get_text()) == bool(prefix)
    assert page.select_one("form[hx-post]")["hx-post"] == f"{prefix}/tools/search"
    assert page.select_one('input[name="q"]')["placeholder"] == "Search by name, decade or location"
    examples = [btn.get_text(strip=True) for btn in page.select('button[onclick*="requestSubmit"]')]
    assert examples == ["Photos from the 1940s", "Wedding photos", "How many photos are in the archive?"]
    partial = client.get(path, headers={"HX-Request": "true"})
    assert partial.status_code == 200
    assert not BeautifulSoup(partial.text, "html.parser").select('link[rel="canonical"]')


@pytest.mark.parametrize("slug,prefix", [("rhodes", ""), ("prints", "/c/prints")])
def test_modal_print_link_and_correction_targets(monkeypatch, slug, prefix):
    from app import main, page_routes

    monkeypatch.setattr(main, "get_photo_metadata", lambda key: dict(filename="sample.jpg", faces=[]))
    monkeypatch.setattr(main, "get_photo_dimensions", lambda filename: (80, 60))
    monkeypatch.setattr(main, "load_registry", lambda: None)
    monkeypatch.setattr(main, "canonical_photo_id", lambda key: key)
    monkeypatch.setattr(main, "_photo_cache", {})
    monkeypatch.setattr(main, "_load_date_labels", lambda: {"sample": {"best_year_estimate": 1920}})
    monkeypatch.setattr(main, "_load_search_index", lambda: [])
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {})
    monkeypatch.setattr(page_routes, "photo_url", lambda filename: "")
    for name in (
        "_photo_annotations_section",
        "_build_face_alignment_section",
        "_photo_metadata_display",
        "_build_upload_provenance_line",
    ):
        monkeypatch.setattr(main, name, lambda *args, **kwargs: None)
    (modal,) = page_routes.photo_view_content("sample", is_partial=True, community_slug=slug)
    page = BeautifulSoup(to_xml(modal), "html.parser")
    view = page.select_one('a[href$="/photo/sample"]')["href"]
    assert page.select_one("[data-share-url]")["data-share-url"] == view == f"{prefix}/photo/sample"
    form = page.select_one('form[action$="/correct-date"]')
    assert form["action"] == form["hx-post"] == f"{prefix}/api/photo/sample/correct-date"


@pytest.mark.parametrize(
    "count,expected",
    [
        (0, "0 photos and 0 identified people"),
        (1, "1 photo and 1 identified person"),
        (2, "2 photos and 2 identified people"),
    ],
)
def test_search_count_labels(count, expected):
    from app.nl_query_executor import _execute_aggregate
    from app.tools_routes import _render_search_results

    db = MagicMock()
    query = db.table.return_value.select.return_value
    query.execute.return_value.count = count
    query.neq.return_value.execute.return_value.count = count
    result = _execute_aggregate({}, db)
    assert expected in result["message"]
    page = BeautifulSoup(to_xml(_render_search_results(result, "")), "html.parser")
    labels = [node.get_text(strip=True) for node in page.select(".grid p:last-child")]
    assert labels == (["Photo", "Person"] if count == 1 else ["Photos", "People"])
