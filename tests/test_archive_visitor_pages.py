"""The directory is public. Visible entries, evidence and counts belong to an archive."""

import pytest

from tests.test_archive_contract_people import ARCHIVES, _EmptyDB, synthetic_archive


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import main

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())

    def global_data(*args, **kwargs):
        pytest.fail("A visitor view consulted cross-archive landing data")

    monkeypatch.setattr(main, "_get_featured_photos", global_data)
    monkeypatch.setattr(main, "_compute_landing_stats", global_data)
    monkeypatch.setattr(main, "_get_birth_year", lambda *a, **k: (None, None, None))
    return client


def test_directory_links_without_archive_media_or_totals(visitor):
    response = visitor.get("/")
    assert response.status_code == 200
    assert 'id="archive-directory"' in response.text
    for slug in ("rhodes", "fox-family"):
        assert f'href="/c/{slug}/"' in response.text
    for marker in ("fixture-", "Fixture Alpha", "Fixture Bravo", ">photos</span>", ">people</span>"):
        assert marker not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES[1:])
def test_archive_landing_projects_own_cache_keys(visitor, prefix, own, foreign):
    response = visitor.get(prefix + "/")
    assert response.status_code == 200
    assert 'data-testid="community-landing"' in response.text
    assert f"Archive {own.upper()}" in response.text
    assert f"Archive {foreign.upper()}" not in response.text
    assert f"fixture-{foreign}_only" not in response.text
    assert "hash_shared" not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_about_and_help_use_only_local_evidence(visitor, prefix, own, foreign):
    from app import main

    about = visitor.get(prefix + "/about")
    assert about.status_code == 200
    assert "This archive contains 1 photograph." in about.text
    if prefix == "/c/fox-family":
        assert 'href="/c/fox-family/photos"' in about.text

    # Same synthetic record in both archives, with foreign evidence listed first.
    main.load_registry()._identities["ident-joint"]["state"] = "INBOX"
    help_page = visitor.get(prefix + "/help")
    assert help_page.status_code == 200
    assert f"/identify/unknown-{own}" in help_page.text
    assert f"inbox_joint_{own}.jpg" in help_page.text
    for marker in (f"/identify/unknown-{foreign}", f"inbox_joint_{foreign}", f"{foreign}_only", "hash_shared"):
        assert marker not in help_page.text


def test_admin_section_link_does_not_open_global_workstation(monkeypatch, tmp_path):
    admin = synthetic_archive(monkeypatch, tmp_path, _EmptyDB(), admin=True)
    response = admin.get("/c/fox-family/?section=to_review&current=unknown-a")
    assert response.status_code == 200
    assert 'data-testid="community-landing"' in response.text
    assert "unknown-a" not in response.text
    assert "a_only" not in response.text
    photos = admin.get("/c/fox-family/?section=photos")
    assert photos.is_redirect and photos.headers["location"] == "/c/fox-family/photos"


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("path", ["/timeline", "/api/timeline/more"])
def test_timeline_checks_each_document_and_scrubs_foreign_filters(visitor, monkeypatch, prefix, own, foreign, path):
    from app import main

    docs = [
        {"photo_id": "a_only", "best_year_estimate": 1956},
        {"photo_id": "b_only", "best_year_estimate": 1908},
        {"photo_id": "inbox_shared", "cache_photo_id": "hash_shared", "best_year_estimate": 1934},
        {"photo_id": "hash_shared", "best_year_estimate": 1934},
        {"photo_id": f"{foreign}_only", "cache_photo_id": f"{own}_only", "best_year_estimate": 1881},
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    params = {"context": "off", "offset": "0", "people": f"ident-{own},ident-{foreign},ident-dup"}
    response = visitor.get(prefix + path, params=params)
    assert response.status_code == 200
    assert response.text.count(f"Archive photo fixture-{own}_only.jpg") == 1
    for marker in (f"ident-{foreign}", "ident-dup", f"{foreign}_only", "hash_shared", "1881"):
        assert marker not in response.text
    denied = visitor.get(prefix + path, params={"context": "off", "offset": "0", "person": f"ident-{foreign}"})
    assert denied.status_code == 200
    assert f"ident-{foreign}" not in denied.text
    assert "Archive photo fixture-" not in denied.text


def test_timeline_does_not_retry_a_failed_registry_or_resolve_global_names(visitor, monkeypatch):
    from app import main

    def unavailable():
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(main, "load_photo_registry", unavailable)
    for path in ("/timeline", "/api/timeline/more?offset=0"):
        response = visitor.get(path)
        assert response.status_code == 200
        assert "fixture-" not in response.text
        assert "Fixture Alpha" not in response.text
