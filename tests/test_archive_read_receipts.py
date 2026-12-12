"""Synthetic receipt controls. HTTP cases exercise the installed archive policy."""

import html
import re
from uuid import UUID

import pytest
from fasthtml.common import to_xml

from app.fixture_supabase import FixtureClient, FixtureQuery
from tests.test_archive_account import _notice, account
from tests.test_archive_contract_people import A, ARCHIVES, SCOPES

ONE = "/api/notifications/focus/read"
ALL = "/api/notifications/mark-all-read"


@pytest.fixture
def inbox(account, monkeypatch, tmp_path):
    from app import notification_routes

    db = FixtureClient(tmp_path)
    account.rows = db.store.rows("notifications")
    account.writes = []
    account.before_update = account.after_update = account.after_select = None
    execute = FixtureQuery.execute

    def observe(query):
        if query._op == "update":
            assert query._table == "notifications" and query._payload == {"is_read": True}
            if account.before_update:
                account.before_update()
            # Match the current rows, independently of the copies returned on select.
            account.writes.append([row["id"] for row in query._matching(account.rows)])
        result = execute(query)
        if query._op == "update" and account.after_update:
            account.after_update(result)
        if query._op == "select":
            result.data = result.data[:3]  # Short pages even when a larger range was requested.
            if account.after_select:
                account.after_select(result)
        return result

    monkeypatch.setattr(FixtureQuery, "execute", observe)
    monkeypatch.setattr(notification_routes, "get_supabase_client", lambda: db)
    return account


@pytest.fixture
def handler(inbox):
    """Exercise the handler independently of route admission, with a real request snapshot."""
    from app import archive_scope, notification_routes

    token = archive_scope._active.set(archive_scope.ArchiveScope(A, SCOPES[A["id"]]))
    try:
        yield lambda path: notification_routes._receipt_response({}, notification_id="focus" if path == ONE else None)
    finally:
        archive_scope._active.reset(token)


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_http_one_is_idempotent_and_keeps_links_and_badges_local(inbox, prefix, own, foreign):
    inbox.rows.extend(
        [
            _notice("focus", photo_id=f"{own}_only"),
            _notice("remaining", photo_id=f"{own}_only"),
            _notice("hidden", photo_id=f"{foreign}_only"),
            _notice("other-account", user_id="other", photo_id=f"{own}_only"),
        ]
    )
    for marker in ("hidden", "other-account", "missing"):
        denied = inbox.client.post(f"{prefix}/api/notifications/{marker}/read")
        assert denied.status_code == 404 and "Title " not in denied.text
    for _ in range(2):
        response = inbox.client.post(prefix + ONE, headers={"HX-Request": "true"})
        assert response.status_code == 200 and "Title focus" in response.text
        dest = prefix if own == "b" else ""
        assert f'href="{dest}/photo/{own}_only"' in response.text
        for key in ("Title remaining", "Title hidden", "Title other-account", "hx-post="):
            assert key not in response.text
    assert inbox.writes == [["focus"]]
    assert [r["is_read"] for r in inbox.rows] == [True, False, False, False]
    for suffix in ("", "?target=sidebar"):
        badge = inbox.client.get(prefix + "/api/notifications/count" + suffix)
        assert re.search(r">\s*1\s*</span>", badge.text)


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_http_mark_all_filters_before_paging_and_writing(inbox, prefix, own, foreign):
    inbox.rows.extend(
        [
            _notice("excluded-photo", photo_id=f"{foreign}_only"),
            _notice("excluded-user", photo_id=f"{own}_only", user_id="other"),
            _notice("excluded-person", photo_id=f"{own}_only", identity_id=f"ident-{foreign}"),
            _notice("excluded-mixed", photo_id=f"{foreign}_only", identity_id=f"ident-{own}"),
            _notice("excluded-shared", identity_id="ident-joint"),
            _notice("excluded-conflict", photo_id=f"{own}_only", community_id=f"{foreign}-id"),
            _notice("excluded-ambiguous", photo_id="inbox_shared"),
            _notice("excluded-null", community_id=None, photo_id=f"{own}_only"),
            _notice("excluded-unknown"),
            _notice("local-before", photo_id=f"{own}_only", is_read=True),
            _notice("local-identity", identity_id=f"ident-{own}"),
            _notice("local-joint", photo_id=f"{own}_only", identity_id="ident-joint"),
            *[_notice(f"local-{i:02}", photo_id=f"{own}_only") for i in range(19)],
        ]
    )
    response = inbox.client.post(prefix + ALL, headers={"HX-Request": "true"})
    assert response.status_code == 200 and response.text.count("Title local-") == 20
    assert "excluded-" not in response.text and "hx-post=" not in response.text
    dest = prefix if own == "b" else ""
    assert f'hx-get="{dest}/notifications?offset=20&partial=1"' in html.unescape(response.text)
    assert f'href="{dest}/photo/{own}_only"' in response.text
    eligible = [r["id"] for r in inbox.rows if r["id"].startswith("local-") and r["id"] != "local-before"]
    assert sorted(inbox.writes) == sorted([key] for key in eligible)
    assert all(r["is_read"] == r["id"].startswith("local-") for r in inbox.rows)
    assert "hidden" in inbox.client.get(prefix + "/api/notifications/count").text
    other = "" if foreign == "a" else ARCHIVES[-1][0]
    assert re.search(r">\s*1\s*</span>", inbox.client.get(other + "/api/notifications/count").text)


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize("uid", [None, "", str(UUID(int=0))])
def test_http_requires_real_recipient(inbox, path, uid):
    if uid is None:
        inbox.user = None
    else:
        inbox.user.id = uid
    inbox.rows.append(_notice("focus", user_id=uid, photo_id="a_only"))
    assert inbox.client.post(path).status_code == 401
    assert not inbox.writes


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize("membership", [None, []])
def test_http_missing_or_empty_archive_cannot_write(inbox, monkeypatch, path, membership):
    monkeypatch.setattr("app.supabase_data.load_photos_for_community", lambda cid: membership)
    inbox.rows.append(_notice("focus", community_id=A["id"]))
    assert inbox.client.post(path).status_code == 404
    assert not inbox.writes


