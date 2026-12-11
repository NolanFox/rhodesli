"""The app can request a guarded operation. Only the local transport is exercised here."""

from unittest.mock import Mock

import pytest
from starlette.requests import Request

from app import main
from app.archive_gate import _same_origin
from app.fixture_supabase import FixtureClient
from tests.test_archive_stories import stories
from tests.test_archive_read_receipts import inbox, ONE
from tests.test_archive_account import _notice, account


def test_strict_session_cookie_is_configured():
    assert any(str(layer.kwargs.get("same_site", "")).casefold() == "strict"
               for layer in main.app.user_middleware if "Session" in layer.cls.__name__)


@pytest.mark.parametrize("headers,ok", [
    ([], True),
    ([("origin", "null")], False),
    ([("origin", "https://example.test:443")], True),
    ([("origin", "http://example.test")], False),
    ([("referer", "https://example.test/path?anything=1")], True),
    ([("referer", "http://example.test/path")], False),
    ([("origin", "https://example.test:444")], False),
    ([("origin", "https://example.test")] * 2, False),
])
def test_origin_policy(headers, ok):
    raw = [(k.encode(), v.encode()) for k, v in [("host", "example.test"), *headers]]
    assert _same_origin(Request({"type": "http", "scheme": "https", "headers": raw, "path": "/"})) is ok


@pytest.mark.parametrize("operation", ["story", "receipt"])
def test_missing_operation_cannot_fall_back_to_an_unguarded_write(operation, request, monkeypatch):
    fixture = request.getfixturevalue("stories" if operation == "story" else "inbox")
    missing = Mock(side_effect=NotImplementedError("RPC unavailable"))
    monkeypatch.setattr(FixtureClient, "rpc", missing)
    if operation == "story":
        response = fixture.client.post("/api/person/ident-a/comment", data={"text": "A memory"})
        assert not fixture.rows
    else:
        fixture.rows.append(_notice("focus", photo_id="a_only"))
        response = fixture.client.post(ONE)
        assert not fixture.writes and not fixture.rows[0]["is_read"]
    assert response.status_code == 503
    assert missing.call_count == 1
    name, parameters = missing.call_args.args
    assert name == ("archive_insert_story" if operation == "story" else "archive_mark_read")
    assert parameters["p_archive"] and "a_only" in parameters["p_members"]


def test_one_statement_per_guarded_call():
    from pathlib import Path

    proposal = next((Path(__file__).parents[1] / "docs/experiments").rglob("archive_writes.sql")).read_text()
    for name in ("archive_insert_story", "archive_mark_read"):
        assert "CREATE FUNCTION public." + name in proposal
        assert "REVOKE" in proposal
    assert proposal.count("AND p_members") >= 2


def test_connected_generic_story_and_duplicate_id(stories, monkeypatch):
    from app import engagement_routes
    from uuid import UUID

    identifier = UUID("d1192b61-295c-407a-bf3e-8044d0d70901")
    monkeypatch.setattr(engagement_routes, "uuid", Mock(uuid4=lambda: identifier))
    fields = dict(target_type="identity", target_id="ident-a", annotation_type="story", value="Visitor memory")
    for status in (200, 404):
        response = stories.client.post("/api/annotations/guest-submit", data=fields)
        assert response.status_code == status
        assert len(stories.rows) == 1
        story = stories.rows[0]["data"]
        assert story["author"] == "Anonymous" and story["annotation_id"] == str(identifier)
        assert story["status"] == "pending_unverified" and story["submitted_by"] == "anonymous"
