"""Visitor discovery through the real archive gate and synthetic browse destinations."""

import pytest

from tests.test_archive_contract_people import A, ARCHIVES, B, _EmptyDB, synthetic_archive
from tests.test_archive_navigation import Markup

PATH = "/api/onboarding/discover"


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import main, supabase_data

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    public = {row["slug"]: dict(row, privacy="public") for row in (A, B)}
    monkeypatch.setattr(supabase_data, "get_community_by_slug", public.get)
    docs = [
        {"photo_id": "a_only", "best_year_estimate": 1956},
        {"photo_id": "b_only", "estimated_decade": 1900},
        {"photo_id": "hash_shared", "best_year_estimate": 1934},
        {"photo_id": "inbox_shared", "cache_photo_id": "hash_shared", "best_year_estimate": 1934},
        {"photo_id": "a_only", "cache_photo_id": "b_only", "best_year_estimate": 1881},
        {"photo_id": "b_only", "cache_photo_id": "a_only", "best_year_estimate": 1891},
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    return client


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_discovery_links_open_only_local_photos(visitor, prefix, own, foreign):
    dest = prefix if own == "b" else ""
    decade = 1950 if own == "a" else 1900
    response = visitor.get(prefix + PATH)
    links = Markup(response).links()
    assert "no-store" in response.headers["cache-control"]
    assert f"{decade}s" in response.text
    assert links == [f"{dest}/timeline?start={decade}&end={decade + 9}&context=off", dest + "/photos"]
    for link in links:
        page = visitor.get(link)
        assert page.status_code == 200
        assert f"Archive photo fixture-{own}_only.jpg" in page.text
        assert f"fixture-{foreign}_only" not in page.text
        assert "hash_shared" not in page.text

    assert visitor.get(prefix + PATH, params={"photo_id": f"{own}_only"}).content == response.content
    for key in (f"{foreign}_only", "inbox_shared", "hash_shared", "missing"):
        denied = visitor.get(prefix + PATH, params={"photo_id": key})
        assert denied.status_code == 404 and not denied.content


def _unexpected(*args, **kwargs):
    pytest.fail("Discovery accessed an unrelated or unavailable data source")


def test_legacy_inputs_cannot_personalize_or_reflect_in_fragment(visitor, monkeypatch):
    from app import main

    for name in ("load_registry", "get_crop_files", "resolve_face_image_url", "_load_date_labels"):
        monkeypatch.setattr(main, name, _unexpected)
    monkeypatch.setattr("core.registry._load_surname_variants", _unexpected)
    plain = visitor.get(PATH)
    assert Markup(plain).links()
    for hx in ({}, {"HX-Request": "true"}):
        result = visitor.get(
            PATH,
            params={"surnames": ["untrusted-input", "<script>"], "people": "foreign-input"},
            headers={**hx, "surnames": "header-input", "Cookie": "surnames=cookie-input"},
        )
        assert result.status_code == 200 and result.content == plain.content
        assert all(tag in {"nav", "h3", "p", "div", "a"} for tag, _ in Markup(result).elements)


def test_owned_alias_uses_the_durable_timeline_record(visitor, monkeypatch):
    from app import main

    main.load_photo_registry().register_photo("inbox_local", "scan.jpg")
    main._photo_cache["display"] = {"photo_id": "display", "filename": "scan.jpg", "faces": []}
    main._photo_id_aliases["inbox_local"] = "display"
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: {"inbox_local"})
    docs = [
        {"photo_id": "inbox_local", "cache_photo_id": "display", "best_year_estimate": 1929},
        {"photo_id": "display", "best_year_estimate": 1918},
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    links = Markup(visitor.get(PATH)).links()
    assert links == ["/timeline?start=1920&end=1929&context=off", "/photos"]
    timeline = visitor.get(links[0])
    assert timeline.status_code == 200 and "Archive photo scan.jpg" in timeline.text


@pytest.mark.parametrize("years", [(), (1908, "unknown")])
def test_no_usable_timeline_still_opens_the_local_grid(visitor, monkeypatch, years):
    from app import main

    docs = [{"photo_id": "b_only", "best_year_estimate": year} for year in years]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    prefix, own, foreign = ARCHIVES[-1]
    links = Markup(visitor.get(prefix + PATH)).links()
    assert links == [prefix + "/photos"]
    grid = visitor.get(links[0])
    assert grid.status_code == 200 and f"fixture-{own}_only" in grid.text
    assert f"fixture-{foreign}_only" not in grid.text


@pytest.mark.parametrize("members", [set(), {"inbox_shared"}, {"unregistered"}])
def test_unproven_photos_offer_no_links(visitor, monkeypatch, members):
    from app import main

    main._photo_cache["unregistered"] = {"filename": "unregistered.jpg"}
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: members)
    monkeypatch.setattr(main, "_load_search_index", _unexpected)
    response = visitor.get(PATH)
    assert "No photos" in response.text and not Markup(response).links()


@pytest.mark.parametrize(
    "community",
    [dict(B, privacy="public"), A, dict(A, privacy="private"), dict(A, privacy="unlisted"), dict(A, privacy=None)],
)
def test_nonpublic_or_wrong_archive_is_denied(visitor, monkeypatch, community):
    from app import main, supabase_data

    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda _: community)
    monkeypatch.setattr(main, "_load_search_index", _unexpected)
    response = visitor.get(PATH)
    assert response.status_code == 404 and not response.content


def test_unknown_or_unscoped_archive_never_falls_back_to_global_data(visitor, monkeypatch):
    from app import browse_routes, main, supabase_data

    monkeypatch.setattr(main, "_load_search_index", _unexpected)
    assert visitor.get("/c/missing" + PATH).status_code == 404
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: None)
    unavailable = visitor.get(PATH)
    assert "Archive unavailable" in unavailable.text and not Markup(unavailable).links()
    monkeypatch.setattr(browse_routes, "_scope_is_configured", lambda: False)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    unscoped = visitor.get(PATH)
    assert unscoped.status_code == 404 and not unscoped.content


def test_generation_change_discards_discovery_links(visitor, monkeypatch):
    from app import archive_scope, main

    load = main._load_search_index

    def invalidate_during_read():
        docs = load()
        archive_scope.invalidate()
        return docs

    monkeypatch.setattr(main, "_load_search_index", invalidate_during_read)
    response = visitor.get(PATH)
    assert response.status_code == 503 and response.headers["retry-after"]
    assert "no-store" in response.headers["cache-control"] and not response.content
