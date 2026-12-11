"""G1. Compare with the installed router, including inferred methods and the static mount."""

import pytest
from starlette.routing import Mount

CATEGORIES = {"GATED", "SCOPED_LIST", "MEDIA", "ADMIN", "TOKEN", "PUBLIC_NO_ARCHIVE_DATA", "MUTATION", "DENY"}
RESOURCE_KEYS = {
    "photo_id",
    "face_id",
    "identity_id",
    "person_id",
    "person_a",
    "person_b",
    "event_id",
    "source_id",
    "target_id",
    "neighbor_id",
    "id",
    "job_id",
    "result_id",
    "comment_id",
    "proposal_id",
    "ann_id",
    "suggestion_id",
    "notification_id",
    "xref",
    "slug",
}


def test_every_live_route_has_an_explicit_policy():
    from app.main import app
    from app.archive_route_policy import POLICY

    live = {}
    for route in app.routes:
        methods = {"MOUNT"} if isinstance(route, Mount) else set(route.methods) - {"HEAD"}
        for method in methods:
            live[method, route.path] = set(route.param_convertors)
    assert ("MOUNT", "/static") in live
    assert ("POST", "/{fname:path}.{ext:static}") in live
    assert ("DELETE", "/api/events/{event_id}/photos/{photo_id}") in live
    assert set(live) <= set(POLICY)
    for key, params in live.items():
        category = POLICY[key]
        assert category in CATEGORIES, key
        if category == "GATED":
            assert params & RESOURCE_KEYS, key
        method, path = key
        if method == "GET" and path.startswith("/api/") and "photo_id" in params:
            assert category == "GATED", key
        if params & RESOURCE_KEYS:
            assert category != "PUBLIC_NO_ARCHIVE_DATA", key


@pytest.mark.parametrize(
    "method,path,expected",
    [
        ("MOUNT", "/static", "MEDIA"),
        ("GET", "/photos/{filename:path}", "MEDIA"),
        ("GET", "/{fname:path}.{ext:static}", "MEDIA"),
        ("GET", "/api/sync/photo-index", "TOKEN"),
        ("GET", "/person/{person_id}", "GATED"),
        ("GET", "/events/{event_id}", "GATED"),
    ],
)
def test_high_risk_route_classifications(method, path, expected):
    from app.archive_route_policy import POLICY

    assert POLICY[method, path] == expected
