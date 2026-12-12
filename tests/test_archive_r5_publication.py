"""Local review of archive-specific read retirement and publication framing."""

import asyncio
from types import SimpleNamespace

import pytest

from app import archive_scope
from app.archive_gate import ArchivePublication


@pytest.mark.parametrize("evict", [False, True])
def test_visibility_epoch_survives_reopen_without_affecting_a_neighbor(evict, monkeypatch):
    monkeypatch.setattr(archive_scope, "_visibility", {})
    monkeypatch.setattr(archive_scope, "_visibility_epochs", {})
    monkeypatch.setattr(archive_scope, "_last_visibility", {})
    first = dict(id="a", slug="one", privacy="public")
    second = dict(id="b", slug="two", privacy="public")
    for row in (first, second):
        archive_scope.observe_visibility(row["slug"], row)
    a, b = map(archive_scope.revision, (first, second))
    if evict:
        archive_scope._visibility.clear()
    archive_scope.observe_visibility("one", {**first, "privacy": "private"})
    archive_scope.observe_visibility("one", first)
    assert archive_scope.revision(first) != a
    assert archive_scope.revision(second) == b


@pytest.mark.parametrize("authorized", [False, True])
def test_publication_verifies_before_first_nonempty_chunk(monkeypatch, authorized):
    state = SimpleNamespace(headers_sent=False)
    frames = []

    async def application(scope, receive, send):
        scope["state"]["archive_publication"] = (object(), "/photos")
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
        state.headers_sent = True
        for chunk in (b"", b"a", b"b"):
            await send({"type": "http.response.body", "body": chunk, "more_body": chunk != b"b"})

    async def output(event):
        frames.append(event)

    def decide(*_):
        assert state.headers_sent
        return authorized

    monkeypatch.setattr(archive_scope, "still_authorized", decide)
    asyncio.run(ArchivePublication(application)({"type": "http", "state": {}, "method": "GET"}, None, output))
    assert frames[0]["headers"] == []
    assert not frames[-1]["more_body"]
    assert b"".join(event.get("body", b"") for event in frames) == (b"ab" if authorized else b"")