@pytest.mark.parametrize("path", [ONE, ALL])
def test_disabled_auth_and_unscoped_mode_never_write(inbox, handler, monkeypatch, path):
    from app import archive_scope, notification_routes

    inbox.rows.append(_notice("focus", photo_id="a_only"))
    monkeypatch.setattr(notification_routes, "is_auth_enabled", lambda: False)
    assert handler(path).status_code == 401
    monkeypatch.setattr(notification_routes, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(archive_scope, "current_scope", lambda: archive_scope.ArchiveScope(None, None))
    assert handler(path).status_code == 404
    assert not inbox.writes


@pytest.mark.parametrize(
    "fields",
    [
        None,
        {},
        {"photo_id": "b_only"},
        {"photo_id": "a_only", "user_id": "other"},
        {"photo_id": "a_only", "identity_id": "ident-b"},
        {"identity_id": "ident-joint"},
    ],
)
def test_foreign_or_missing_looks_absent_even_to_admin(inbox, handler, fields):
    inbox.user.is_admin = True
    if fields is not None:
        inbox.rows.append(_notice("focus", **fields))
    denied = handler(ONE)
    assert denied.status_code == 404 and not denied.body
    listing = to_xml(handler(ALL))
    assert "No notifications yet" in listing and "focus" not in listing
    assert not inbox.writes


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize(
    "change",
    [
        {"user_id": "other"},
        {"id": "replacement"},
        {"photo_id": "b_only"},
        {"identity_id": "ident-b"},
        {"community_id": "b-id"},
        {"is_read": True},
    ],
)
def test_write_matches_original_ownership_and_unread_state(inbox, handler, path, change):
    row = _notice("focus", photo_id="a_only", community_id=A["id"])
    inbox.rows.append(row)
    inbox.before_update = lambda: row.update(change)
    response = handler(path)
    assert response.status_code == 503 and not response.body
    assert inbox.writes == [[]] and row["is_read"] is change.get("is_read", False)


@pytest.mark.parametrize("path", [ONE, ALL])
def test_identity_only_notice_cannot_gain_a_foreign_photo_at_write(inbox, handler, path):
    row = _notice("focus", identity_id="ident-a")
    inbox.rows.append(row)
    inbox.before_update = lambda: row.update(photo_id="b_only")
    assert handler(path).status_code == 503
    assert inbox.writes == [[]] and not row["is_read"]


@pytest.mark.parametrize("path", [ONE, ALL])
def test_recheck_account_after_selection(inbox, handler, path):
    inbox.rows.append(_notice("focus", photo_id="a_only"))
    inbox.after_select = lambda result: setattr(inbox, "user", None)
    assert handler(path).status_code == 503
    assert not inbox.writes


def test_one_returns_only_the_verified_person_link(inbox, handler):
    inbox.rows.extend([_notice("focus", identity_id="ident-a"), _notice("other", identity_id="ident-b")])
    item = to_xml(handler(ONE))
    assert 'href="/person/ident-a"' in item and "ident-b" not in item and "hx-post=" not in item
    assert inbox.writes == [["focus"]]


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize("failure", ["generation", "membership", "count", "select", "update", "client"])
def test_unverified_receipt_never_claims_success(inbox, handler, monkeypatch, path, failure):
    from app import archive_scope, notification_routes, supabase_data

    def unavailable(*args):
        raise RuntimeError("synthetic outage")

    inbox.rows.append(_notice("focus", photo_id="a_only"))
    if failure == "generation":
        inbox.after_select = lambda result: archive_scope.invalidate()
    elif failure == "membership":
        monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: [])
    elif failure == "count":
        inbox.after_select = lambda result: setattr(result, "count", None)
    elif failure == "select":
        inbox.after_select = unavailable
    elif failure == "update":
        inbox.before_update = unavailable
    else:
        monkeypatch.setattr(notification_routes, "get_supabase_client", lambda: None)
    response = handler(path)
    assert response.status_code == 503 and not response.body
    assert not inbox.writes and not inbox.rows[0]["is_read"]


