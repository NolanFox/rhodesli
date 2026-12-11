"""Offline HTTP checks for liveness and platform diagnostics."""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest


AUTH = {"Authorization": "Bearer synthetic-sync"}


@pytest.fixture
def platform_client(client, monkeypatch, tmp_path):
    from app import main, supabase_data

    monkeypatch.setattr(main, "SYNC_API_TOKEN", "synthetic-sync")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "load_registry", Mock(side_effect=AssertionError("unexpected registry read")))
    monkeypatch.setattr(main, "_ping_supabase", Mock(return_value="skipped"))
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: {"slug": slug})
    return client


def test_railway_health_skips_archive_on_cold_start(platform_client, monkeypatch):
    from app import main, page_routes, supabase_data

    monkeypatch.setattr(main, "SYNC_API_TOKEN", "")
    main._ping_supabase.return_value = "not_configured"
    lookup = Mock(side_effect=AssertionError("community lookup during cold start"))
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lookup)
    diagnostics = Mock(side_effect=AssertionError("archive diagnostics during cold start"))
    monkeypatch.setattr(page_routes, "health", diagnostics)

    response = platform_client.get("/health", follow_redirects=False)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "supabase": "not_configured", "identities": None, "photos": None}
    lookup.assert_not_called()
    diagnostics.assert_not_called()
    main.load_registry.assert_not_called()


def test_production_smoke_health_has_status_ok_even_when_probe_skipped(platform_client):
    from scripts.production_smoke_test import check_contains

    response = platform_client.get("/health")
    assert response.status_code == 200
    assert check_contains(response.text, "status", "ok") == []
    assert response.json()["status"] == "ok"
    assert response.json()["supabase"] == "skipped"


@pytest.mark.parametrize(
    "signal,expected", [("ok", True), ("skipped", None), ("error:402", False), ("not_configured", False)]
)
def test_anonymous_monitor_receives_backend_signal(platform_client, signal, expected):
    from app import main
    from scripts.supabase_monitor import check_health_endpoint

    main._ping_supabase.return_value = signal
    report = check_health_endpoint("/health", platform_client)
    assert report["http_status"] == 200
    assert report["supabase"] == signal
    assert report["ok"] is expected
    main._ping_supabase.assert_called_once_with()
    main.load_registry.assert_not_called()


@pytest.mark.parametrize("failure", [TimeoutError("transport detail"), "error:transport detail"])
def test_degraded_health_remains_live_without_disclosing_probe_errors(platform_client, failure):
    from app import main

    main._ping_supabase.side_effect = [failure]
    response = platform_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "supabase": "error:unavailable", "identities": None, "photos": None}
    main._ping_supabase.assert_called_once_with()
    main.load_registry.assert_not_called()


def test_liveness_skips_diagnostics_even_with_a_token_inside_an_archive(platform_client, monkeypatch):
    from app import main, page_routes

    diagnostics = Mock(return_value={"status": "ok", "identities": 7, "photos": 4})
    monkeypatch.setattr(page_routes, "health", diagnostics)
    for method, path, headers in [
        ("GET", "/health", {}),
        ("GET", "/health", {"Authorization": "Bearer wrong"}),
        ("GET", "/c/rhodes/health", {}),
        ("GET", "/c/rhodes/health", AUTH),
        ("POST", "/health", {}),
        ("POST", "/health", AUTH),
    ]:
        response = platform_client.request(method, path, headers=headers)
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "supabase": "skipped", "identities": None, "photos": None}
    diagnostics.assert_not_called()

    response = platform_client.get("/health", headers=AUTH)
    assert response.status_code == 200 and response.json() == diagnostics.return_value
    assert "no-store" in response.headers["cache-control"]
    monkeypatch.setattr(main, "SYNC_API_TOKEN", "")
    assert platform_client.get("/health", headers=AUTH).json()["identities"] is None
    diagnostics.assert_called_once_with()


def test_status_rejects_missing_wrong_and_ambiguous_authorization_before_reading(platform_client, monkeypatch):
    from app import main

    path = "/api/sync/status"
    for headers in [
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer Bearer synthetic-sync"},
        [("Authorization", AUTH["Authorization"]), ("Authorization", "Bearer wrong")],
    ]:
        response = platform_client.get(path, headers=headers)
        assert response.status_code == 401
        assert response.text == "Unauthorized"
    assert platform_client.get("/c/rhodes" + path, headers=AUTH).status_code == 404
    monkeypatch.setattr(main, "SYNC_API_TOKEN", "")
    anonymous = platform_client.get(path)
    assert anonymous.status_code == 503
    assert "identities" not in anonymous.text and "photos" not in anonymous.text
    assert platform_client.get(path, headers=AUTH).status_code == 503
    main.load_registry.assert_not_called()


def test_authorized_sync_status_returns_real_totals(platform_client, monkeypatch, tmp_path):
    from app import main

    registry = Mock()
    registry.list_identities.return_value = [{"state": s} for s in ("CONFIRMED", "CONFIRMED", "PROPOSED", "INBOX")]
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    (tmp_path / "photo_index.json").write_text('{"photos": {"sample": {}}}')
    response = platform_client.get("/api/sync/status", headers=AUTH)
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    data = response.json()
    assert datetime.fromisoformat(data.pop("timestamp")).tzinfo == timezone.utc
    assert data == {"identities": 4, "confirmed": 2, "proposed": 1, "inbox": 1, "photos": 1}
