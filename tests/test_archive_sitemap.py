"""Exercise the dotted sitemap route through community rewriting and the archive gate."""

from xml.etree import ElementTree

import pytest

from tests.test_archive_contract_people import A, ARCHIVES, _EmptyDB, synthetic_archive

SITE = "https://archive.test"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def _blocked(*args, **kwargs):
    pytest.fail("Scoped sitemap accessed global discovery data or media")


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import archive_scope, main, page_routes

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    monkeypatch.setattr(main, "SITE_URL", SITE + "/")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset())
    monkeypatch.setattr(page_routes, "_sitemap_cache_body", "")
    monkeypatch.setattr(page_routes, "_sitemap_cache_site_url", "")
    monkeypatch.setattr(page_routes, "_sitemap_cache_ts", 0.0)
    return client


def _locations(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    root = ElementTree.fromstring(response.content)
    assert root.tag == NS + "urlset"
    locations = [entry.findtext(NS + "loc") for entry in root]
    assert len(locations) == len(set(locations))
    return set(locations)


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_public_page_links_stay_in_archive(visitor, monkeypatch, prefix, own, foreign):
    from app import archive_scope, main, page_routes

    monkeypatch.setattr(page_routes, "_build_sitemap_xml", _blocked)
    monkeypatch.setattr(main, "get_photo_metadata", _blocked)
    monkeypatch.setattr(main, "get_crop_files", _blocked)
    monkeypatch.setattr(main.storage, "get_photo_url", _blocked)
    registry = main.load_registry()
    get_identity = registry.get_identity

    def local_identity(iid):
        if iid not in {f"ident-{own}", "ident-joint", f"unknown-{own}"}:
            pytest.fail("Fetched an identity outside the archive")
        return get_identity(iid)

    monkeypatch.setattr(registry, "get_identity", local_identity)
    headers = {"Host": "other.test", "X-Forwarded-Host": "proxy.test", "X-Forwarded-Proto": "http"}
    base = SITE + prefix
    expected = {
        base + "/",
        base + "/help",
        base + "/tools/compare",
        base + "/tools/estimate",
        base + f"/photo/{own}_only",
        base + f"/person/ident-{own}",
        base + "/person/ident-joint",
    }
    # Page discovery never advertises original images, crops or downloads, even when published.
    published = {f"photos/fixture-{key}_only.jpg" for key in (own, foreign)} | {f"crops/inbox_joint_{own}.jpg"}
    for keys in (frozenset(), frozenset(published)):
        monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", keys)
        response = visitor.get(prefix + "/sitemap.xml", headers=headers)
        assert _locations(response) == expected
        assert "no-store" in response.headers["cache-control"]
        for marker in (f"ident-{foreign}", f"{foreign}_only", "hash_shared", "ident-dup", "inbox_", ".jpg", "Fixture"):
            assert marker not in response.text


def test_open_cache_is_neither_read_nor_replaced_by_scoped_requests(visitor, monkeypatch):
    from app import browse_routes, main, page_routes, supabase_data

    with monkeypatch.context() as local:
        local.setattr(browse_routes, "_scope_is_configured", lambda: False)
        local.setattr(supabase_data, "get_supabase_client", lambda: None)
        local.setattr(main, "_get_community_registry_photo_ids", lambda _: None)
        legacy = visitor.get("/sitemap.xml")
        assert {SITE + "/photo/a_only", SITE + "/photo/b_only"} <= _locations(legacy)
        assert page_routes._sitemap_cache_body == legacy.text

    monkeypatch.setattr(page_routes, "_build_sitemap_xml", _blocked)
    for prefix, own, foreign in [*ARCHIVES, ARCHIVES[0]]:
        response = visitor.get(prefix + "/sitemap.xml")
        assert SITE + prefix + f"/person/ident-{own}" in _locations(response)
        assert f"{foreign}_only" not in response.text and f"ident-{foreign}" not in response.text
        assert page_routes._sitemap_cache_body == legacy.text


def test_xml_escaping_and_canonical_alias_segments(visitor, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "SITE_URL", SITE + "/arts&history/")
    key = 'scan & <"1">?#'
    main._photo_cache[key] = {}
    main._photo_id_aliases["inbox_local"] = key
    main.load_photo_registry().register_photo("inbox_local", "scan.jpg")
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: {"inbox_local"})
    response = visitor.get("/sitemap.xml")
    assert SITE + "/arts&history/photo/scan%20%26%20%3C%221%22%3E%3F%23" in _locations(response)
    assert "arts&amp;history" in response.text and "inbox_local" not in response.text


def test_dotted_route_methods_and_url_budget(visitor, monkeypatch):
    from app import page_routes

    monkeypatch.setattr(page_routes, "_SITEMAP_URL_LIMIT", 5)
    path = "/c/fox-family/sitemap.xml"
    headers = {"Accept-Encoding": "identity"}
    response = visitor.get(path, headers=headers)
    assert len(_locations(response)) == 5
    head = visitor.head(path, headers=headers)
    assert head.status_code == 200 and head.content == b""
    assert head.headers["content-type"] == response.headers["content-type"]
    assert head.headers["content-length"] == response.headers["content-length"]
    assert visitor.post(path).status_code in {404, 405}
    assert visitor.get("/c/fox-family/other.xml").status_code == 404


@pytest.mark.parametrize("privacy", ["private", "unlisted"])
def test_nonpublic_community_is_not_indexed(visitor, monkeypatch, privacy):
    from app import main, supabase_data

    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda _: dict(A, privacy=privacy))
    monkeypatch.setattr(main, "load_registry", _blocked)
    for path in ("/sitemap.xml", "/c/rhodes/sitemap.xml"):
        assert visitor.get(path).status_code == 404


def test_scope_loss_cannot_reach_open_builder_or_people(visitor, monkeypatch):
    from app import main, page_routes

    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: None)
    monkeypatch.setattr(main, "load_registry", _blocked)
    monkeypatch.setattr(page_routes, "_build_sitemap_xml", _blocked)
    response = visitor.get("/sitemap.xml")
    assert response.status_code == 404 or (response.status_code == 200 and "Archive unavailable" in response.text)
    assert "<loc>" not in response.text
