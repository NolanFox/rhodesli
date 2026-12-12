"""Read-only account pages require both the session owner and archive evidence."""

import html
import json
import re
from types import SimpleNamespace
from uuid import UUID

import pytest

from tests.test_archive_contract_events import _EventDB, _Query
from tests.test_archive_contract_people import ARCHIVES, synthetic_archive


class _AccountDB(_EventDB):
    def table(self, table):
        query = super().table(table)
        if table == "annotations":
            # Model the status column on legacy fixture rows, retaining explicit overrides.
            query.rows = [dict({"status": row["data"].get("status")}, **row) for row in query.rows]
        return query


@pytest.fixture
def account(monkeypatch, tmp_path):
    from app import auth, engagement_routes, main, notification_routes

    db = _AccountDB()
    db.rows.update(notifications=[], annotations=[])
    client = synthetic_archive(monkeypatch, tmp_path, db)
    user = auth.User(id="viewer", email="viewer@example.test")
    state = SimpleNamespace(client=client, user=user, db=db, uploads={})
    for module in (auth, main, notification_routes):
        monkeypatch.setattr(module, "get_current_user", lambda sess: state.user)
        monkeypatch.setattr(module, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(notification_routes, "get_supabase_client", lambda: db)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(engagement_routes, "_annotations_cache", None)
    monkeypatch.setattr(main, "_load_pending_uploads", lambda: {"uploads": state.uploads})
    return state


def _notice(marker, **fields):
    return {
        "id": marker,
        "title": f"Title {marker}",
        "body": f"Body {marker}",
        "created_at": "2020-01-01T00:00:00Z",
        "user_id": "viewer",
        "is_read": False,
        "identity_id": None,
        "photo_id": None,
        **fields,
    }


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_only_account_and_archive_notifications_and_badges(account, monkeypatch, prefix, own, foreign):
    pid, iid = f"{own}_only", f"ident-{own}"
    other_pid, other_iid = f"{foreign}_only", f"ident-{foreign}"
    account.db.rows["notifications"] = [
        _notice("photo", photo_id=pid),
        _notice("person", identity_id=iid, is_read=True),
        _notice("joint", identity_id="ident-joint", photo_id=pid),
        _notice("hidden-person", identity_id=other_iid),
        _notice("hidden-photo", photo_id=other_pid),
        _notice("hidden-mixed", identity_id=other_iid, photo_id=pid),
        _notice("hidden-other-link", identity_id=iid, photo_id=other_pid),
        _notice("hidden-archive", community_id=f"{foreign}-id", photo_id=pid),
        _notice("hidden-shared", identity_id="ident-joint"),
        _notice("hidden-ambiguous", photo_id="inbox_shared"),
        _notice("hidden-missing"),
        _notice("hidden-user", user_id="other", photo_id=pid),
        _notice("hidden-unowned", user_id=None, photo_id=pid),
    ]
    # Even a loader that returns someone else's rows cannot authorize those rows.
    original = _Query.eq

    def eq(query, key, value):
        if key == "user_id":
            assert value == account.user.id
            return query
        return original(query, key, value)

    monkeypatch.setattr(_Query, "eq", eq)
    dest = prefix if own == "b" else ""
    page = account.client.get(prefix + "/notifications")
    assert page.status_code == 200
    assert "2 unread" in page.text and "Title person" in page.text and "Body photo" in page.text
    for path in (f"/person/{iid}", f"/photo/{pid}", "/person/ident-joint", "/my-contributions"):
        assert f'href="{dest}{path}"' in page.text
    for token in ("Title hidden-", "Body hidden-", "notif-hidden-", other_pid, other_iid, "inbox_shared"):
        assert token not in page.text
    for token in ("hx-post=", "Mark all as read", "Load more"):
        assert token not in page.text
    for suffix, badge in (("", "notification-badge"), ("?target=sidebar", "notification-badge-sidebar")):
        response = account.client.get(prefix + "/api/notifications/count" + suffix)
        assert response.status_code == 200 and f'id="{badge}"' in response.text
        assert re.search(r">\s*2\s*</span>", response.text)


def test_same_admin_changing_archives_does_not_carry_over_badges_or_links(account):
    account.user.is_admin = True
    account.db.rows["notifications"] = [_notice("private", photo_id="a_only")]
    assert "Title private" in account.client.get("/notifications").text
    empty = account.client.get("/c/fox-family/notifications")
    assert "No notifications yet" in empty.text
    for marker in ("Title private", "a_only", " unread", "admin-bar", 'hx-get="/api/notifications/count'):
        assert marker not in empty.text
    assert "hidden" in account.client.get("/c/fox-family/api/notifications/count").text
    assert "Title private" in account.client.get("/c/rhodes/notifications").text


def test_authorized_inbox_stem_is_one_url_segment(account, monkeypatch):
    from app import main, supabase_data

    pid = "inbox_fixture_0_scan.2#front?copy"
    main.load_photo_registry().register_photo(pid, "scan.jpg")
    main._photo_cache[pid] = {"filename": "scan.jpg", "faces": []}
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: [pid])
    account.db.rows["notifications"] = [_notice("scan", photo_id=pid)]
    page = account.client.get("/c/fox-family/notifications")
    assert 'href="/c/fox-family/photo/inbox_fixture_0_scan.2%23front%3Fcopy"' in page.text


