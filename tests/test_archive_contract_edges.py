"""PROPOSAL pending owner. Synthetic archives through actual HTTP routes and file servers."""

from importlib.util import find_spec
from inspect import getclosurevars
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.photo_registry import PhotoRegistry

A = {"id": "first", "slug": "rhodes", "name": "First"}
B = {"id": "second", "slug": "second", "name": "Second"}
MEDIA = ["photos/{}.jpg", "static/crops/f-{}.jpg", "crops/f-{}.jpg", "photo/{}/download"]


@pytest.fixture
def archives(monkeypatch, tmp_path):
    from app import main, supabase_data
    from core import storage

    membership = {"first": {"a", "a2", "private", "inbox_dupe"}, "second": {"b", "dupe"}}
    registry = PhotoRegistry()
    photos, faces = {}, {}
    raw, static = tmp_path / "raw", tmp_path / "static"
    raw.mkdir()
    (static / "crops").mkdir(parents=True)
    (static / "style.css").write_bytes(b"body { color: blue; }")
    for pid in ("a", "a2", "b", "dupe", "private", "unknown"):
        filename, fid = f"{pid}.jpg", f"f-{pid}"
        (raw / filename).write_bytes(f"original-{pid}".encode())
        (static / "crops" / f"{fid}.jpg").write_bytes(f"crop-{pid}".encode())
        if pid == "unknown":
            continue
        registry.register_face(pid, filename, fid, collection="original")
        photos[pid] = dict(photo_id=pid, filename=filename, faces=[dict(face_id=fid, bbox=[1, 1, 70, 70])])
        faces[fid] = pid
    registry.register_photo("inbox_dupe", "dupe.jpg")
    aliases = {"inbox_dupe": "dupe"}
    save, audit = Mock(), Mock()
    identities = SimpleNamespace(list_identities=lambda *a, **k: [])
    for field, value in {
        "photos_path": raw,
        "static_path": static,
        "_photo_cache": photos,
        "_face_to_photo_cache": faces,
        "_photo_id_aliases": aliases,
        "_photo_cache_building": False,
        "_photo_alias_build_failed": False,
        "_build_caches": lambda: None,
        "load_registry": lambda: identities,
        "load_photo_registry": lambda: registry,
        "get_photo_dimensions": lambda _: (400, 300),
        "get_identity_for_face": lambda *a, **k: None,
        "_get_community_photo_ids": lambda c: set(membership[c["id"]]) if c else None,
        "save_photo_registry": save,
        "log_user_action": audit,
    }.items():
        monkeypatch.setattr(main, field, value)
    monkeypatch.setattr(storage, "is_r2_mode", lambda: False)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", {"rhodes": A, "second": B}.get)
    if find_spec("app.archive_scope"):
        from app import archive_scope

        allow = frozenset(
            key.format(pid)
            for key in ("photos/{}.jpg", "crops/f-{}.jpg")
            for pid in ("a", "a2", "b", "dupe", "unknown")
        )
        monkeypatch.setattr(archive_scope, "PUBLIC_MEDIA", allow, raising=False)

    # Point the real StaticFiles mount and FastHTML's separately captured fallback root at tmp_path.
    mount = next(r.app for r in main.app.routes if r.path == "/static")
    monkeypatch.setattr(mount, "directory", str(static))
    monkeypatch.setattr(mount, "all_directories", [str(static)])
    fallback = next(r.endpoint for r in main.app.routes if r.path == "/{fname:path}.{ext:static}")
    handler = getclosurevars(fallback).nonlocals.get("f", fallback)
    for key, cell in zip(handler.__code__.co_freevars, handler.__closure__ or ()):
        if key == "static_path":
            monkeypatch.setattr(cell, "cell_contents", str(static))
    return SimpleNamespace(**locals())


def denied(response):
    assert response.status_code == 404
    assert not {
        "etag",
        "last-modified",
        "location",
        "content-disposition",
        "content-range",
        "hx-redirect",
        "hx-location",
    }.intersection(response.headers)
    assert b"original-" not in response.content and b"crop-" not in response.content


@pytest.mark.parametrize("path", MEDIA)
@pytest.mark.parametrize("method", ["GET", "HEAD", "RANGE"])
def test_media_warm_foreign_and_direct_controls(archives, client, path, method):
    def read(prefix, pid):
        return client.request(
            "GET" if method == "RANGE" else method,
            prefix + "/" + path.format(pid),
            headers={"range": "bytes=0-2"} if method == "RANGE" else {},
            follow_redirects=False,
        )

    for prefix, pid in (("/c/second", "b"), ("", "a"), ("/c/rhodes", "a")):
        response = read(prefix, pid)
        expected = (("crop-" if "crops/" in path else "original-") + pid).encode()
        assert response.status_code == (206 if method == "RANGE" else 200)
        assert response.content == (b"" if method == "HEAD" else expected[:3] if method == "RANGE" else expected)
    for prefix, pid in (("", "b"), ("/c/rhodes", "b"), ("/c/second", "a")):
        denied(read(prefix, pid))


@pytest.mark.parametrize("path", MEDIA)
@pytest.mark.parametrize("pid", ["private", "unknown", "dupe"])
def test_media_requires_publication_and_unambiguous_ownership(archives, client, path, pid):
    own = client.get("/" + path.format("a"))
    assert own.status_code == 200 and own.content in (b"original-a", b"crop-a")
    denied(client.get("/" + path.format(pid), follow_redirects=False))


