"""Synthetic media URL checks. Use the same offline fixtures as archive_round4."""
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from bs4 import BeautifulSoup

from app import archive_scope, main
from core import storage
from tests.test_zz_r3_access import w  # noqa: F401 - required by lab
from tests.acceptance.archive_round4 import CROP, DOWNLOAD, PB, RAW, TARGET, lab  # noqa: F401


OBJECTS = "https://objects.invalid"
SITE = "http://localhost"
PHOTO = "/photo/b_only"
PERSON = "/person/ident-b"
BACK = "fixture back 2.jpg"


@pytest.fixture
def media(lab, monkeypatch):
    monkeypatch.setattr(storage, "STORAGE_MODE", "r2")
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", OBJECTS)
    monkeypatch.setattr(main, "SITE_URL", SITE)
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope.PUBLIC_MEDIA | {"photos/" + BACK})
    monkeypatch.setitem(main.load_photo_registry()._photos["b_only"], "back_image", BACK)
    monkeypatch.setitem(main._photo_cache["b_only"], "back_image", BACK)
    (lab.root / BACK).write_bytes(b"reverse")
    return lab


def gated(response, status=200):
    assert response.status_code == status
    assert "no-store" in response.headers["cache-control"]
    assert "objects.invalid" not in response.text + str(response.headers)
    return response


@pytest.mark.parametrize("role", ["owner", "admin"])
@pytest.mark.parametrize("privacy", ["private", None, "unknown", "", ["public"]])
def test_restricted_links_stay_gated(media, role, privacy):
    media.b.update(privacy=privacy, owner_id=media.viewer.id)
    media.user = media.viewer if role == "owner" else media.admin
    get = media.c.get
    raw, crop, back = PB + RAW, PB + CROP, PB + "/photos/" + quote(BACK)

    assert gated(get(PB + TARGET)).json()["photo_url"] == raw
    group = gated(get(PB + TARGET + "/media-group")).json()
    assert [(i["role"], i["url"]) for i in group["items"]] == [("front", raw), ("back", back)]
    for page, path in ((PHOTO, raw), (PERSON, crop)):
        doc = BeautifulSoup(gated(get(PB + page)).text, "html.parser")
        assert doc.find("img", src=path)
        for selector in ('meta[property="og:image"]', 'meta[name="twitter:image"]'):
            assert doc.select_one(selector)["content"] == SITE + path

    for method in ("GET", "HEAD"):
        download = gated(media.c.request(method, PB + DOWNLOAD, follow_redirects=False), 302)
        assert download.headers["location"] == raw
    for path, body in ((raw, b"b_only"), (crop, b"inbox_bravo"), (back, b"reverse")):
        assert gated(get(path)).content == body

    # A copied link must go through the access check again for a new visitor.
    media.user = None
    for path in (raw, crop, back, PB + DOWNLOAD, PB + TARGET):
        denied = gated(get(path, follow_redirects=False), 404)
        assert not denied.content and "location" not in denied.headers


def test_default_archive_links_remain_gated(media):
    media.a_row.update(privacy="private", owner_id=media.viewer.id)
    media.user = media.viewer
    for prefix in ("", "/c/rhodes"):
        path = gated(media.c.get(prefix + "/api/photo/a_only")).json()["photo_url"]
        assert path == "/photos/fixture-a_only.jpg"
        assert gated(media.c.get(path)).content == b"a_only"
    media.user = None
    assert not gated(media.c.get(path), 404).content


@pytest.mark.parametrize("privacy", ["public", "unlisted"])
def test_anonymous_published_links_and_privacy_change(media, privacy, monkeypatch):
    media.b["privacy"] = privacy
    get = media.c.get
    url = OBJECTS + "/raw_photos/fixture-b_only.jpg"
    assert get(PB + TARGET).json()["photo_url"] == url
    download = get(PB + DOWNLOAD, follow_redirects=False)
    assert download.status_code == 302 and download.headers["location"] == url
    assert OBJECTS + "/crops/inbox_bravo.jpg" in get(PB + PERSON).text

    media.b.update(privacy="private", owner_id=media.viewer.id)
    media.user = media.viewer
    assert gated(get(PB + TARGET)).json()["photo_url"] == PB + RAW
    media.b["privacy"] = privacy
    assert get(PB + TARGET).json()["photo_url"] == url

    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset())
    assert gated(get(PB + TARGET)).json()["photo_url"] == PB + RAW
    assert gated(get(PB + RAW), 404).content == b""
    assert "location" not in gated(get(PB + DOWNLOAD), 404).headers


def test_scoped_builders_with_missing_projection(media):
    # The fixture uses database mode. An omitted privacy field cannot imply public.
    community = dict(media.b)
    community.pop("privacy")
    scope = SimpleNamespace(community=community, mode="scoped", media=lambda key: True)
    with storage.media_scope(scope):
        assert storage.get_photo_url("raw_photos/example.jpg") == PB + "/photos/example.jpg"
        assert storage.get_crop_url("example") == PB + "/static/crops/example_0.jpg"
        assert storage.get_crop_url_by_filename("example 1.jpg") == PB + "/static/crops/example%201.jpg"
        assert storage.get_upload_url("uploads/preview.jpg") == PB + "/uploads/preview.jpg"
    assert storage.get_photo_url("example.jpg") == OBJECTS + "/raw_photos/example.jpg"
