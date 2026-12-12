"""Synthetic Estimate page checks. No photo uploads or image processing."""

from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup


@pytest.fixture
def estimate(client, monkeypatch, auth_disabled):
    from app import main

    photos = {f"print-{n}": {"path": f"print-{n}.jpg", "collection": "Test prints"} for n in range(49)}
    photos["print-0"].update(date_taken="June 1924", date_taken_source="human", exif_datetime="2019-08-11 12:30:00")
    photos["print-3"].update(date_taken="1916–1920", date_taken_source="human")
    photos["print-24"]["faces"] = [{}]
    model = {"best_year_estimate": 1936, "probable_range": [1932, 1941], "source": "human"}
    labels = {"print-0": model, "print-1": model, "print-2": {"date_estimation": model}}
    monkeypatch.setattr(main, "_photo_cache", photos)
    monkeypatch.setattr(main, "_photo_id_aliases", {})
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)
    monkeypatch.setattr(main, "_load_search_index", lambda: [])
    monkeypatch.setattr(main, "load_registry", lambda: None)
    monkeypatch.setattr(main, "load_photo_registry", lambda: None)
    monkeypatch.setattr(main, "get_crop_files", set)
    monkeypatch.setattr("core.storage.get_photo_url", lambda name: f"/static/{name}")
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: {"slug": slug, "name": "Test archive"})
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda community: set(photos))

    def fetch(path):
        headers = {"HX-Request": "true"} if "/api/" in path else {}
        response = client.get(path, headers=headers, follow_redirects=False)
        assert response.status_code == 200
        return BeautifulSoup(response.text, "html.parser")

    return fetch


@pytest.mark.parametrize("number,entry", [(0, "June 1924"), (1, None), (2, None), (3, "1916–1920")])
def test_estimate_provenance_and_share(estimate, number, entry):
    path = f"/c/sample/tools/estimate?photo=print-{number}"
    page = estimate(path)
    visible = page.main.get_text(" ", strip=True)
    share = page.main.select_one("[data-share-url]")
    assert urlsplit(share["data-share-url"]).path == "/c/sample/tools/estimate"
    assert urlsplit(share["data-share-url"]).query == f"photo=print-{number}"
    assert page.select_one('meta[property="og:url"]')["content"] == share["data-share-url"]
    assert page.select_one('meta[property="og:description"]')["content"] == share["data-share-text"]
    assert page.main.select_one(f'a[href="/c/sample/photo/print-{number}"]')
    assert page.main.select_one('a[href="/c/sample/tools/estimate"]')
    if entry:
        assert entry in visible and "entered by the archive" in visible
        assert "How we estimated this" not in visible and "Based on visual analysis" not in visible
        assert "Archive" in share.get_text() and entry in share["data-share-title"]
        assert "entered by the archive" in share["data-share-text"]
        assert "AI" not in str(share) and "2019" not in str(share)
    else:
        assert "1932–1941" in visible and "reviewed by a person" in visible
        assert "AI date estimate" in share["data-share-text"] and "1936" in share["data-share-text"]
        assert "confidence" not in visible.lower()


@pytest.mark.parametrize("prefix", ["", "/c/sample"])
def test_estimate_picker_and_forms(estimate, prefix):
    from fasthtml.common import to_xml
    from app.estimate_routes import _build_geography_retry_form

    first = estimate(prefix + "/tools/estimate")
    assert all(a["href"].startswith(prefix + "/") for a in first.select('a[href^="/"]'))
    upload = first.select_one('[data-testid="estimate-upload-form"]')
    assert upload["action"] == upload["hx-post"] == prefix + "/api/estimate/upload"
    assert "Rhodes" not in upload.select_one('[name="text_hints"]')["placeholder"]
    assert upload.find(id=upload.select_one('input[type="file"]')["aria-labelledby"])
    for field in upload.select("textarea"):
        assert upload.find("label", attrs={"for": field["id"]})
    retry = BeautifulSoup(to_xml(_build_geography_retry_form("sample", ".jpg", nav_prefix=prefix)), "html.parser")
    assert retry.form["action"] == retry.form["hx-post"] == prefix + "/api/estimate/retry"

    grid = first.select_one("#estimate-photo-grid")
    links = grid.select("a")
    for n in (1, 2):
        more = grid.select_one("#load-more-estimate")
        assert more["hx-get"] == f"{prefix}/api/estimate/photos?page={n}"
        grid = estimate(more["hx-get"])
        links.extend(grid.select("a"))
    assert not grid.select_one("#load-more-estimate")
    assert len(links) == len({a["aria-label"] for a in links}) == 49
    assert "1 face" in links[24]["aria-label"] and "1 faces" not in links[24]["aria-label"]
    assert [a["href"] for a in links] == [f"{prefix}/tools/estimate?photo=print-{n}" for n in range(49)]
