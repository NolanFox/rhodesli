"""Archive controls and catalog behavior exercised with synthetic records."""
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
    monkeypatch.setattr(main, "_photo_cache", {"one": {"filename": "one.jpg", "faces": []}})
    monkeypatch.setattr(main, "_load_search_index", lambda: [
        {"photo_id": "inbox-one", "cache_photo_id": "one", "controlled_tags": ["studio"], "estimated_decade": 1920},
        {"photo_id": "two", "controlled_tags": ["elsewhere"], "estimated_decade": 1940},
    ])
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    page = BeautifulSoup(client.get("/c/sample/photos?tag=studio&media_filter=front_only").text, "html.parser")
    assert page.select_one('form:has([name="search_q"])')["action"] == "/c/sample/photos"
    assert page.select_one('[name="media_filter"] option[selected]')["value"] == "front_only"
    tag, = page.select('[data-testid="tag-pill"]')
    assert tag.text == "studio (1)" and "tag=" not in tag["href"]
    assert [a.text for a in page.select('[data-testid="decade-pill"]')] == ["1920s (1)"]


def test_gallery_counts_only_active_anchors():
    from app.browse_routes import _confirmed_photo_anchors
    from types import SimpleNamespace

    records = [
        {"state": "CONFIRMED", "anchor_ids": ["a", {"face_id": "b"}], "candidate_ids": ["c"]},
        {"state": "CONFIRMED", "merged_into": "x", "anchor_ids": ["d"]},
        {"state": "PROPOSED", "anchor_ids": ["e"]},
    ]
    assert _confirmed_photo_anchors(SimpleNamespace(list_identities=lambda: records)) == {"a", "b"}
