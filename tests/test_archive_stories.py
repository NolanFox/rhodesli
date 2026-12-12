"""Synthetic HTTP checks for the pending family story route and its existing readers."""

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.fixture_supabase import FixtureClient, FixtureQuery
from tests.test_archive_contract_people import A, ARCHIVES, B, SCOPES, synthetic_archive


@pytest.fixture
def stories(monkeypatch, tmp_path):
    from app import auth, engagement_routes, main, notification_routes, person_routes, supabase_data

    db = FixtureClient(tmp_path)
    client = synthetic_archive(monkeypatch, tmp_path, db)
    state = SimpleNamespace(client=client, rows=db.store.rows("annotations"), user=None)
    for module in (auth, main, person_routes):
        monkeypatch.setattr(module, "get_current_user", lambda sess: state.user)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_load_pending_uploads", lambda: {"uploads": {}})
    monkeypatch.setattr(person_routes, "get_supabase_client", lambda: db)
    monkeypatch.setattr(person_routes, "_comment_rate_limit", {})
    monkeypatch.setattr(engagement_routes, "_annotations_cache", None)
    forbidden = Mock()
    for module, name in (
        (main, "_load_person_comments"),
        (main, "_save_person_comments"),
        (main, "_save_annotations"),
        (main, "save_registry"),
        (supabase_data, "sync_person_comment"),
        (notification_routes, "_create_notification"),
        (notification_routes, "_fire_notification_email"),
    ):
        monkeypatch.setattr(module, name, forbidden)
    yield state
    forbidden.assert_not_called()
    assert not db.store.rows("person_comments") and not db.store.rows("notifications")
    assert not (tmp_path / "annotations.json").exists()


def _url(prefix, target):
    return f"{prefix}/api/person/{target}/comment"


def _denied(response):
    assert response.status_code == 404 and response.content == b""
    assert "location" not in response.headers and "no-store" in response.headers["cache-control"]


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_guest_story_requires_an_owned_public_target(stories, prefix, own, foreign):
    from app import main

    client = stories.client
    registry = main.load_registry()
    before = deepcopy(registry._identities)
    target = f"ident-{own}"
    for invalid in (f"ident-{foreign}", "missing", "ident-dup", f"unknown-{own}", f"merged-{own}"):
        _denied(client.post(_url(prefix, invalid), data={"text": "Private story"}))
    assert not stories.rows

    form = {"person_id": target, "text": "  Private story  ", "author": "  Guest marker  "}
    result = client.post(_url(prefix, target), data=form)
    assert result.status_code == 200 and "pending review" in result.text
    assert "no-store" in result.headers["cache-control"]
    assert all(marker not in result.text for marker in ("Guest marker", "Private story", target))
    (row,) = stories.rows
    data = row["data"]
    assert row["status"] == data["status"] == "pending_unverified"
    assert row["type"] == data["type"] == "story"
    assert row["identity_id"] == data["target_id"] == target and data["target_type"] == "identity"
    assert row["annotation_id"] == data["annotation_id"] and data["annotation_id"] not in result.text
    assert data["community_id"] == own + "-id" and data["community_slug"] == (A if own == "a" else B)["slug"]
    assert data["value"] == "Private story" and data["author"] == "Guest marker"
    assert data["submitted_by"] == "anonymous" and "user_id" not in data and not data["reviewed_at"]
    assert registry._identities == before
    for path in ("/activity", f"/person/{target}", f"/person/{target}/photos"):
        page = client.get(prefix + path)
        assert page.status_code == 200 and "Private story" not in page.text and "Guest marker" not in page.text
    _denied(client.post(_url(prefix, target) + "/missing/hide"))


@pytest.mark.parametrize("admin", [False, True])
def test_shared_person_does_not_share_stories_across_archives_or_accounts(stories, admin):
    from app import auth, main

    client = stories.client
    stories.user = auth.User(id="writer", email="writer@example.test", is_admin=admin)
    other = "/c/fox-family"
    target = "ident-joint"
    # Warm the real annotation loader, then ensure the second post cannot overwrite the first.
    assert client.get("/my-contributions").status_code == 200
    for prefix, text in ((other, "Other private story"), ("", "Local private story")):
        result = client.post(_url(prefix, target), data={"text": text})
        assert result.status_code == 200 and "pending review" in result.text
        assert all(s not in result.text for s in (text, "Other private story", stories.user.email))
    first, second = stories.rows
    assert first["data"]["community_id"] == B["id"] and first["data"]["value"] == "Other private story"
    assert second["data"]["community_id"] == A["id"] and second["data"]["value"] == "Local private story"
    for row in stories.rows:
        assert row["status"] == row["data"]["status"] == "pending"
        assert row["data"]["user_id"] == stories.user.id and row["data"]["submitted_by"] == stories.user.email
    for prefix, expected, hidden in (
        ("/c/rhodes", "Local private story", "Other private story"),
        (other, "Other private story", "Local private story"),
    ):
        page = client.get(prefix + "/my-contributions")
        assert page.status_code == 200 and expected in page.text and hidden not in page.text
        for path in ("/activity", "/person/" + target):
            public = client.get(prefix + path)
            assert public.status_code == 200 and expected not in public.text and hidden not in public.text
    stories.user = auth.User(id="different", email=stories.user.email)
    other_account = client.get("/my-contributions")
    assert other_account.status_code == 200 and "Local private story" not in other_account.text

    # Only a separate review can make an annotation appear on the public activity feed.
    first["data"]["status"] = first["status"] = "approved"
    main._invalidate_annotations_cache()
    assert "Other private story" in client.get(other + "/activity").text
    assert "Other private story" not in client.get("/activity").text


