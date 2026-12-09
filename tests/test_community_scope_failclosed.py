"""QW-1 regression: /photos must fail CLOSED on transient community-scope loss.

Root cause (Fable eval W4/W2, Lesson 151): app/browse_routes.py only applied the
community photo filter `if community_photo_ids is not None`, so when scoping could
not be computed during a Supabase blip the page rendered the FULL multi-community
corpus (fail-open cross-community leak). The identity path already failed closed
(app/main.py:_get_community_photo_ids callers); the photos path did not.

The fix must fail closed ONLY for a real transient error — never break local dev /
tests where Supabase is legitimately absent and scope is None by design.
"""

from unittest.mock import patch

from app.browse_routes import _community_scope_failed


def test_root_no_community_never_fails_closed():
    # community is None (root / unscoped) -> no filter, unchanged behavior.
    assert _community_scope_failed(None, None) is False


def test_scope_present_never_fails_closed():
    # A computed scope set -> normal filtering, not fail-closed.
    assert _community_scope_failed({"id": "c1"}, {"photo_a", "photo_b"}) is False


def test_transient_error_with_supabase_available_fails_closed():
    # Community set + scope None + Supabase reachable => transient error => fail closed.
    with patch("app.supabase_data.get_supabase_client", return_value=object()):
        assert _community_scope_failed({"id": "c1"}, None) is True


def test_supabase_absent_does_not_fail_closed():
    # Local dev / tests: Supabase absent => scope legitimately None => no filter.
    with patch("app.supabase_data.get_supabase_client", return_value=None):
        assert _community_scope_failed({"id": "c1"}, None) is False


def test_photos_route_scope_failure_renders_without_error_or_sentinel():
    # P3 (Fable fix-audit): route-level property — a scope-failed community page
    # must render (no 500 from the fail-closed `break`) and must NOT emit the
    # next-page lazy sentinel (which would loop) or leak the full corpus.
    from starlette.testclient import TestClient

    from app.main import app

    fox = {"id": "fox-1", "slug": "fox-family", "name": "Fox Family"}
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=fox),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=object()),
    ):
        r = TestClient(app).get("/c/fox-family/photos")
    assert r.status_code == 200
    assert "photos-lazy-sentinel" not in r.text


def test_root_photos_fail_closed_when_default_community_row_is_missing():
    """Photo-intel phase-2 audit: a configured database whose default community row is missing
    must not render the unscoped multi-archive grid at the root (or its bare lazy endpoint)."""
    from starlette.testclient import TestClient

    from app.main import app

    with (
        patch("app.supabase_data.get_community_by_slug", return_value=None),
        patch("app.main._get_community_photo_ids", return_value=None),
        patch("app.supabase_data.get_supabase_client", return_value=object()),
    ):
        client = TestClient(app)
        page = client.get("/photos")
        more = client.get("/api/photos/more?offset=0", headers={"HX-Request": "true"})
    assert page.status_code == 200
    assert "photos-lazy-sentinel" not in page.text
    # photo cards link to /photo/<id> and carry a date badge; neither may appear when failing closed
    for body in (page.text, more.text):
        assert "/photo/" not in body and 'data-testid="date-badge"' not in body


def test_bare_photos_lazy_endpoint_resolves_the_default_community():
    """The middleware skips bare /api/ paths; the resolver must still use the default archive."""
    from app.browse_routes import _resolve_community_photo_scope

    class _State:
        community = None
        community_slug = "rhodes"

    class _Req:
        state = _State()

    rhodes = {"id": "rhodes-1", "slug": "rhodes"}
    with (
        patch("app.supabase_data.get_community_by_slug", return_value=rhodes),
        patch("app.main._get_community_photo_ids", return_value={"r1"}),
    ):
        assert _resolve_community_photo_scope(_Req()) == ({"r1"}, False)


def test_control_photos_render_when_no_database_is_configured():
    """Control for the fail-closed test above: the same page does render photo cards when
    scoping is legitimately unavailable (local, no database), so the negative is not vacuous."""
    from starlette.testclient import TestClient

    from app.main import app

    with patch("app.supabase_data.get_supabase_client", return_value=None):
        page = TestClient(app).get("/photos")
    assert page.status_code == 200
    assert "/photo/" in page.text
