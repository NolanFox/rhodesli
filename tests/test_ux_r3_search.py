"""Archive search through the form and its returned HTMX fragment, with synthetic prints."""

import pytest
from bs4 import BeautifulSoup


@pytest.fixture
def prints(client, auth_disabled, monkeypatch, tmp_path):
    from app import main, supabase_data
    from app.fixture_supabase import FixtureClient
    from core.photo_registry import PhotoRegistry

    metadata = {
        "month": {"date_taken": "April 1926", "date_taken_source": "human"},
        "span": {"date_taken": "1917–1921", "date_taken_source": "human"},
        "nested": {"date_taken": "2016-01-01 10:00:00"},
    }
    registry = PhotoRegistry()
    for key, fields in metadata.items():
        registry.register_photo(key, f"{key}.jpg")
        registry.set_metadata(key, fields)

    db = FixtureClient(tmp_path)
    db.store.rows("photos").extend({"photo_id": key, "path": ""} for key in metadata)
    db.store.rows("photo_communities").extend({"photo_id": key, "community_id": "prints"} for key in metadata)
    db.store.rows("date_labels").extend(
        [
            {"photo_id": "month", "best_year_estimate": 1926},
            {"photo_id": "span", "best_year_estimate": 1919},
            {
                "photo_id": "nested",
                "data": {"date_estimation": {"best_year_estimate": 1923, "probable_range": [1921, 1927]}},
            },
        ]
    )
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: db)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: dict(id=slug, slug=slug, is_public=True))
    monkeypatch.setattr(main, "load_photo_registry", lambda: registry)
    monkeypatch.setattr(main, "_photo_cache", metadata)
    monkeypatch.setattr(main, "_photo_id_aliases", {})
    return client


@pytest.mark.parametrize(
    "period, captions",
    [
        ("1920s", {"month": "April 1926", "nested": "Estimated · c. 1923 · 1921–1927"}),
        ("1910s", {"span": "1917–1921"}),
        ("1923", {"nested": "1921–1927"}),
        ("1924–1928", {"month": "April 1926"}),
    ],
)
def test_temporal_post_keeps_caption_and_destination(prints, period, captions):
    response = prints.post(
        "/c/prints/tools/search", data={"q": f"Photos from {period}"}, headers={"HX-Request": "true"}
    )
    assert response.status_code == 200
    results = BeautifulSoup(response.text, "html.parser")
    links = results.select("#search-results a")
    assert sorted(a["href"] for a in links) == sorted(f"/c/prints/photo/{key}" for key in captions)
    for link in links:
        assert captions[link["href"].rsplit("/", 1)[-1]] in link.get_text() and "~" not in link.get_text()


@pytest.mark.parametrize("path, prefix", [("/c/prints", "/c/prints"), ("/c/rhodes", ""), ("", "")])
def test_search_navigation(prints, path, prefix):
    page = BeautifulSoup(prints.get(f"{path}/tools/search").text, "html.parser")
    form = page.select_one("main#main-content form")
    assert form["hx-post"] == f"{prefix}/tools/search"
    assert form["hx-target"] == "#search-results" and form["hx-swap"] == "outerHTML"
    assert not page.select("main nav")
    for suffix in ("", "/estimate", "/compare", "/search"):
        assert page.select_one(f'a[href="{prefix}/tools{suffix}"]')
    hub = BeautifulSoup(prints.get(f"{path}/tools").text, "html.parser")
    for tool in ("estimate", "compare", "search"):
        assert hub.select_one(f'[data-testid="tool-card-{tool}"]')["href"] == f"{prefix}/tools/{tool}"
    redirect = prints.get(f"{path}/estimate?photo=month", follow_redirects=False)
    assert redirect.status_code == 302 and redirect.headers["location"] == f"{prefix}/tools/estimate?photo=month"
