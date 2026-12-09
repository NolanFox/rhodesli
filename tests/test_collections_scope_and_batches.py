"""Collections: community scoping and batched photo grids (photo-intel phase 2).

Before: /c/fox-family/collections listed every archive's collections (16), and
/c/<slug>/collection/<other archive's collection> rendered it; a 636-photo
collection put every image and tap target on one mobile page.
"""

from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from app.main import app
from tests.test_collections import _MOCK_PHOTO_INDEX, _patch_collections

FOX = {"id": "fox-1", "slug": "fox-family", "name": "Fox Family Archive"}
RHODES = {"id": "rhodes-1", "slug": "rhodes", "name": "Jewish Community of Rhodes", "is_default": True}


def _community_by_slug(slug):
    return {"fox-family": FOX, "rhodes": RHODES}.get(slug)


def _scope(community):
    if community is None:
        return None
    return {"photo-2"} if community["id"] == "fox-1" else {"photo-1", "photo-3"}


@pytest.fixture
def client():
    return TestClient(app)


def _run(client, path, scope=_scope):
    patches = _patch_collections() + [
        patch("app.supabase_data.get_community_by_slug", side_effect=_community_by_slug),
        patch("app.main._get_community_photo_ids", side_effect=scope),
    ]
    for p in patches:
        p.start()
    try:
        return client.get(path)
    finally:
        for p in reversed(patches):  # reverse order, so stacked patches of one attribute unwind cleanly
            p.stop()


def test_community_collections_index_lists_only_its_collections(client):
    fox = _run(client, "/c/fox-family/collections").text
    rhodes = _run(client, "/c/rhodes/collections").text
    assert "/c/fox-family/collection/betty-miami" in fox
    assert "vida-nyc" not in fox
    assert "/collection/vida-nyc" in rhodes
    assert "betty-miami" not in rhodes


def test_other_archives_collection_is_not_found(client):
    resp = _run(client, "/c/fox-family/collection/vida-nyc")
    assert resp.status_code == 200 and "Collection Not Found" in resp.text
    assert "Collection Not Found" not in _run(client, "/c/rhodes/collection/vida-nyc").text


def test_transient_scope_loss_fails_closed(client):
    with patch("app.supabase_data.get_supabase_client", return_value=object()):
        resp = _run(client, "/c/fox-family/collections", scope=lambda c: None)
    assert resp.status_code == 200
    assert "/collection/vida-nyc" not in resp.text and "/collection/betty-miami" not in resp.text


def test_unscoped_when_scope_unavailable_locally(client):
    """Local dev/tests without Supabase: scope None and no fail-closed (unchanged behavior)."""
    resp = _run(client, "/c/rhodes/collections", scope=lambda c: None)
    assert "/collection/vida-nyc" in resp.text and "/collection/betty-miami" in resp.text


def _big_index(n):
    photos = {
        f"p{i}": {"photo_id": f"p{i}", "path": f"img{i}.jpg", "face_ids": [], "source": "Big", "collection": "Big"}
        for i in range(n)
    }
    return {"schema_version": 1, "photos": photos, "face_to_photo": {}}


def _run_big(client, path, n=100, headers=None):
    import json
    import pathlib

    big = json.dumps(_big_index(n))
    orig = pathlib.Path.read_text

    def read_text(self, **kw):
        return big if "photo_index" in str(self) else orig(self, **kw)

    patches = _patch_collections() + [patch.object(pathlib.Path, "read_text", read_text)]
    for p in patches:
        p.start()
    try:
        return client.get(path, headers=headers or {})
    finally:
        for p in reversed(patches):  # reverse order, so stacked patches of one attribute unwind cleanly
            p.stop()


def test_large_collection_renders_first_batch_with_show_more(client):
    html = _run_big(client, "/collection/big").text
    assert html.count('data-testid="collection-photo"') == 48
    assert 'data-testid="collection-show-more"' in html and "48 of 100 shown" in html
    assert 'href="/collection/big?page=2"' in html  # works without JavaScript


