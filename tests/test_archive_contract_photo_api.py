"""Archive-authorization contract rows P1-P4: read-only photo API endpoints.

Frozen acceptance tests (written before the implementation). Archive A = rhodes (default),
archive B = fox-family. Photos ``a_only`` / ``b_only``; the same file is registered as
``inbox_shared`` in A and ``hash_shared`` in B (ambiguous: visible in neither archive).

Every negative test first asserts the same-archive positive control for the same endpoint and
prefix returns 200 with its own data, so a blanket-404 implementation fails.
"""

from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from core.photo_registry import PhotoRegistry

A = {"id": "a-id", "slug": "rhodes", "name": "Archive A"}
B = {"id": "b-id", "slug": "fox-family", "name": "Archive B"}
SCOPES = {"a-id": {"inbox_shared", "a_only"}, "b-id": {"hash_shared", "b_only"}}

ENDPOINTS = {
    "photo": "/api/photo/{p}",
    "ai": "/api/photo/{p}/ai-sections",
    "media": "/api/photo/{p}/media-group",
    "align": "/api/face-alignment/{p}",
}
PREFIXES = ["", "/c/rhodes", "/c/fox-family"]

# Markers per photo: filename, collection, face id, scene text, alignment text. A "positive" check
# looks for the first marker that the endpoint is expected to expose.
DATA = {
    "a_only": {"file": "a_only.jpg", "coll": "A Album", "face": "f-ao", "scene": "SCENE-MARK-A", "align": "ALIGN-MARK-A"},
    "b_only": {"file": "b_only.jpg", "coll": "B Album", "face": "f-bo", "scene": "SCENE-MARK-B", "align": "ALIGN-MARK-B"},
    "shared": {"file": "shared.jpg", "coll": "B Secret Album", "face": "f-b", "scene": "SCENE-MARK-S",
               "align": "ALIGN-MARK-S"},
}
ALL_MARKERS = {m for d in DATA.values() for k, m in d.items() if k != "coll"} | {"B Album", "A Album", "B Secret Album",
                                                                                 "f-a"}

# What a successful response from each endpoint must contain for each own photo.
POSITIVE_MARKER = {"photo": "file", "ai": "scene", "media": "file", "align": "align"}


def _by_slug(slug):
    return {"rhodes": A, "fox-family": B}.get(slug)


def _scope(community):
    return set(SCOPES[community["id"]]) if community else None


@pytest.fixture
def env(monkeypatch):
    from app import face_alignment, main

    def face(fid):
        return {"face_id": fid, "bbox": [10, 10, 60, 60]}

    cache = {
        "hash_shared": {"photo_id": "hash_shared", "filename": "shared.jpg", "collection": "B Secret Album",
                        "faces": [face("f-b")], "width": 800, "height": 600},
        "a_only": {"photo_id": "a_only", "filename": "a_only.jpg", "collection": "A Album",
                   "faces": [face("f-ao")], "width": 800, "height": 600},
        "b_only": {"photo_id": "b_only", "filename": "b_only.jpg", "collection": "B Album",
                   "faces": [face("f-bo")], "width": 800, "height": 600},
    }
    reg = PhotoRegistry()
    reg.register_face("inbox_shared", "shared.jpg", "f-a")
    reg.register_face("hash_shared", "shared.jpg", "f-b")
    reg.register_face("a_only", "a_only.jpg", "f-ao")
    reg.register_face("b_only", "b_only.jpg", "f-bo")

    labels = {}
    for pid, key in (("a_only", "a_only"), ("b_only", "b_only"), ("hash_shared", "shared"), ("inbox_shared", "shared")):
        labels[pid] = {"estimated_decade": 1930, "best_year_estimate": 1935, "confidence": "high",
                       "scene_description": DATA[key]["scene"]}
    alignments = {}
    for pid, key in (("a_only", "a_only"), ("b_only", "b_only"), ("hash_shared", "shared"), ("inbox_shared", "shared")):
        alignments[pid] = {"status": "aligned", "photo_id": pid, "description": DATA[key]["align"]}

    class FakeRegistry:
        def list_identities(self, *a, **k):
            return []

        def get_identity(self, _):
            raise KeyError

    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox_shared": "hash_shared"})
    monkeypatch.setattr(main, "_photo_alias_build_failed", False)
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "load_registry", lambda: FakeRegistry())
    monkeypatch.setattr(main, "load_photo_registry", lambda: reg)
    monkeypatch.setattr(main, "get_crop_files", lambda: set())
    monkeypatch.setattr(main, "get_identity_for_face", lambda *a, **k: None)
    monkeypatch.setattr(main, "get_photo_dimensions", lambda _f: (800, 600))
    monkeypatch.setattr(main, "_load_search_index", lambda: [])
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)
    monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda _pid: None)
    monkeypatch.setattr(face_alignment, "load_alignments", lambda *a, **k: alignments)
    with (
        patch("app.supabase_data.get_community_by_slug", side_effect=_by_slug),
        patch("app.main._get_community_photo_ids", side_effect=_scope),
    ):
        yield TestClient(main.app)


