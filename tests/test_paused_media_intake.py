"""Origin-level pause works on both archive URL forms without consuming a request body."""

import asyncio

from unittest.mock import AsyncMock

import pytest
from starlette.testclient import TestClient

from app.paused_intake import CUSTODY_ACTIONS, IMAGE_SUBMISSIONS, PausedIntakeMiddleware


@pytest.mark.parametrize("path", sorted(IMAGE_SUBMISSIONS | {"/api/photo/fixture/back-image"}))
def test_pause_precedes_body_and_handler(monkeypatch, path):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.delenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", raising=False)
    app, receive, send = AsyncMock(), AsyncMock(), AsyncMock()
    asyncio.run(PausedIntakeMiddleware(app)({"type": "http", "path": path + "/", "method": "POST"}, receive, send))
    assert send.await_args_list[0].args[0]["status"] == 503
    receive.assert_not_called()
    app.assert_not_called()


def test_pause_preserves_browsing_and_explicit_local_or_open_state(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "true")
    app = AsyncMock()
    middleware = PausedIntakeMiddleware(app)
    for method, path in [("GET", "/photos"), ("GET", "/api/photo/fixture/back-image"), ("POST", "/login")]:
        asyncio.run(middleware({"type": "http", "path": path, "method": method}, AsyncMock(), AsyncMock()))
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "false")
    asyncio.run(middleware({"type": "http", "path": "/upload", "method": "POST"}, AsyncMock(), AsyncMock()))
    assert app.await_count == 4


def test_real_app_community_prefix_and_read_route(monkeypatch):
    from app.main import app

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "true")
    with TestClient(app) as client:
        assert client.post("/api/compare/upload").status_code == 503
        assert client.post("/c/rhodes/api/compare/upload").status_code == 503
        assert client.get("/photos").status_code == 200

@pytest.mark.parametrize("path", sorted(CUSTODY_ACTIONS | {
    "/admin/pending/synthetic-only/approve", "/admin/pending/synthetic-only/reject",
    "/admin/pending/synthetic-only/mark-processed",
}))
def test_existing_custody_hold_precedes_handlers_and_body(monkeypatch, path):
    monkeypatch.setenv("STORAGE_DIR", "/synthetic-volume")
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "true")
    handler, read_body, send = AsyncMock(), AsyncMock(), AsyncMock()
    asyncio.run(PausedIntakeMiddleware(handler)({"type": "http", "path": path, "method": "POST"}, read_body, send))
    assert send.await_args_list[0].args[0]["status"] == 409
    read_body.assert_not_called()
    handler.assert_not_called()
