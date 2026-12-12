"""Offline projection of stored photo media and private original availability."""

from copy import deepcopy

import pytest
from bs4 import BeautifulSoup

from app import archive_scope, face_alignment, main
from core import storage
from tests.acceptance.archive_round4 import DOWNLOAD, HX, PB, RAW, TARGET, lab, w  # noqa: F401


OBJECTS = "https://objects.invalid"
EXTERNAL = "https://catalog.invalid/document"
PHOTO = "/photo/b_only"
ALIGNMENT = "/api/face-alignment/b_only"


@pytest.fixture
def media(lab, monkeypatch):
    monkeypatch.setattr(storage, "STORAGE_MODE", "r2")
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", OBJECTS)
    monkeypatch.setattr(main, "SITE_URL", "http://localhost")
    monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda _: None)
    monkeypatch.setattr(face_alignment, "load_alignments", lambda _: {})
    monkeypatch.setattr(main, "_load_annotations", lambda: {"annotations": {}})
    return lab


def restrict(media, monkeypatch, state):
    if state == "unpublished":
        monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset())
    else:
        media.b.update(privacy="private", owner_id=media.viewer.id)
        media.user = media.viewer


def check_local(response, status=200):
    assert response.status_code == status
    assert "no-store" in response.headers["cache-control"]
    assert OBJECTS not in response.text + str(response.headers)
    return response


@pytest.mark.parametrize("mode", ["local", "r2"])
def test_private_original_requires_local_file(media, monkeypatch, mode):
    monkeypatch.setattr(storage, "STORAGE_MODE", mode)
    restrict(media, monkeypatch, "private")
    get = media.c.get
    assert check_local(get(PB + TARGET)).json()["photo_url"] == PB + RAW
    assert check_local(get(PB + DOWNLOAD, follow_redirects=True)).content == b"b_only"
    (media.root / "fixture-b_only.jpg").unlink()
    for path in (DOWNLOAD, RAW):
        for method in ("GET", "HEAD"):
            r = check_local(media.c.request(method, PB + path, follow_redirects=False), 503)
            assert "location" not in r.headers
            if method == "GET":
                assert "unavailable" in r.text.lower()
            else:
                assert not r.content
    media.user = None
    for path in (DOWNLOAD, RAW):
        assert not check_local(get(PB + path), 404).content


@pytest.mark.parametrize("state", ["private", "unpublished"])
def test_citation_projection_on_page_partial_and_form(media, monkeypatch, state):
    direct = media.c.get(PB + TARGET).json()["photo_url"]
    assert direct.startswith(OBJECTS)
    photo = main._photo_cache["b_only"]
    photo.update(source_url=direct, caption="Album entry " + direct)
    assert BeautifulSoup(media.c.get(PB + PHOTO).text, "html.parser").find("a", href=direct)
    restrict(media, monkeypatch, state)
    for path in (PHOTO, PHOTO + "/partial"):
        check_local(media.c.get(PB + path))
    media.user = media.admin
    doc = BeautifulSoup(check_local(media.c.get(PB + PHOTO)).text, "html.parser")
    assert not doc.select_one('input[name="source_url"]').get("value")
    assert photo["source_url"] == direct and photo["caption"].endswith(direct)
    photo["source_url"] = EXTERNAL
    for path in (PHOTO, PHOTO + "/partial"):
        doc = BeautifulSoup(check_local(media.c.get(PB + path)).text, "html.parser")
        assert doc.find("a", href=EXTERNAL)


def test_citation_save_keeps_value_without_echoing_private_link(media, monkeypatch):
    direct = media.c.get(PB + TARGET).json()["photo_url"]
    restrict(media, monkeypatch, "private")
    media.user = media.admin
    r = media.c.post(PB + TARGET + "/source-url", data={"source_url": direct}, headers=HX)
    assert "saved" in check_local(r).text.lower()
    row = next(p for p in media.db.store.rows("photos") if p["photo_id"] == "b_only")
    assert row["source_url"] == direct


def test_photo_text_retains_context_without_replaying_object_urls(media, monkeypatch):
    direct = media.c.get(PB + TARGET).json()["photo_url"]
    note = dict(
        target_type="photo", target_id="b_only", status="approved", type="source",
        community_id=media.b["id"], community_slug=media.b["slug"], value="Catalog entry " + direct,
    )
    labels = {"b_only": {"scene_description": "Album reference " + direct + "?size=small"}}
    monkeypatch.setattr(main, "_load_annotations", lambda: {"annotations": {"note": note}})
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)
    restrict(media, monkeypatch, "private")
    for path in (PHOTO, PHOTO + "/partial", TARGET + "/ai-sections"):
        html = check_local(media.c.get(PB + path)).text
        assert "Album reference" in html
        if path != TARGET + "/ai-sections":
            assert "Catalog entry" in html
    assert direct in note["value"] and direct in labels["b_only"]["scene_description"]


@pytest.mark.parametrize("state", ["private", "unpublished"])
@pytest.mark.parametrize("cached", [True, False])
def test_stored_links_rechecked_on_each_read(media, monkeypatch, state, cached):
    direct = media.c.get(PB + TARGET).json()["photo_url"]
    crop = OBJECTS + "/crops/inbox_bravo.jpg"
    foreign = OBJECTS + "/raw_photos/fixture-a_only.jpg"
    result = face_alignment.AlignmentResult(
        photo_id="b_only",
        scene_context="Reference " + direct,
        gemini_only_faces=[{"nested": [crop, foreign, EXTERNAL]}],
    )
    raw = result.to_dict()
    before = deepcopy(raw)
    if cached:
        monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda _: result)
    else:
        monkeypatch.setattr(face_alignment, "load_alignments", lambda _: {"b_only": raw})
    public = media.c.get(PB + ALIGNMENT)
    assert public.status_code == 200 and direct in public.text and crop in public.text
    assert foreign not in public.text
    restrict(media, monkeypatch, state)
    payload = check_local(media.c.get(PB + ALIGNMENT)).json()
    assert "Reference" in payload["scene_context"]
    assert EXTERNAL in payload["gemini_only_faces"][0]["nested"]
    for path in (PHOTO, PHOTO + "/partial"):
        assert "Reference" in check_local(media.c.get(PB + path)).text
    assert raw == result.to_dict() == before