def test_static_chrome_works_and_inferred_post_cannot_expose_a_crop(archives, client):
    assert client.get("/static/style.css").content == b"body { color: blue; }"
    assert client.get("/c/second/crops/f-b.jpg").content == b"crop-b"
    blocked = client.post("/c/rhodes/crops/f-b.jpg", follow_redirects=False)
    assert blocked.status_code in {404, 405} and b"crop-b" not in blocked.content


@pytest.mark.parametrize("prefix,own,foreign", [("", "a", "b"), ("/c/rhodes", "a", "b"), ("/c/second", "b", "a")])
def test_admin_edit_scoped_before_mutation(archives, client, auth_enabled, admin_user, prefix, own, foreign):
    def edit(pid):
        return client.post(f"{prefix}/api/photo/{pid}/collection", data={"collection": "revised"})

    blocked = edit(foreign)
    assert archives.registry.get_collection(foreign) == "original"
    archives.save.assert_not_called()
    archives.audit.assert_not_called()
    denied(blocked)
    accepted = edit(own)
    assert accepted.status_code == 200 and "revised" in accepted.text
    assert archives.registry.get_collection(own) == "revised"
    archives.save.assert_called_once()


def test_nonadmin_cannot_edit_even_an_owned_photo(archives, client, auth_enabled, regular_user):
    blocked = client.post("/api/photo/a/collection", data={"collection": "revised"})
    assert blocked.status_code == 403
    assert archives.registry.get_collection("a") == "original"
    archives.save.assert_not_called()


@pytest.mark.parametrize("selection", [["a", "b"], ["b", "a"], ["a", "inbox_dupe"]])
def test_admin_mixed_bulk_must_be_atomic(archives, client, auth_enabled, admin_user, selection):
    def edit(ids):
        return client.post("/api/photos/bulk-update-source", data={"photo_ids": json.dumps(ids), "source": "batch"})

    blocked = edit(selection)
    assert all(archives.registry.get_source(pid) == "" for pid in selection)
    archives.save.assert_not_called()
    archives.audit.assert_not_called()
    denied(blocked)
    accepted = edit(["a", "a2"])
    assert accepted.status_code == 200 and "batch" in accepted.text
    assert all(archives.registry.get_source(pid) == "batch" for pid in ("a", "a2"))
    archives.save.assert_called_once()


@pytest.mark.parametrize("method", ["POST", "DELETE"])
@pytest.mark.parametrize("event_id,photo_id", [("ea", "b"), ("eb", "a")])
def test_event_change_scopes_both_operands(
    archives, client, auth_enabled, admin_user, monkeypatch, method, event_id, photo_id
):
    from app import event_routes, supabase_data

    # Legacy unqualified events require an exhaustive ownership check.
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: list(archives.membership[cid]))

    class Links:
        def table(self, name):
            self.rows = {
                "communities": [dict(A, privacy="public"), dict(B, privacy="public")],
                "event_photos": [{"event_id": "ea", "photo_id": "a"}, {"event_id": "eb", "photo_id": "b"}],
                "event_participants": [],
                "life_events": [{"id": "ea"}, {"id": "eb"}],
            }[name]
            return self

        def select(self, *args, **kwargs):
            return self

        order = range = select

        def eq(self, column, value):
            self.rows = [r for r in self.rows if r[column] == value]
            return self

        def execute(self):
            return SimpleNamespace(data=self.rows, count=len(self.rows))

    for mod in (event_routes, supabase_data):
        monkeypatch.setattr(mod, "get_supabase_client", Links)
    operation = Mock(return_value=True)
    action = "link_photo_to_event" if method == "POST" else "unlink_photo_from_event"
    monkeypatch.setattr(event_routes, action, operation)

    def change(eid, pid):
        url = f"/c/rhodes/api/events/{eid}/photos"
        if method == "POST":
            return client.post(url, data={"photo_id": pid})
        return client.delete(f"{url}/{pid}")

    blocked = change(event_id, photo_id)
    operation.assert_not_called()
    denied(blocked)
    accepted = change("ea", "a")
    assert accepted.status_code == 200 and "linked" in accepted.text
    operation.assert_called_once_with("ea", "a")


def test_token_maintenance_only_outside_archive(archives, client, monkeypatch, tmp_path):
    from app import main

    monkeypatch.setattr(main, "SYNC_API_TOKEN", "synthetic-test-token")
    monkeypatch.setattr(main, "data_path", tmp_path)
    (tmp_path / "photo_index.json").write_text('{"photos":{"b":"platform-only"}}')
    headers = {"Authorization": "Bearer synthetic-test-token"}
    url = "/api/sync/photo-index"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=headers).json()["photos"]["b"] == "platform-only"
    response = client.get("/c/rhodes" + url, headers=headers, follow_redirects=False)
    denied(response)
    assert "platform-only" not in response.text


def test_generation_change_after_authorization_discards_response(archives, client, monkeypatch):
    from app import main

    url = "/api/photo/a"
    assert client.get(url).json()["faces"][0]["face_id"] == "f-a"
    changed = []

    def revoke(filename):
        if not changed:
            changed.append(filename)
            archives.membership["first"].remove("a")
            main._invalidate_all_caches()
            main._photo_cache = archives.photos
            main._photo_id_aliases = archives.aliases
            main._face_to_photo_cache = archives.faces
        return 400, 300

    monkeypatch.setattr(main, "get_photo_dimensions", revoke)
    response = client.get(url)
    assert changed == ["a.jpg"]
    assert response.status_code == 503 and response.headers["Retry-After"]
    assert "a.jpg" not in response.text and "f-a" not in response.text
    denied(client.get(url))
    assert client.get("/api/photo/a2").json()["faces"][0]["face_id"] == "f-a2"
