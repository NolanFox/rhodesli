"""Synthetic sign-in and retry checks for signed session drafts."""

from unittest.mock import AsyncMock, Mock

import pytest

from tests.acceptance.access_round1 import GOOD, PREFIX, w
from tests.acceptance.access_round2 import ANNS, form
from tests.test_archive_contract_people import B


@pytest.fixture(params=["password", "oauth"])
def callback(w, monkeypatch, request):
    from app import main

    profile = {"id": w.viewer.id, "email": w.viewer.email}
    login = AsyncMock(return_value=(profile, None))
    monkeypatch.setattr(main, "get_oauth_url", lambda *_: None)
    monkeypatch.setattr(main, "get_user_from_token", login)
    monkeypatch.setattr(main, "login_with_supabase", login)
    # Read the actual session on the next request, without simulating a pre-login viewer.
    monkeypatch.setattr(main, "get_current_user", lambda sess: main.User.from_session(sess.get("auth")))
    response = w.c.post(PREFIX + ANNS + "stash-and-login", headers=GOOD, data=form("Draft marker"))
    assert response.status_code == 200 and not w.a

    def submit(headers=GOOD):
        if request.param == "oauth":
            return w.c.post("/auth/session", headers=headers, data={"access_token": "fixture"})
        fields = {"email": "input@example.test", "password": "fixture"}
        return w.c.post(PREFIX + ANNS + "login-and-submit", headers=headers, data=fields)

    return request.param, login, submit


def assert_failure(response, status):
    assert response.status_code == status
    assert "no-store" in response.headers["cache-control"]
    assert "location" not in response.headers and "hx-refresh" not in response.headers
    assert "Draft marker" not in response.text and "diagnostic" not in response.text


def test_unavailable_then_retry_and_replay(w, callback, monkeypatch):
    method, _, submit = callback
    query = Mock()
    query.execute.side_effect = ConnectionError("diagnostic")
    with monkeypatch.context() as patch:
        patch.setattr(w.db, "rpc", Mock(return_value=query))
        assert_failure(submit(), 503)
        query.execute.assert_called_once_with()
        assert not w.a

    response = submit()
    assert response.status_code == (303 if method == "oauth" else 200)
    assert (response.headers.get("hx-refresh") == "true") == (method == "password")
    row, = w.a
    proposal = row["data"]
    assert proposal["value"] == "Draft marker" and proposal["status"] == "pending"
    assert proposal["user_id"] == w.viewer.id and proposal["submitted_by"] == w.viewer.email
    assert proposal["community_id"] == B["id"] and proposal["community_slug"] == B["slug"]
    assert submit().status_code == (303 if method == "oauth" else 404)
    assert len(w.a) == len(w.writes) == 1


def test_private_change_during_login_precedes_membership_and_keeps_draft(w, callback):
    from app import main

    method, login, submit = callback
    community = w.communities[B["slug"]]

    def restrict(*args):
        community.update(privacy="private", owner_id="other")
        main._community_membership_times.clear()
        w.checks.clear()
        return login.return_value

    login.side_effect = restrict
    rejected = submit()
    assert_failure(rejected, 404)
    assert not rejected.content and not w.checks and not w.writes
    login.side_effect = None
    community["owner_id"] = w.viewer.id
    assert submit().status_code == (303 if method == "oauth" else 200)
    row, = w.a
    assert row["data"]["value"] == "Draft marker" and row["data"]["user_id"] == w.viewer.id


def test_lost_insert_reply_does_not_duplicate_story(w, callback, monkeypatch):
    _, _, submit = callback
    rpc = w.db.rpc

    def lose_reply(*args, **kwargs):
        query = rpc(*args, **kwargs)
        execute = query.execute

        def interrupted():
            execute()
            raise ConnectionError("diagnostic")

        query.execute = interrupted
        return query

    with monkeypatch.context() as patch:
        patch.setattr(w.db, "rpc", lose_reply)
        assert_failure(submit(), 503)
        assert len(w.a) == 1
    assert_failure(submit(), 503)
    assert len(w.writes) == 2 and len(w.a) == 1
    assert w.writes[0][2]["annotation_id"] == w.writes[1][2]["annotation_id"]


def test_foreign_origin_does_not_sign_in_or_consume_draft(w, callback):
    method, login, submit = callback
    assert_failure(submit({"origin": "https://other.invalid"}), 404)
    login.assert_not_awaited()
    assert not w.writes
    assert submit().status_code == (303 if method == "oauth" else 200)
    assert len(w.a) == 1


def test_incomplete_login_does_not_break_the_next_attempt(w, callback):
    method, login, submit = callback
    verified = login.return_value
    login.return_value = ({"id": w.viewer.id, "email": None}, None)
    assert_failure(submit(), 404)
    assert not w.writes
    login.return_value = verified
    assert submit().status_code == (303 if method == "oauth" else 200)
    assert len(w.a) == 1
