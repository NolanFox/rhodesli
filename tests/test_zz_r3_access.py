"""Provide the offline registry as storage for the delegated fourth-round lab."""

import os
from contextlib import contextmanager

import pytest

from tests.acceptance.access_round1 import ALL, GOOD, HX, ONE, POSTS, PREFIX, ROUTES, STORY, read, send, w as _world

__all__ = ["ALL", "GOOD", "HX", "ONE", "POSTS", "PREFIX", "ROUTES", "STORY", "read", "send", "w"]


def _store_registered_photos(db, registry):
    from app.fixture_supabase import FixtureClient, FixtureConfigError

    if not isinstance(db, FixtureClient) or os.environ.get("SUPABASE_URL") or any(
        key.startswith("RAILWAY_") for key in os.environ
    ):
        raise FixtureConfigError("Only a local synthetic fixture may supply registered photos")
    rows = db.store.rows("photos")
    if not rows:
        rows.extend({"photo_id": pid, "path": photo["path"]} for pid, photo in registry._photos.items())


@pytest.fixture
def w(monkeypatch, tmp_path):
    with contextmanager(_world.__wrapped__)(monkeypatch, tmp_path) as world:
        _provide_registry(world.db, monkeypatch)
        yield world


def _provide_registry(db, monkeypatch):
    from app import main

    rpc = db.rpc

    def delegated(name, params):
        if name == "archive_insert_story" and params["p_row"]["photo_id"] is not None:
            _store_registered_photos(db, main.load_photo_registry())
        return rpc(name, params)

    monkeypatch.setattr(db, "rpc", delegated)
    return _world
