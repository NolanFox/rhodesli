"""Cross-archive alias collision (photo-intel phase-2 audit P1-3).

The same image file registered in two archives under different IDs: archive A holds the
inbox row ``inbox_shared`` (aliased by filename hash to cache ID ``hash_shared``), archive B holds
the row whose registry ID IS ``hash_shared``. The displayed cache entry's metadata is ambiguous,
so neither archive may show it through the other's row. Each archive's unambiguous photo is a
control proving the views are not simply empty.
"""

import re
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from core.photo_registry import PhotoRegistry

A = {"id": "a-id", "slug": "rhodes", "name": "Archive A"}
B = {"id": "b-id", "slug": "fox-family", "name": "Archive B"}
SCOPES = {"a-id": {"inbox_shared", "a_only"}, "b-id": {"hash_shared", "b_only"}}


def _by_slug(slug):
    return {"rhodes": A, "fox-family": B}.get(slug)


def _scope(community):
    return set(SCOPES[community["id"]]) if community else None


@pytest.fixture
def collision(monkeypatch):
    from app import event_routes, main

    cache = {
        "hash_shared": {"photo_id": "hash_shared", "filename": "shared.jpg", "collection": "B Secret Album",
                        "faces": [], "width": 800, "height": 600},
        "a_only": {"photo_id": "a_only", "filename": "a_only.jpg", "collection": "A Album", "faces": [],
                   "width": 800, "height": 600},
        "b_only": {"photo_id": "b_only", "filename": "b_only.jpg", "collection": "B Album", "faces": [],
                   "width": 800, "height": 600},
    }
    reg = PhotoRegistry()
    reg.register_face("inbox_shared", "shared.jpg", "f-a")
    reg.register_face("hash_shared", "shared.jpg", "f-b")
    reg.register_face("a_only", "a_only.jpg", "f-ao")
    reg.register_face("b_only", "b_only.jpg", "f-bo")
    docs = [
        {"photo_id": "inbox_shared", "cache_photo_id": "hash_shared", "best_year_estimate": 1925},
        {"photo_id": "hash_shared", "best_year_estimate": 1925},
        {"photo_id": "a_only", "best_year_estimate": 1935},
        {"photo_id": "b_only", "best_year_estimate": 1945},
    ]

    class FakeRegistry:
        def list_identities(self, *a, **k):
            return []

        def get_identity(self, _):
            raise KeyError

    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox_shared": "hash_shared"})
    monkeypatch.setattr(main, "load_registry", lambda: FakeRegistry())
    monkeypatch.setattr(main, "load_photo_registry", lambda: reg)
    monkeypatch.setattr(main, "get_crop_files", lambda: set())
    monkeypatch.setattr(main, "get_identity_for_face", lambda *a, **k: None)
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "_load_context_events", lambda: [])
    monkeypatch.setattr(main, "_get_decade_counts", lambda: {})
    monkeypatch.setattr(main, "_get_tag_counts", lambda: {})
    monkeypatch.setattr(main, "_get_date_badge", lambda _p: ("c. 1930s", "high", "Estimated"))
    monkeypatch.setattr(event_routes, "list_events", lambda: [])
    with (
        patch("app.supabase_data.get_community_by_slug", side_effect=_by_slug),
        patch("app.main._get_community_photo_ids", side_effect=_scope),
    ):
        yield TestClient(app_instance())


def app_instance():
    from app.main import app

    return app


def _shown(html):
    return set(re.findall(r"(hash_shared|a_only|b_only|shared\.jpg|a_only\.jpg|b_only\.jpg)", html))


@pytest.mark.parametrize("path", ["/c/{slug}/photos", "/c/{slug}/api/photos/more?page=1", "/c/{slug}/timeline?context=off",
                                  "/c/{slug}/api/timeline/more?offset=0&context=off"])
def test_ambiguous_shared_file_is_hidden_from_both_archives(collision, path):
    a = collision.get(path.format(slug="rhodes"), headers={"HX-Request": "true"}).text
    b = collision.get(path.format(slug="fox-family"), headers={"HX-Request": "true"}).text
    assert "hash_shared" not in a and "shared.jpg" not in a.replace("a_only.jpg", "").replace("b_only.jpg", "")
    assert "hash_shared" not in b and "shared.jpg" not in b.replace("a_only.jpg", "").replace("b_only.jpg", "")
    assert "B Secret Album" not in a


def test_controls_render_each_archives_own_photo(collision):
    """Non-vacuity: the unambiguous photo of each archive still appears on both full pages."""
    a = collision.get("/c/rhodes/photos").text + collision.get("/c/rhodes/timeline?context=off").text
    b = collision.get("/c/fox-family/photos").text + collision.get("/c/fox-family/timeline?context=off").text
    assert "a_only" in a and "b_only" not in a
    assert "b_only" in b and "a_only" not in b