@pytest.mark.parametrize("n", [20, 21])
def test_foreign_rows_do_not_consume_offsets_or_trigger_load_more(account, n):
    account.db.cap = 7
    account.db.rows["notifications"] = [
        *[_notice(f"foreign-{i:02}", photo_id="a_only") for i in range(25)],
        *[_notice(f"owned-{i:02}", photo_id="b_only") for i in range(n)],
        _notice("trailing-foreign", photo_id="a_only"),
    ]
    url = "/c/fox-family/notifications"
    first = account.client.get(url)
    assert first.status_code == 200 and f"{n} unread" in first.text
    assert first.text.count("Title owned-") == 20 and "owned-20" not in first.text
    assert "foreign-" not in first.text and "trailing-foreign" not in first.text
    more = url + "?offset=20&partial=1"
    assert (f'hx-get="{more}"' in html.unescape(first.text)) == (n == 21)
    last = account.client.get(more, headers={"HX-Request": "true"})
    assert last.status_code == 200 and last.text.count("Title owned-") == n - 20
    if n == 21:
        assert "Title owned-20" in last.text and 'href="/c/fox-family/photo/b_only"' in last.text
    for token in ("foreign", "Load more", "hx-post=", "Mark all as read"):
        assert token not in last.text
    badge = account.client.get("/c/fox-family/api/notifications/count")
    assert re.search(rf">\s*{n}\s*</span>", badge.text)


@pytest.mark.parametrize("failure", ["broken", "no_count"])
def test_unverifiable_notification_pages_fail_closed(account, failure):
    account.db.rows["notifications"] = [_notice("unverified", photo_id="a_only")]
    getattr(account.db, failure).add("notifications")
    page = account.client.get("/notifications")
    assert "No notifications yet" in page.text and "unverified" not in page.text
    assert "hidden" in account.client.get("/api/notifications/count").text


def _annotation(marker, **fields):
    data = dict(type="caption", value=marker, submitted_by="viewer@example.test", status="pending")
    data.update(fields)
    return {"annotation_id": marker, "data": data}


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_contributions_enforce_explicit_owner_and_legacy_target_before_totals(account, prefix, own, foreign):
    cid, other = f"{own}-id", f"{foreign}-id"
    photo = dict(target_type="photo", target_id=f"{own}_only")
    person = dict(target_type="identity", target_id=f"ident-{own}")
    shared = dict(target_type="identity", target_id="ident-joint")
    account.db.rows["annotations"] = [
        _annotation("own-caption", **photo),
        _annotation("own-person", **person),
        _annotation("own-explicit", **shared, community_id=cid, status="approved"),
        _annotation("excluded-other-account", **photo, submitted_by="other@example.test"),
        _annotation("excluded-conflict", **photo, community_id=other),
        _annotation("excluded-null", **photo, community_id=None),
        _annotation("excluded-shared", **shared),
        _annotation("excluded-ambiguous", target_type="identity", target_id="ident-dup"),
        _annotation("excluded-person", target_type="identity", target_id=f"ident-{foreign}"),
        _annotation("excluded-photo", target_type="photo", target_id=f"{foreign}_only", community_id=cid),
        _annotation("excluded-untyped", target_id=f"{own}_only"),
        _annotation("excluded-missing"),
        _annotation(
            "excluded-pair",
            **person,
            type="merge_suggestion",
            value=json.dumps({"source_id": f"ident-{foreign}", "target_id": person["target_id"]}),
        ),
    ]
    email = account.user.email
    account.uploads.update(
        local=dict(source="own-upload", community_id=cid, uploader_email=email),
        legacy=dict(source="own-legacy", community_id=cid, uploaded_by=email),
        wrong=dict(source="excluded-user", community_id=cid, uploader_email="other@example.test"),
        conflict=dict(
            source="excluded-owners", community_id=cid, uploaded_by=email, uploader_email="other@example.test"
        ),
        foreign=dict(source="excluded-archive", community_id=other, uploader_email=email),
        missing=dict(source="excluded-files", uploader_email=email, files=[f"fixture-{own}_only.jpg"]),
    )
    response = account.client.get(prefix + "/my-contributions")
    assert response.status_code == 200
    for marker in ("own-caption", "own-person", "own-explicit", "own-upload", "own-legacy"):
        assert marker in response.text
    assert "excluded-" not in response.text and f"ident-{foreign}" not in response.text
    assert re.findall(r"<p[^>]*>\s*(\d+)\s*</p>", response.text) == ["3", "1", "2", "2"]


@pytest.mark.parametrize("uid", [None, "", str(UUID(int=0))])
def test_no_account_cannot_read_any_history(account, uid):
    if uid is None:
        account.user = None
    else:
        account.user.id = uid
    for path in ("/notifications", "/notifications?partial=1", "/api/notifications/count"):
        assert account.client.get("/c/fox-family" + path).status_code == 401
    response = account.client.get("/c/fox-family/my-contributions")
    assert response.status_code == 303 and response.headers["location"] == "/login"


def test_open_local_reads_keep_existing_behavior(account, monkeypatch):
    from app import archive_scope, browse_routes, supabase_data

    monkeypatch.setattr(browse_routes, "_scope_is_configured", lambda: False)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: None)
    monkeypatch.setattr(archive_scope, "current_scope", lambda: archive_scope.ArchiveScope(None, None))
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: None)
    account.db.rows["notifications"] = [_notice("local")]
    account.uploads["job"] = dict(source="Local upload", uploader_email=account.user.email)
    page = account.client.get("/notifications")
    assert "Title local" in page.text and "Mark all as read" in page.text
    assert "Local upload" in account.client.get("/my-contributions").text