def _own(prefix):
    return "b_only" if prefix == "/c/fox-family" else "a_only"


def _url(prefix, endpoint, pid):
    return prefix + ENDPOINTS[endpoint].format(p=pid)


def _assert_control(client, prefix, endpoint):
    pid = _own(prefix)
    r = client.get(_url(prefix, endpoint, pid))
    assert r.status_code == 200, f"control {pid} {endpoint} under {prefix!r}: {r.status_code} {r.text[:200]}"
    assert DATA[pid][POSITIVE_MARKER[endpoint]] in r.text, f"control lacks own data: {r.text[:300]}"
    return r


def _assert_clean_404(r, foreign_keys):
    assert r.status_code == 404, f"expected 404, got {r.status_code}: {r.text[:200]}"
    for key in foreign_keys:
        for field in ("file", "coll", "face", "scene", "align"):
            assert DATA[key][field] not in r.text, f"leaked {field} of {key}: {r.text[:300]}"
    assert "f-a" not in r.text.replace("f-ao", "")


# ---------------------------------------------------------------------------
# Positive controls
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
@pytest.mark.parametrize("prefix", PREFIXES)
def test_own_photo_is_served(env, prefix, endpoint):
    r = _assert_control(env, prefix, endpoint)
    if endpoint == "photo":
        body = r.json()
        assert body["image_width"] == 800
        assert [f["face_id"] for f in body["faces"]] == [DATA[_own(prefix)]["face"]]


# ---------------------------------------------------------------------------
# P1/P2: foreign photo
# ---------------------------------------------------------------------------
FOREIGN = [("", "b_only", "b_only"), ("/c/rhodes", "b_only", "b_only"), ("/c/fox-family", "a_only", "a_only")]


@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
@pytest.mark.parametrize("prefix,pid,key", FOREIGN)
def test_foreign_photo_is_404_and_leaks_nothing(env, prefix, pid, key, endpoint):
    _assert_control(env, prefix, endpoint)
    _assert_clean_404(env.get(_url(prefix, endpoint, pid)), [key])


# ---------------------------------------------------------------------------
# P3: ambiguous duplicate registration is visible in neither archive
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
@pytest.mark.parametrize("pid", ["inbox_shared", "hash_shared"])
@pytest.mark.parametrize("prefix", PREFIXES)
def test_ambiguous_duplicate_is_404_in_both_archives(env, prefix, pid, endpoint):
    _assert_control(env, prefix, endpoint)
    _assert_clean_404(env.get(_url(prefix, endpoint, pid)), ["shared"])