def test_helper_requires_every_row_in_scope():
    from app.main import _cache_photo_in_scope

    rows = {"hash_shared": {"inbox_shared", "hash_shared"}, "c1": {"inbox_1"}}
    assert not _cache_photo_in_scope("hash_shared", {"inbox_shared"}, rows)
    assert not _cache_photo_in_scope("hash_shared", {"hash_shared"}, rows)
    assert _cache_photo_in_scope("hash_shared", {"hash_shared", "inbox_shared"}, rows)
    assert _cache_photo_in_scope("c1", {"inbox_1"}, rows)
    assert _cache_photo_in_scope("x", {"x"}, rows) and not _cache_photo_in_scope("x", {"y"}, rows)


@pytest.mark.parametrize("path", ["/c/rhodes/photos", "/c/rhodes/api/photos/more?page=1", "/api/photos/more?page=1", "/photos"])
def test_registry_failure_fails_closed(collision, monkeypatch, path):
    """If the photo registry cannot be loaded, the alias map is partial: deny, do not leak."""
    from app import main

    def broken():
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(main, "load_photo_registry", broken)
    html = collision.get(path, headers={"HX-Request": "true"}).text
    assert "hash_shared" not in html and "B Secret Album" not in html


def test_alias_build_failure_flag_denies(collision, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "_photo_alias_build_failed", True)
    assert main._cache_registry_rows() is None
    assert not main._cache_photo_in_scope("a_only", {"a_only"}, None)


@pytest.mark.parametrize(
    "path,visible",
    [
        ("/c/rhodes/photo/a_only/partial", True),  # control: own photo
        ("/c/fox-family/photo/b_only/partial", True),  # control: own photo
        ("/c/rhodes/photo/b_only/partial", False),  # other archive's photo
        ("/photo/b_only/partial", False),  # root URL = default archive
        ("/c/rhodes/photo/inbox_shared/partial", False),  # ambiguous duplicate registration
        ("/c/fox-family/photo/hash_shared/partial", False),
    ],
)
def test_photo_modal_is_archive_scoped(collision, path, visible):
    r = collision.get(path, headers={"HX-Request": "true"})
    if visible:
        assert r.status_code == 200
    else:
        assert r.status_code == 404 and "B Secret Album" not in r.text


@pytest.mark.parametrize("path", ["/c/rhodes/photo/b_only", "/c/rhodes/photo/inbox_shared", "/photo/b_only"])
def test_photo_page_is_archive_scoped(collision, path):
    r = collision.get(path)
    assert r.status_code == 404 and "B Secret Album" not in r.text


def test_photo_page_control_renders(collision):
    assert collision.get("/c/rhodes/photo/a_only").status_code == 200


@pytest.mark.parametrize("path", ["/c/rhodes/photo/b_only/download", "/c/rhodes/photo/inbox_shared/download"])
def test_photo_download_is_archive_scoped(collision, path):
    r = collision.get(path)
    assert r.status_code == 404 and r.text == "Photo not found"  # refused before any file lookup


def test_cache_rebuild_in_progress_denies(collision, monkeypatch):
    """Requests can see the photo cache before its aliases exist; scoped checks must deny meanwhile."""
    from app import main

    monkeypatch.setattr(main, "_photo_cache_building", True)
    assert main._cache_registry_rows() is None
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "_photo_id_aliases", None)
    assert main._cache_registry_rows() is None


def test_modal_never_links_another_archives_photo(collision):
    html = collision.get("/c/rhodes/photo/a_only/partial?prev_id=b_only&next_id=hash_shared",
                         headers={"HX-Request": "true"}).text
    assert "b_only" not in html and "hash_shared" not in html


def test_photo_page_collection_arrows_stay_in_archive(collision, monkeypatch):
    from app import main

    for pid in ("a_only", "b_only"):
        main._photo_cache[pid]["collection"] = "Shared Album"
    html = collision.get("/c/rhodes/photo/a_only").text
    assert "/photo/b_only" not in html



def test_failed_cache_build_is_discarded(monkeypatch):
    from app import main

    monkeypatch.setattr(main, "_photo_cache", None)
    monkeypatch.setattr(main, "_photo_cache_building", False)

    def broken_build():
        main._photo_cache = {"x": {}}
        main._photo_cache_building = True
        raise RuntimeError("build failed after publication")

    monkeypatch.setattr(main, "_build_caches_impl", broken_build)
    with pytest.raises(RuntimeError):
        main._build_caches()
    assert main._photo_cache is None and main._photo_cache_building is False


def test_admin_sequence_page_arrows_stay_in_archive(collision):
    from app import main

    for pid in ("a_only", "b_only"):
        main._photo_cache[pid]["collection"] = "Shared Album"
    html = collision.get("/c/rhodes/photo/a_only?seq=1").text
    assert "/photo/b_only" not in html


def test_build_lock_is_reentrant_and_leftover_failed_state_is_rebuilt(monkeypatch):
    from app import main

    assert type(main._cache_lock).__name__ == "RLock"
    calls = []

    def ok_build():
        calls.append(1)
        main._photo_cache = {"fresh": {}}
        main._photo_cache_building = False

    monkeypatch.setattr(main, "_photo_cache", {"half": {}})
    monkeypatch.setattr(main, "_photo_cache_building", True)  # leftover of a failed build
    monkeypatch.setattr(main, "_build_caches_impl", ok_build)
    main._build_caches()
    assert calls and main._photo_cache == {"fresh": {}}