def test_show_more_partial_returns_next_batch_only(client):
    html = _run_big(client, "/collection/big?page=2&partial=1", headers={"HX-Request": "true"}).text
    assert html.count('data-testid="collection-photo"') == 48
    assert "96 of 100 shown" in html
    last = _run_big(client, "/collection/big?page=3&partial=1", headers={"HX-Request": "true"}).text
    assert last.count('data-testid="collection-photo"') == 4
    assert "collection-show-more" not in last


def test_no_js_page_param_shows_cumulative_batches(client):
    html = _run_big(client, "/collection/big?page=3").text
    assert html.count('data-testid="collection-photo"') == 100
    assert "collection-show-more" not in html


def test_small_collection_has_no_show_more(client):
    html = _run(client, "/collection/vida-nyc").text
    assert "collection-show-more" not in html
    assert len(_MOCK_PHOTO_INDEX["photos"]) == 3


def test_helpers_do_not_leak_path_patches(client):
    """Regression: stacked Path.read_text patches stopped in start order leaked the mock
    photo_index into later tests in the same worker."""
    import pathlib

    original = pathlib.Path.read_text
    _run_big(client, "/collection/big")
    _run(client, "/c/fox-family/collections")
    assert pathlib.Path.read_text is original


def test_same_filename_in_two_archives_is_authorized_by_registry_id(client):
    """Audit P1-3: two registry rows sharing a basename (one cache/hash ID) must not let one
    archive see the other's photo; authorization uses the registry key only."""
    import json
    import pathlib

    index = {"schema_version": 1, "face_to_photo": {}, "photos": {
        "fox-row": {"path": "fox/dup.jpg", "face_ids": [], "collection": "Fox Box"},
        "rhodes-row": {"path": "rhodes/dup.jpg", "face_ids": [], "collection": "Rhodes Box"},
    }}
    text = json.dumps(index)
    orig = pathlib.Path.read_text

    def read_text(self, **kw):
        return text if "photo_index" in str(self) else orig(self, **kw)

    patches = _patch_collections() + [
        patch.object(pathlib.Path, "read_text", read_text),
        patch("app.supabase_data.get_community_by_slug", side_effect=_community_by_slug),
        patch("app.main._get_community_photo_ids", side_effect=lambda c: {"fox-row"} if c["id"] == "fox-1" else {"rhodes-row"}),
    ]
    for p in patches:
        p.start()
    try:
        fox = client.get("/c/fox-family/collections").text
        rhodes = client.get("/c/rhodes/collections").text
    finally:
        for p in reversed(patches):
            p.stop()
    assert "fox-box" in fox and "rhodes-box" not in fox
    assert "rhodes-box" in rhodes and "fox-box" not in rhodes


def test_missing_default_community_fails_closed(client):
    """Audit P1-2: configured database + missing community row -> no collections, not all."""
    with patch("app.supabase_data.get_supabase_client", return_value=object()):
        html = _run(client, "/collections", scope=lambda c: None).text
    assert "/collection/vida-nyc" not in html and "/collection/betty-miami" not in html


def test_partial_without_htmx_gets_full_page_and_pages_clamp(client):
    html = _run_big(client, "/collection/big?page=2&partial=1").text  # no HX-Request header
    assert "<title>" in html.lower() and html.count('data-testid="collection-photo"') == 96
    last = _run_big(client, "/collection/big?page=99&partial=1", headers={"HX-Request": "true"}).text
    assert last.count('data-testid="collection-photo"') == 4  # clamped to the final batch (page 3)


def test_registry_membership_excludes_hash_aliases(monkeypatch):
    """Audit verification: authorization must use raw membership, not the alias-expanded set."""
    from app import main

    community = {"id": "c-raw", "slug": "x"}
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox_member": "hash_shared"})
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    import app.supabase_data as sd

    monkeypatch.setattr(sd, "get_supabase_client", lambda: object())
    monkeypatch.setattr(sd, "load_photos_for_community", lambda cid: ["inbox_member"])
    main._community_photo_ids_cache.pop("c-raw", None)
    expanded = main._get_community_photo_ids(community)
    assert "hash_shared" in expanded  # display matching still gets aliases
    assert main._get_community_registry_photo_ids(community) == {"inbox_member"}
