"""Visibility is independent of photo membership and public media designation."""

from types import SimpleNamespace

import pytest

from app.archive_visibility import listed, visible


@pytest.mark.parametrize("privacy", [None, "", "unknown", "private", ["public"]])
def test_only_explicit_owner_or_admin(privacy):
    row = dict(privacy=privacy, owner_id="owner")
    assert not listed(row)
    for path in ("/", "/photo/{photo_id}/download", "/api/annotations/submit"):
        assert not visible(row, None, path)
        assert not visible(row, SimpleNamespace(id="reader", is_admin=False), path)
        assert visible(row, SimpleNamespace(id="owner", is_admin=False), path)
        assert visible(row, SimpleNamespace(id="admin", is_admin=True), path)


def test_unlisted_is_direct_only():
    row = {"privacy": "unlisted"}
    assert not listed(row)
    assert visible(row, None, "/photo/{photo_id}")
    for path in ("/sitemap.xml", "/api/search", "/tools/search", "/api/onboarding/discover", "/api/tree/search"):
        assert not visible(row, None, path)
