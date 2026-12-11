"""Community membership governs the photos and filters on the timeline."""

from unittest.mock import Mock, patch

import pytest
from starlette.testclient import TestClient

from core.photo_registry import PhotoRegistry


COMMUNITIES = {
    "rhodes": {"id": "rhodes-id", "slug": "rhodes", "name": "Rhodes"},
    "fox-family": {"id": "fox-id", "slug": "fox-family", "name": "Fox Family"},
}
RHODES_PHOTO = "rhodes-photo"
FOX_PHOTO = "fox-cache-photo"
FOX_REGISTRY_PHOTO = "inbox_fox-photo"


@pytest.fixture
def timeline_data(monkeypatch):
    from app import event_routes, main

    photo_cache = {
        RHODES_PHOTO: {"filename": "rhodes-timeline.jpg", "collection": "Rhodes Album"},
        FOX_PHOTO: {"filename": "fox-timeline.jpg", "collection": "Fox Album"},
    }
    search_docs = [
        {"photo_id": RHODES_PHOTO, "best_year_estimate": 1925},
        {"photo_id": FOX_REGISTRY_PHOTO, "cache_photo_id": FOX_PHOTO, "best_year_estimate": 1985},
    ]
    photo_registry = PhotoRegistry()
    photo_registry.register_face(RHODES_PHOTO, "rhodes-timeline.jpg", "rhodes-face")
    photo_registry.register_face(FOX_REGISTRY_PHOTO, "fox-timeline.jpg", "fox-face")
    registry = Mock()
    registry.list_identities.return_value = [
        {"identity_id": "rhodes-person", "name": "Rhodes Person", "anchor_ids": ["rhodes-face"]},
        {"identity_id": "fox-person", "name": "Fox Person", "anchor_ids": ["fox-face"]},
        {"identity_id": "shared-person", "name": "Shared Person", "anchor_ids": ["rhodes-face", "fox-face"]},
    ]

    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", photo_cache)
    monkeypatch.setattr(main, "_photo_id_aliases", {FOX_REGISTRY_PHOTO: FOX_PHOTO})
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: photo_registry)
    monkeypatch.setattr(main, "get_crop_files", lambda: set())
    monkeypatch.setattr(main, "_load_search_index", lambda: search_docs)
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "_load_context_events", lambda: [{"year": 1944, "title": "Historical event"}])
    monkeypatch.setattr(event_routes, "list_events", lambda: [])
    return search_docs, photo_cache


@pytest.mark.parametrize(
    ("slug", "membership_id", "visible", "hidden"),
    [
        (
            "rhodes",
            RHODES_PHOTO,
            ("rhodes-timeline.jpg", "Rhodes Person", "1920s", "Rhodes Album"),
            ("fox-timeline.jpg", "Fox Person", "1980s", "Fox Album"),
        ),
        (
            "fox-family",
            FOX_REGISTRY_PHOTO,
            ("fox-timeline.jpg", "Fox Person", "1980s", "Fox Album"),
            ("rhodes-timeline.jpg", "Rhodes Person", "1920s", "Rhodes Album"),
        ),
    ],
)
def test_community_timeline_shows_only_member_photos(client, timeline_data, slug, membership_id, visible, hidden):
    with (
        patch("app.supabase_data.get_community_by_slug", side_effect=COMMUNITIES.get),
        patch("app.main._get_community_photo_ids", return_value={membership_id}) as get_scope,
    ):
        response = client.get(f"/c/{slug}/timeline?context=off")

    assert response.status_code == 200
    assert response.text.count('data-testid="timeline-photo-card"') == 1
    assert "1 photo · 0 historical events" in response.text
    assert "1 photos" not in response.text
    assert "Shared Person (1 photo)" in response.text
    filename, person, decade, collection = visible
    assert f"Archive photo {filename}" in response.text
    assert f"{person} (1 photo)" in response.text
    assert decade in response.text
    assert collection in response.text
    for excluded in hidden:
        assert excluded not in response.text
    get_scope.assert_called_with(COMMUNITIES[slug])


