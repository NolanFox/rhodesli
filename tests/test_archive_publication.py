"""Last-step visibility and public metadata use independent request facts."""

from urllib.parse import urlsplit

from bs4 import BeautifulSoup
import pytest

from app import archive_scope, main
from tests.test_archive_contract_people import visitor


@pytest.mark.parametrize("prefix, pid", [("", "a_only"), ("/c/fox-family", "b_only")])
def test_canonical_uses_configured_authority(visitor, prefix, pid, monkeypatch):
    monkeypatch.setattr(main, "SITE_URL", "https://archive.example.test")
    path = f"{prefix}/photo/{pid}"
    response = visitor.get(path, headers={"host": "other.invalid", "x-forwarded-host": "elsewhere.invalid"})
    assert response.status_code == 200
    link, = BeautifulSoup(response.text, "html.parser").select('link[rel="canonical"]')
    url = urlsplit(link["href"])
    assert url.netloc == "archive.example.test" and url.path == path


def test_revocation_retires_previous_grants_even_after_reopening(monkeypatch):
    monkeypatch.setattr(archive_scope, "_visibility", {})
    public = dict(slug="example", privacy="public", id="example")
    archive_scope.observe_visibility("example", public)
    generation = archive_scope._generation
    archive_scope.observe_visibility("example", {**public, "privacy": "private"})
    archive_scope.observe_visibility("example", public)
    assert archive_scope._generation > generation


def test_fixture_table_inventory_is_fixed_before_backup_writes(tmp_path):
    from app.fixture_supabase import FixtureClient

    (tmp_path / "photos.json").write_text('[{"photo_id":"print"}]')
    db = FixtureClient(tmp_path)
    (tmp_path / "identities.json").write_text('{"schema_version":1,"identities":{}}')
    assert db.store.rows("photos") == [{"photo_id": "print"}]
    assert db.store.rows("identities") == []
