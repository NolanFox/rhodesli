"""Unscoped archive access requires a clean local JSON configuration."""

import os
from types import SimpleNamespace

import pytest


SETTINGS = (
    "DATABASE_URL",
    "RHODESLI_FIXTURE_DIR",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "RAILWAY_ENVIRONMENT",
    "RAILWAY_SERVICE_NAME",
)


@pytest.fixture
def local_json(monkeypatch):
    from app import auth, main, supabase_data

    for key in tuple(os.environ):
        if key in SETTINGS or key.startswith("RAILWAY_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("DATA_SOURCE", "json")
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(auth, "SUPABASE_URL", "")
    monkeypatch.setattr(auth, "SUPABASE_ANON_KEY", "")
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)


@pytest.mark.parametrize("key", SETTINGS)
@pytest.mark.parametrize("value", ["", "configured"])
def test_partial_configuration_requires_membership(local_json, monkeypatch, key, value):
    from app import archive_scope, main

    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: None)

    def mode():
        request = SimpleNamespace(state=SimpleNamespace(community={"slug": "sample"}))
        return archive_scope.scope_for(request).mode

    assert mode() == "open"
    monkeypatch.setenv(key, value)
    assert mode() == "deny"


@pytest.mark.parametrize(
    "url,key", [("https://example.invalid", ""), ("", "configured"), ("https://example.invalid", "configured")]
)
def test_imported_auth_settings_survive_environment_cleanup(local_json, monkeypatch, tmp_path, url, key):
    from app import auth, main, supabase_data
    from tests.test_archive_contract_people import _EmptyDB, synthetic_archive

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda _: None)
    path = "/api/photo/b_only"
    assert client.get(path).status_code == 200
    monkeypatch.setattr(auth, "SUPABASE_URL", url)
    monkeypatch.setattr(auth, "SUPABASE_ANON_KEY", key)
    response = client.get(path)
    assert response.status_code == 404 and "b_only" not in response.text


def test_only_an_absent_client_permits_local_mode(local_json, monkeypatch):
    from app import archive_scope, supabase_data

    def unavailable():
        raise RuntimeError("Client unavailable")

    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: {})
    assert archive_scope.database_required()
    monkeypatch.setattr(supabase_data, "get_supabase_client", unavailable)
    assert archive_scope.database_required()


def test_client_alone_excludes_legacy_drafts_from_visitor_preview(local_json, monkeypatch, tmp_path):
    from app import auth, event_routes, main
    from tests.test_archive_contract_events import _EventDB, _event
    from tests.test_archive_contract_people import synthetic_archive

    db = _EventDB()
    db.rows["life_events"] = [_event("draft", "Draft marker"), _event("linked", "Linked marker")]
    db.rows["event_photos"] = [dict(event_id="linked", photo_id="a_only")]
    # Restore the real configuration check after the synthetic client enables auth.
    auth_enabled = auth.is_auth_enabled
    client = synthetic_archive(monkeypatch, tmp_path, db)
    for module in (auth, event_routes, main):
        monkeypatch.setattr(module, "is_auth_enabled", auth_enabled)
    assert not auth_enabled()

    page = client.get("/events")
    assert page.status_code == 200 and "Linked marker" in page.text
    assert "Draft marker" not in page.text and 'data-testid="event-form"' not in page.text
    assert client.get("/events/draft").status_code == 404
    assert "Linked marker" in client.get("/events/linked").text
