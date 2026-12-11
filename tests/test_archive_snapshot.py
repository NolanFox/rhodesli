"""Scope changes between membership resolution and cache reads must fail closed."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize(
    "path, method, module",
    [
        ("/tools/search", "post", "tools_routes"),
        ("/person/local", "get", "person_routes"),
    ],
)
def test_missing_membership_never_reaches_legacy_panel(client, monkeypatch, path, method, module):
    blocked = Mock(side_effect=AssertionError("entered legacy handler without a scope"))
    monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: object())
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda _: None)
    monkeypatch.setattr(f"app.{module}.get_supabase_client", blocked)
    assert getattr(client, method)(path).status_code == 404
    blocked.assert_not_called()


def test_membership_change_during_snapshot_retries(monkeypatch):
    from app import archive_scope, main
    from core.photo_registry import PhotoRegistry

    registry = PhotoRegistry()
    registry.register_photo("a", "a.jpg")
    monkeypatch.setattr(main, "_photo_cache", {"a": {"filename": "a.jpg"}})
    monkeypatch.setattr(main, "_photo_alias_build_failed", False)
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "_photo_id_aliases", {})
    monkeypatch.setattr(main, "load_photo_registry", lambda: registry)
    calls = []

    def membership(_):
        calls.append(True)
        if len(calls) == 1:
            archive_scope.invalidate()
            return {"a"}
        return set()

    monkeypatch.setattr(main, "_get_community_registry_photo_ids", membership)
    request = SimpleNamespace(state=SimpleNamespace(community={"id": "r"}))
    assert not archive_scope.scope_for(request).photo("a")
    assert len(calls) == 2


def test_clearing_expansion_cache_does_not_turn_alias_into_owner(monkeypatch):
    from app import main

    result = main._DisplayPhotoIds({"inbox_a"})
    result.add("collision")
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda c: result)
    monkeypatch.setattr(main, "_community_registry_ids_cache", {})
    assert main._get_community_registry_photo_ids({"id": "test"}) == {"inbox_a"}


@pytest.mark.parametrize("configuration", ["client", "SUPABASE_URL", "RHODESLI_FIXTURE_DIR"])
def test_configured_default_cannot_open_local_mode(monkeypatch, tmp_path, configuration):
    from tests.test_archive_contract_people import _EmptyDB, synthetic_archive

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB(), admin=True)
    if configuration != "client":
        monkeypatch.setenv(configuration, str(tmp_path))
        monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: None)
    panel = Mock(side_effect=AssertionError("foreign detail reached panel"))
    monkeypatch.setattr("app.person_routes.get_supabase_client", panel)
    assert client.get("/c/rhodes/person/ident-b").status_code == 404
    assert client.get("/c/fox-family/person/ident-a").status_code == 404
    monkeypatch.setattr("app.main._get_community_photo_ids", lambda _: None)
    assert client.get("/c/rhodes/person/ident-b").status_code == 404
    panel.assert_not_called()


@pytest.mark.parametrize("prefix,own,foreign", [("", "a", "b"), ("/c/rhodes", "a", "b"), ("/c/fox-family", "b", "a")])
def test_archive_search_only_returns_own_evidence(monkeypatch, tmp_path, prefix, own, foreign):
    from app import main
    from tests.test_archive_contract_people import _EmptyDB, synthetic_archive

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    legacy = Mock(side_effect=AssertionError("touched the global executor"))
    monkeypatch.setattr("app.tools_routes.get_supabase_client", legacy)
    monkeypatch.setattr(main, "_load_date_labels", lambda: {p: {"best_year_estimate": 1944} for p in main._photo_cache})
    monkeypatch.setattr("app.rate_limit.check_rate_limit", lambda *a, **kw: True)
    url = prefix + "/tools/search"
    dest = prefix if own == "b" else ""
    assert f'hx-post="{dest}/tools/search"' in client.get(url).text
    result = client.post(url, data={"q": "Find Fixture"})
    assert result.status_code == 200
    assert f'href="{dest}/person/ident-{own}"' in result.text
    assert f"/person/ident-{foreign}" not in result.text
    assert "Fixture Collision" not in result.text
    assert "2 faces" not in result.text
    photos = client.post(url, data={"q": "Photos from the 1940s"})
    assert f'href="{dest}/photo/{own}_only"' in photos.text
    assert f"{foreign}_only" not in photos.text
    assert "hash_shared" not in photos.text
    legacy.assert_not_called()


def test_membership_loader_repeated_page_stops_without_publishing(monkeypatch):
    """The second page is a duplicate. A third call must never be required."""
    from unittest.mock import MagicMock
    from app import supabase_data

    db = MagicMock()
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: db)
    page = MagicMock(data=[{"photo_id": "a"}])
    query = db.table.return_value.select.return_value.eq.return_value.order.return_value
    execute = query.range.return_value.execute
    execute.side_effect = [page, page, AssertionError("unbounded membership read")]
    assert supabase_data.load_photos_for_community("archive") is None
    assert execute.call_count == 2
