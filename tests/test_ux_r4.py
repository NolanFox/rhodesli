"""Synthetic regression cases for visitor dates, navigation and keyboard controls."""

import re
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlsplit

import pytest
from bs4 import BeautifulSoup
from fasthtml.common import to_xml


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("other_year", [1897, 1903])
def test_choose_whole_observation(reverse, other_year):
    from app.components.photo_analysis import _select_date_document

    rich = dict(best_year_estimate=1897, probable_range=[1894, 1900], source="human")
    rows = [rich, dict(best_year_estimate=other_year)]
    selected = _select_date_document(rows[::-1] if reverse else rows)
    if reverse or other_year == 1897:
        assert selected["source"] == "human" and selected["probable_range"] == [1894, 1900]
    else:
        assert selected["best_year_estimate"] == 1903
        assert "source" not in selected and "probable_range" not in selected
    assert bool(selected["_index_conflicts"]) == (other_year != 1897)


@pytest.mark.parametrize("outer", [None, "", 1874])
def test_nested_values_survive_empty_fields(outer):
    from app.components.photo_analysis import _date_fields

    nested = dict(best_year_estimate=1874, probable_range=[1872, 1877])
    raw = dict(date_estimation=nested, best_year_estimate=outer, probable_range=None)
    fields = _date_fields(raw)
    assert fields["best_year_estimate"] == 1874 and fields["probable_range"] == [1872, 1877]
    assert raw["best_year_estimate"] == outer and raw["probable_range"] is None
    assert "source" not in fields and _date_fields(None) == {}


@pytest.mark.parametrize("scalar", [None, 1936, 1924])
def test_archive_date_is_searchable_without_matching_scalar(monkeypatch, tmp_path, scalar):
    from app import main
    from app.fixture_supabase import FixtureClient
    from app.nl_query_executor import _matching_dates
    from core.photo_registry import PhotoRegistry

    registry = PhotoRegistry()
    registry.register_photo("a", "a.jpg")
    registry.set_metadata("a", dict(date_taken="June 1924", date_taken_source="human"))
    monkeypatch.setattr(main, "load_photo_registry", lambda: registry)
    db = FixtureClient(tmp_path)
    if scalar:
        db.store.rows("date_labels").append(dict(photo_id="a", best_year_estimate=scalar))
    assert _matching_dates(db, [(1920, 1929)]) == {"a": (1924, "June 1924")}
    assert _matching_dates(db, [(1930, 1939)]) == {}


@pytest.fixture(params=["", "/c/sample", "/c/rhodes"])
def compare(request, client, monkeypatch, auth_disabled):
    from app import main

    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "load_registry", lambda: Mock(get_identity=lambda _: {"name": "Pilot"}))
    monkeypatch.setattr(main, "get_photo_metadata", lambda _: {"path": "a.jpg"})
    monkeypatch.setattr(main, "get_crop_files", set)
    monkeypatch.setattr("core.storage.get_photo_url", lambda name: f"/static/{name}")
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: {"slug": slug, "name": "Test archive"})
    response = client.get(request.param + "/tools/compare?photo_id=a&person_id=b")
    assert response.status_code == 200
    return BeautifulSoup(response.text, "html.parser"), "" if request.param == "/c/rhodes" else request.param


def test_compare_destinations(compare):
    page, prefix = compare
    api = prefix + "/api/compare/"
    assert urlsplit(page.select_one('meta[property="og:url"]')["content"]).path == prefix + "/tools/compare"
    assert page.select_one("#compare-results-area")["hx-post"] == api + "execute"
    scripts = "\n".join(script.get_text() for script in page.select("script"))
    assert re.findall(r"""htmx\.ajax\(['"]POST['"],\s*['"]([^'"]+/compare/execute)['"]""", scripts) == [api + "execute"]
    assert {i["hx-get"] for i in page.select("input[hx-get]")} == {
        f"{api}search-unified?types={kind}&slot={slot}" for kind in ("person", "photo") for slot in ("source", "target")
    }
    forms = page.select("main form")
    assert len(forms) == 2 and all(f["action"] == f["hx-post"] == api + "upload" for f in forms)


def test_compare_menu_precedes_main(compare):
    page, prefix = compare
    assert page.main.find_previous(id="mobile-nav-overlay") and not page.main.select("nav")
    assert page.select_one(f'#mobile-nav-overlay a[href="{prefix}/tools/estimate"]')


def test_compare_upload_names(compare):
    page, _ = compare
    assert [i.get("aria-label") for i in page.select('input[type="file"]')] == [
        "Upload source photo",
        "Upload target photo",
    ]


@pytest.mark.parametrize("page,expected", [(0, []), (1, [25]), (2, [48]), (3, [])])
def test_only_first_added_link_gets_focus(monkeypatch, page, expected):
    from app import main
    from app.estimate_routes import _estimate_picker_items

    photos = {str(i): {"path": "a.jpg"} for i in range(49)}
    photos["24"] = {}
    monkeypatch.setattr(main, "_photo_cache", photos)
    monkeypatch.setattr("core.storage.get_photo_url", lambda _: "/static/a.jpg")
    links = BeautifulSoup(to_xml(tuple(_estimate_picker_items("", page))), "html.parser").select("a")
    assert [int(a["href"].split("=")[-1]) for a in links if a.get("hx-on::after-settle") == "this.focus()"] == expected


@pytest.mark.parametrize("path", ["/c/sample/", "/c/sample/tools/search?q=x&tab=y#results", "//example.invalid", ""])
def test_login_retry_destination(client, monkeypatch, path):
    from app import main

    monkeypatch.setattr(main, "is_auth_enabled", lambda: True)
    monkeypatch.setattr("app.rate_limit.check_rate_limit", lambda *args, **kwargs: True)
    provider = AsyncMock(side_effect=[(None, "Retry"), ({"id": "fixture"}, None)])
    monkeypatch.setattr(main, "login_with_supabase", provider)
    response = client.get("/login", params={"next": path})
    for _ in range(2):
        action = BeautifulSoup(response.text, "html.parser").form["action"]
        assert action.startswith("/login")
        response = client.post(
            action, data={"email": "test@example.invalid", "password": "test"}, follow_redirects=False
        )
    assert response.status_code == 303
    assert response.headers["location"] == (path if path.startswith("/c/") else "/")