def test_root_timeline_fails_closed_when_default_community_is_missing(client, timeline_data):
    """Audit P1-2: a configured database whose default community row is missing (or whose
    client failed) must not render every archive's photos at the root."""
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=None),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=object()),
    ):
        response = client.get("/timeline", params={"context": "off"})
        bare = client.get("/api/timeline/more?offset=0", headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert "timeline-photo-card" not in response.text
    assert "Archive photo" not in bare.text


def test_bare_lazy_endpoint_is_scoped_to_the_default_archive(client, timeline_data):
    """Audit P1-1: the middleware skips bare /api/ paths; the fragment must still resolve the
    default (Rhodes) community and never return the Fox photo."""
    def by_slug(slug):
        return COMMUNITIES.get(slug)

    def scope(community):
        return {RHODES_PHOTO} if community and community["id"] == "rhodes-id" else {FOX_REGISTRY_PHOTO}

    with (
        patch("app.supabase_data.get_community_by_slug", side_effect=by_slug),
        patch("app.main._get_community_photo_ids", side_effect=scope),
    ):
        page = client.get("/timeline", params={"context": "off"})
        bare = client.get("/api/timeline/more?offset=0&context=off", headers={"HX-Request": "true"})
    assert "fox-timeline.jpg" not in bare.text
    assert "fox-timeline.jpg" not in page.text
    assert 'hx-get="/api/timeline/more' not in page.text  # sentinel always carries /c/{slug}


@pytest.mark.parametrize(
    ("path", "community", "supabase_client"),
    [
        ("/c/fox-family/timeline", COMMUNITIES["fox-family"], None),
    ],
    ids=["local-without-supabase"],
)
def test_timeline_without_scope_keeps_all_photos(client, timeline_data, path, community, supabase_client):
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=community),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=supabase_client),
    ):
        response = client.get(path, params={"context": "off"})

    assert response.status_code == 200
    assert response.text.count('data-testid="timeline-photo-card"') == 2
    assert "2 photos · 0 historical events" in response.text
    assert "Archive photo rhodes-timeline.jpg" in response.text
    assert "Archive photo fox-timeline.jpg" in response.text


def test_failed_community_scope_renders_empty_timeline(client, timeline_data):
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=COMMUNITIES["fox-family"]),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=object()),
        patch("app.event_routes.list_events", return_value=[{"event_year": 1955, "title": "Life event"}]),
    ):
        response = client.get("/c/fox-family/timeline")

    assert response.status_code == 200
    assert "No photos or events match your filters." in response.text
    assert "0 photos · 0 historical events" in response.text
    assert "timeline-photo-card" not in response.text
    assert "decade-marker" not in response.text
    assert "Shared Person" not in response.text
    assert "timeline-lazy-sentinel" not in response.text


def test_scoped_timeline_lazy_loads_remaining_decades_within_the_community(client, timeline_data):
    """Scoped timelines keep lazy loading; /api/timeline/more is scoped the same way."""
    import re

    search_docs, photo_cache = timeline_data
    earlier_photos = {f"early-{index}" for index in range(20)}
    for photo_id in sorted(earlier_photos):
        search_docs.append({"photo_id": photo_id, "best_year_estimate": 1975})
        photo_cache[photo_id] = {"filename": f"{photo_id}.jpg", "collection": "Fox Album"}
    patches = (
        patch("app.supabase_data.get_community_by_slug", return_value=COMMUNITIES["fox-family"]),
        patch("app.main._get_community_photo_ids", return_value=earlier_photos | {FOX_REGISTRY_PHOTO}),
    )
    with patches[0], patches[1]:
        page = client.get("/c/fox-family/timeline?context=off")
        assert page.status_code == 200
        assert "timeline-lazy-sentinel" in page.text
        assert "Archive photo rhodes-timeline.jpg" not in page.text
        more_url = re.search(r'hx-get="(/c/fox-family/api/timeline/more\?[^"]+)"', page.text).group(1).replace("&amp;", "&")
        more = client.get(more_url, headers={"HX-Request": "true"})

    assert more.status_code == 200
    # lazily loaded cards use different markup, so count the photo alt text on both
    shown = page.text.count("Archive photo ") + more.text.count("Archive photo ")
    assert shown == 21
    assert "Archive photo fox-timeline.jpg" in more.text
    assert "rhodes-timeline.jpg" not in more.text


def test_lazy_endpoint_fails_closed_on_scope_loss(client, timeline_data):
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=COMMUNITIES["fox-family"]),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=object()),
    ):
        more = client.get("/c/fox-family/api/timeline/more?offset=0", headers={"HX-Request": "true"})
    assert more.status_code == 200
    assert "Archive photo" not in more.text
