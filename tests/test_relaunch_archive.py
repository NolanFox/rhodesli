"""Archive controls and catalog behavior exercised with synthetic records."""
import json

from bs4 import BeautifulSoup
import pytest

from app import main
from app.archive_access import community_is_public


@pytest.mark.parametrize("config", [{"privacy": "private"}, {"is_personal": True}, {"is_public": False}, "unknown"])
def test_nested_visibility_is_respected(client, monkeypatch, config):
    community = {"slug": "sample", "id": "sample", "is_public": True, "config": config}
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: community)
    assert not community_is_public(community)
    assert client.get("/c/sample/photos").status_code == 404


@pytest.mark.parametrize("path", [
    "/api/compare/upload", "/api/compare/upload-multiple", "/api/compare/pair/upload",
    "/api/facecompare/upload", "/api/estimate/upload", "/api/upload/stream", "/api/photo/example/back-image",
])
def test_secondary_ingest_respects_pause_and_hosted_intake(client, admin_user, auth_enabled, monkeypatch, tmp_path, path):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "true")
    assert client.post(path).status_code == 503
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "false")
    assert client.post(path).status_code == 409
    assert list(tmp_path.iterdir()) == []


def test_gallery_scopes_filters_and_removes_active_tag(client, monkeypatch):
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: {"slug": "sample", "id": "sample"})
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda c: {"inbox-one"})
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox-one": "one"})
    monkeypatch.setattr(main, "_photo_cache", {
        "one": {"filename": "one.jpg", "faces": []},
        "two": {"filename": "two.jpg", "faces": []},
    })
    monkeypatch.setattr(main, "_load_search_index", lambda: [
        {"photo_id": "inbox-one", "cache_photo_id": "one", "controlled_tags": ["studio"], "estimated_decade": 1920},
        {"photo_id": "two", "controlled_tags": ["studio", "elsewhere"], "estimated_decade": 1940},
    ])
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    page = BeautifulSoup(client.get("/c/sample/photos?tag=studio&media_filter=front_only").text, "html.parser")
    assert page.select_one('form:has([name="search_q"])')["action"] == "/c/sample/photos"
    assert page.select_one('[name="media_filter"] option[selected]')["value"] == "front_only"
    tag, = page.select('[data-testid="tag-pill"]')
    assert tag.text == "studio (1)" and "tag=" not in tag["href"]
    assert [a.text for a in page.select('[data-testid="decade-pill"]')] == ["1920s (1)"]
    grid = page.select_one("#photo-grid")
    assert json.loads(grid["data-ordered-photo-paths"]) == ["/c/sample/photo/one"]
    assert [a["href"] for a in grid.select("a")] == ["/c/sample/photo/one"]


def test_gallery_counts_only_active_anchors():
    from app.browse_routes import _confirmed_photo_anchors
    from types import SimpleNamespace

    records = [
        {"state": "CONFIRMED", "anchor_ids": ["a", {"face_id": "b"}], "candidate_ids": ["c"]},
        {"state": "CONFIRMED", "merged_into": "x", "anchor_ids": ["d"]},
        {"state": "PROPOSED", "anchor_ids": ["e"]},
    ]
    assert _confirmed_photo_anchors(SimpleNamespace(list_identities=lambda: records)) == {"a", "b"}


def test_archive_directory_and_collection_share_only_scoped_anchors(client, monkeypatch):
    from core.photo_registry import PhotoRegistry
    from core.registry import IdentityRegistry

    photos = PhotoRegistry()
    for pid, name, faces in [
        ("other", "outside.jpg", ["anchor-outside"]),
        ("inbox-this", "inside.jpg", ["anchor-one", "anchor-two", "candidate-only"]),
    ]:
        for fid in faces:
            photos.register_face(pid, name, fid, collection="School album")
    registry = IdentityRegistry()
    for pid, name, anchors, candidates in [
        ("person-one", "Known reader", ["anchor-one", "anchor-two"], []),
        ("person-two", "Outside reader", ["anchor-outside"], ["candidate-only"]),
    ]:
        registry._identities[pid] = {
            "identity_id": pid, "name": name, "state": "CONFIRMED",
            "anchor_ids": anchors, "candidate_ids": candidates,
        }
    community = {"slug": "sample", "id": "sample"}
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: community)
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: photos)
    monkeypatch.setattr(main, "_get_community_identity_ids", lambda c: {"person-one", "person-two"})
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda c: {"hashed-this"})
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox-this": "hashed-this"})
    monkeypatch.setattr(main, "get_crop_files", lambda: {})
    for url in ("/collections", "/collection/school-album", "/people"):
        response = client.get("/c/sample" + url)
        assert response.status_code == 200
        assert "outside.jpg" not in response.text and "Outside reader" not in response.text
        assert "person-two" not in response.text
        dom = BeautifulSoup(response.text, "html.parser")
        if url.startswith("/collection"):
            assert "inside.jpg" in response.text
        if url == "/collection/school-album":
            assert "inside.jpg" in dom.select_one('meta[property="og:image"]')["content"]
            assert dom.select_one('[data-testid="collection-photo"]')["href"] == "/c/sample/photo/inbox-this"
            assert "2 named, 1 unknown" in dom.get_text()
        if url == "/people":
            person = dom.select_one('a[href="/c/sample/person/person-one"]')
            assert "1 photo" in person.get_text()

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda c: None)
    for url in ("/c/sample/people", "/c/sample/collections", "/c/sample/collection/school-album"):
        response = client.get(url)
        assert "Known reader" not in response.text and "inside.jpg" not in response.text


def test_gallery_with_unconfigured_hosted_auth_keeps_upload_provenance_private(client, monkeypatch):
    from app import browse_routes

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: {"slug": "sample", "id": "sample"})
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda community: set())
    roles = []
    original = browse_routes._build_photo_cards
    def record_role(photos, **kwargs):
        roles.append(kwargs["is_admin"])
        return original(photos, **kwargs)
    monkeypatch.setattr(browse_routes, "_build_photo_cards", record_role)
    assert client.get("/c/sample/photos").status_code == 200
    assert roles and not any(roles)