def test_transfer_blocks_warm_write_and_cold_read(stories, monkeypatch):
    from app import auth, main, supabase_data

    stories.user = auth.User(id="writer", email="writer@example.test")
    client = stories.client
    url = _url("", "ident-a")
    assert client.post(url, data={"text": "Before transfer"}).status_code == 200
    assert "Before transfer" in client.get("/my-contributions").text
    owners = {A["id"]: [], B["id"]: [*SCOPES[B["id"]], "a_only"]}
    monkeypatch.setattr(supabase_data, "load_photos_for_community", owners.get)
    _denied(client.post(url, data={"text": "Stale submission"}))
    assert len(stories.rows) == 1
    # The failed submission must retire the stale membership for the next reader.
    warm = client.get("/my-contributions")
    assert warm.status_code == 200 and "Before transfer" not in warm.text
    main._invalidate_annotations_cache()
    for prefix in ("", "/c/fox-family"):
        page = client.get(prefix + "/my-contributions")
        assert page.status_code == 200 and "Before transfer" not in page.text
    assert client.post("/c/fox-family" + url, data={"text": "After transfer"}).status_code == 200
    assert [row["data"]["community_id"] for row in stories.rows] == [A["id"], B["id"]]


@pytest.mark.parametrize("failure", ["membership", "registry", "generation", "store", "unacknowledged", "rollback"])
def test_unavailable_or_invalidated_story_is_never_acknowledged(stories, monkeypatch, failure):
    from app import archive_scope, main, supabase_data

    def unavailable(*args):
        raise RuntimeError("Private diagnostic")

    assert stories.client.get("/person/ident-a").status_code == 200
    if failure == "membership":
        monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: None)
    elif failure == "registry":
        monkeypatch.setattr(main, "load_registry", unavailable)
    elif failure == "generation":

        def invalidate(cid):
            archive_scope.invalidate()
            return list(SCOPES[cid])

        monkeypatch.setattr(supabase_data, "load_photos_for_community", invalidate)
    elif failure == "store":
        monkeypatch.setattr(FixtureQuery, "insert", unavailable)
    elif failure == "unacknowledged":
        empty = SimpleNamespace(execute=lambda: SimpleNamespace(data=[]))
        monkeypatch.setattr(FixtureQuery, "insert", lambda self, row: empty)
    else:
        monkeypatch.setattr(main, "DATA_SOURCE", "json")
    _denied(stories.client.post(_url("", "ident-a"), data={"text": "Private marker"}))
    assert not stories.rows


def test_public_status_and_anchor_are_rechecked(stories, monkeypatch):
    from app import main

    person = main.load_registry()._identities["ident-a"]
    for change in (
        {"state": "CONTESTED"},
        {"name": "Unidentified Person 1"},
        {"anchor_ids": [], "candidate_ids": person["anchor_ids"]},
    ):
        with monkeypatch.context() as patch:
            for key, value in change.items():
                patch.setitem(person, key, value)
            _denied(stories.client.post(_url("", "ident-a"), data={"text": "Private marker"}))
    assert not stories.rows


def test_story_form_rejects_ambiguous_bindings_and_status_overrides(stories):
    url = _url("", "ident-a")
    form = {"text": "Private marker"}
    for data in (
        {},
        {"text": "  "},
        {"text": "x" * 10001},
        dict(form, author="x" * 201),
        {"text": ["one", "two"]},
        dict(form, person_id="ident-joint"),
        dict(form, community_id=B["id"]),
        dict(form, status="approved"),
        dict(form, submitted_by="forged"),
        dict(form, annotation_type="caption"),
        dict(form, target_id="ident-b"),
    ):
        _denied(stories.client.post(url, data=data))
    for headers in (
        {"Cookie": "text=override"},
        {"Author": "override"},
        {"Person-Id": "ident-joint"},
        {"Origin": "https://unrelated.example.test"},
    ):
        _denied(stories.client.post(url, headers=headers, data=form))
    _denied(stories.client.post(url + "?text=override", data=form))
    _denied(stories.client.post(url, json=form))
    _denied(stories.client.post(url, files={"text": ("story.txt", b"Private marker")}))
    assert not stories.rows


def test_rate_limit_is_per_archive(stories):
    client = stories.client
    url = _url("", "ident-joint")
    for _ in range(5):
        assert client.post(url, data={"text": "Local marker"}).status_code == 200
    limited = client.post(url, data={"text": "Private marker"})
    assert limited.status_code == 429 and "Private marker" not in limited.text
    assert client.post("/c/fox-family" + url, data={"text": "Other marker"}).status_code == 200
    assert len(stories.rows) == 6


def test_offline_preview_cannot_publish_or_claim_success(stories, monkeypatch):
    from app import browse_routes, main, supabase_data

    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(browse_routes, "_scope_is_configured", lambda: False)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda community: None)
    result = stories.client.post(_url("", "ident-a"), data={"text": "Private marker"})
    assert "Nothing was saved" in result.text and "Private marker" not in result.text
    assert not stories.rows