# ---------------------------------------------------------------------------
# Unknown vs foreign are indistinguishable by status
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
@pytest.mark.parametrize("prefix", ["", "/c/rhodes"])
def test_unknown_and_foreign_both_404(env, prefix, endpoint):
    _assert_control(env, prefix, endpoint)
    unknown = env.get(_url(prefix, endpoint, "no_such_photo"))
    foreign = env.get(_url(prefix, endpoint, "b_only"))
    assert unknown.status_code == foreign.status_code == 404


# ---------------------------------------------------------------------------
# P4: unavailable authorization state denies everything, including the own photo
# ---------------------------------------------------------------------------
def _break_registry(main, monkeypatch):
    def broken():
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(main, "load_photo_registry", broken)


def _break_alias_flag(main, monkeypatch):
    monkeypatch.setattr(main, "_photo_alias_build_failed", True)


def _break_building(main, monkeypatch):
    monkeypatch.setattr(main, "_photo_cache_building", True)


FAILURES = {"registry_raises": _break_registry, "alias_build_failed": _break_alias_flag,
            "cache_building": _break_building}


@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
@pytest.mark.parametrize("failure", list(FAILURES))
@pytest.mark.parametrize("prefix", PREFIXES)
def test_unavailable_authorization_state_denies_own_photo(env, monkeypatch, prefix, failure, endpoint):
    from app import main

    _assert_control(env, prefix, endpoint)  # healthy state serves it
    FAILURES[failure](main, monkeypatch)
    r = env.get(_url(prefix, endpoint, _own(prefix)))
    _assert_clean_404(r, [_own(prefix)])


# Additional matrix controls. Keep all original P1-P4 cases above unchanged.
@pytest.mark.parametrize("prefix,pid,key", FOREIGN)
@pytest.mark.parametrize("endpoint", list(ENDPOINTS))
def test_photo_api_opaque_denials_and_head(env, prefix, pid, key, endpoint):
    _assert_control(env, prefix, endpoint)
    own = _url(prefix, endpoint, _own(prefix))
    foreign = _url(prefix, endpoint, pid)
    absent = _url(prefix, endpoint, "no_such_photo")
    assert env.head(own, follow_redirects=False).status_code == 200
    for fetch in (env.head, env.get):
        blocked = fetch(foreign, follow_redirects=False)
        missing = fetch(absent, follow_redirects=False)
        _assert_clean_404(blocked, [key])
        assert missing.status_code == 404
        assert blocked.content == missing.content
        assert pid not in blocked.text
        for header in ("location", "hx-redirect", "hx-location", "etag", "last-modified", "content-disposition"):
            assert header not in blocked.headers


@pytest.mark.parametrize("failure", list(FAILURES))
@pytest.mark.parametrize("prefix", PREFIXES)
def test_photo_api_recovers_after_registry_or_alias_outage(env, monkeypatch, prefix, failure):
    from app import main

    _assert_control(env, prefix, "photo")
    with monkeypatch.context() as broken:
        FAILURES[failure](main, broken)
        denied = env.get(_url(prefix, "photo", _own(prefix)), follow_redirects=False)
    _assert_control(env, prefix, "photo")
    _assert_clean_404(denied, [_own(prefix)])


@pytest.mark.parametrize("prefix,pid,key", FOREIGN)
def test_media_group_protects_back_and_group_id(env, prefix, pid, key):
    from app import main

    for photo_id in ("a_only", "b_only"):
        main._photo_cache[photo_id].update(media_group_id=f"group-{photo_id}", back_image=f"reverse-{photo_id}.jpg")
    own = _own(prefix)
    body = _assert_control(env, prefix, "media").json()
    assert body["group_id"] == f"group-{own}"
    assert any(item["role"] == "back" and f"reverse-{own}.jpg" in item["url"] for item in body["items"])
    denied = env.get(_url(prefix, "media", pid), follow_redirects=False)
    _assert_clean_404(denied, [key])
    assert f"group-{pid}" not in denied.text
    assert f"reverse-{pid}.jpg" not in denied.text