def test_mark_all_does_not_sweep_in_later_notices(inbox, handler):
    inbox.rows.append(_notice("focus", photo_id="a_only"))
    inbox.before_update = lambda: inbox.rows.append(_notice("later", photo_id="a_only"))
    listing = to_xml(handler(ALL))
    assert "Title focus" in listing and "Title later" in listing
    assert inbox.writes == [["focus"]] and not inbox.rows[1]["is_read"]


@pytest.mark.parametrize("stage", ["update", "refetch"])
def test_untrusted_returned_row_is_never_rendered(inbox, handler, stage):
    inbox.rows.append(_notice("focus", photo_id="a_only"))

    def substitute(result):
        if inbox.writes:
            result.data[0].update(user_id="other", title="private")

    if stage == "update":
        inbox.after_update = substitute
    else:
        inbox.after_select = substitute
    response = handler(ONE)
    assert response.status_code == 503 and not response.body
    assert inbox.writes == [["focus"]]


def test_batch_stops_after_a_conflict_and_retry_is_safe(inbox, handler):
    inbox.rows.extend(_notice(f"item-{i}", photo_id="a_only") for i in range(3))

    def change_next():
        if inbox.writes:
            inbox.rows[1]["photo_id"] = "b_only"

    inbox.before_update = change_next
    response = handler(ALL)
    assert response.status_code == 503 and not response.body
    assert [r["is_read"] for r in inbox.rows] == [True, False, False]
    inbox.before_update = None
    listing = to_xml(handler(ALL))
    assert "Title item-2" in listing and "item-1" not in listing
    assert inbox.writes == [["item-0"], [], ["item-2"]]


@pytest.mark.parametrize("path", [ONE, ALL])
def test_receipt_rejects_alternate_operands_and_cross_origin(inbox, path):
    inbox.rows.extend([_notice("focus", photo_id="a_only"), _notice("other", photo_id="a_only")])
    for options in (
        {"params": {"notification_id": "other"}},
        {"data": {"notification_id": "other"}},
        {"headers": {"notification-id": "other"}},
        {"headers": {"cookie": "notification_id=other"}},
        {"headers": {"origin": "https://untrusted.invalid"}},
    ):
        response = inbox.client.post(path, **options)
        assert response.status_code == 404 and not response.content
    assert not inbox.writes
    assert all(row["is_read"] is False for row in inbox.rows)
