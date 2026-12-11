"""Additional synthetic controls for reverse attachments, crops and media publication."""

import pytest

from tests.test_archive_contract_edges import A, archives, denied


def test_original_cannot_be_reassigned_as_foreign_back(archives, client):
    archives.photos["a"]["back_image"] = "b.jpg"
    archives.registry.set_metadata("a", {"back_image": "b.jpg"})
    group = client.get("/api/photo/a/media-group").json()
    assert [item["role"] for item in group["items"]] == ["front"]
    assert "b.jpg" not in str(group)
    denied(client.get("/photos/b.jpg"))
    assert client.get("/c/second/photos/b.jpg").content == b"original-b"


@pytest.mark.parametrize("filename", ["unknown.jpg", "dupe.jpg", "b.jpg", "nested/a2.jpg", "../a2.jpg"])
def test_back_write_checks_target_before_any_fields_change(archives, client, auth_enabled, admin_user, filename):
    url = "/api/photo/a/metadata"
    assert client.post(url, data={"back_image": "a2.jpg", "caption": "first"}).status_code == 200
    assert "/photos/a2.jpg" in client.get("/api/photo/a/media-group").text
    archives.save.reset_mock()
    denied(client.post(url, data={"back_image": filename, "caption": "second"}))
    row = archives.registry._photos["a"]
    assert row["caption"] == "first" and row["back_image"] == "a2.jpg"
    archives.save.assert_not_called()


def test_reverse_bytes_need_unique_registered_attachment(archives, client, monkeypatch):
    from app import archive_scope

    name = "reverse.jpg"
    (archives.raw / name).write_bytes(b"reverse")
    archives.photos["b"]["back_image"] = name
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", archive_scope.PUBLIC_MEDIA | {"photos/" + name})
    path = "/c/second/photos/" + name
    denied(client.get(path))
    archives.registry.set_metadata("b", {"back_image": name})
    group = client.get("/c/second/api/photo/b/media-group").json()
    assert [i["url"] for i in group["items"] if i["role"] == "back"] == [path]
    assert client.get(path).content == b"reverse"
    denied(client.get("/photos/" + name))
    archives.registry.set_metadata("a", {"back_image": name})
    for prefix, pid in [("", "a"), ("/c/second", "b")]:
        denied(client.get(prefix + "/photos/" + name))
        assert name not in client.get(f"{prefix}/api/photo/{pid}/media-group").text


@pytest.mark.parametrize("collision", ["test-name:face2", "test_name_22.00_2"])
def test_legacy_crop_needs_one_unambiguous_face(archives, client, monkeypatch, collision):
    from app import archive_scope, main

    name = "test_name_22.00_2.jpg"
    (archives.static / "crops" / name).write_bytes(b"legacy")
    monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", frozenset({"crops/" + name}))
    archives.registry.register_face("a", "a.jpg", "Test Name:face2")
    url = main.resolve_face_image_url("Test Name:face2", {name})
    assert client.get(url).content == b"legacy"
    archives.registry.register_face("b", "b.jpg", collision)
    for prefix in ("", "/c/second"):
        denied(client.get(prefix + url))
        denied(client.get(prefix + "/crops/" + name))


def test_static_servers_cannot_reuse_original_key_or_chrome_suffix(archives, client):
    (archives.static / "photos").mkdir()
    (archives.static / "photos" / "a.jpg").write_bytes(b"wrong-root")
    (archives.static / "js").mkdir()
    (archives.static / "js" / "family-tree.js").write_bytes(b"chrome")
    (archives.static / "js" / "unlisted.js").write_bytes(b"unlisted")
    assert client.get("/photos/a.jpg").content == b"original-a"
    denied(client.get("/static/photos/a.jpg"))
    for prefix in ("", "/static"):
        assert client.get(prefix + "/js/family-tree.js").content == b"chrome"
        denied(client.get(prefix + "/js/unlisted.js"))


def test_local_media_context_requires_publication_and_resets(archives, monkeypatch):
    from app.archive_scope import ArchiveScope, current_scope
    from core import storage

    monkeypatch.setattr(storage, "is_r2_mode", lambda: True)
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", "https://storage.invalid")
    with storage.media_scope(ArchiveScope(A, None)):
        assert current_scope() is None
        assert storage.get_photo_url("a.jpg") == "https://storage.invalid/raw_photos/a.jpg"
        assert storage.get_crop_url_by_filename("f-a.jpg") == "https://storage.invalid/crops/f-a.jpg"
        assert storage.get_photo_url("private.jpg") == "/photos/private.jpg"
        assert storage.get_photo_url("unknown.jpg") == "/photos/unknown.jpg"
        assert storage.get_crop_url_by_filename("f-private.jpg") == "/static/crops/f-private.jpg"
    assert storage.get_photo_url("private.jpg") == "https://storage.invalid/raw_photos/private.jpg"
