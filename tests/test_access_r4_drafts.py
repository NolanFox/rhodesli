"""Offline checks of the actual archive forms, draft keys and confirmed retries."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier
from unittest.mock import Mock

import pytest

from app import main, engagement_routes
from app.fixture_supabase import FixtureQuery, FixtureResult
from tests.acceptance.access_round1 import GOOD, PREFIX, w  # noqa: F401
from tests.acceptance.access_round2 import ANNS, form
from tests.test_archive_contributions import story
from tests.test_archive_story_journey import ContributionPage

BASE = PREFIX + ANNS


@pytest.fixture
def archive(w, monkeypatch):
    w.db.store.rows("photos").extend({"photo_id": pid} for ids in w.owners.values() for pid in ids)
    monkeypatch.setattr(main, "get_oauth_url", lambda *_: None)

    async def verify(*args):
        return {"id": w.viewer.id, "email": w.viewer.email}, None

    monkeypatch.setattr(main, "login_with_supabase", verify)
    monkeypatch.setattr(main, "get_user_from_token", verify)
    return w


def send(a, suffix, fields):
    return a.c.post(BASE + suffix, headers=GOOD, data=fields, follow_redirects=False)


def complete(a, method, fields):
    if method == "guest":
        return send(a, "guest-submit", fields)
    if method == "oauth":
        return a.c.post("/auth/session", headers=GOOD, data={"access_token": "fixture"}, follow_redirects=False)
    return send(a, "login-and-submit", {"email": a.viewer.email, "password": "fixture"})


@pytest.mark.parametrize("method", ["password", "oauth", "guest"])
def test_maximum_draft_round_trip_and_replay(archive, method):
    a = archive
    text = "Ω" * 9997 + "end"
    fields = form(text)
    assert send(a, "stash-and-login", form(text + "!")).status_code == 404
    response = send(a, "stash-and-login", fields)
    assert response.status_code == 200 and len(response.headers["set-cookie"]) < 1024
    draft, = a.db.store.rows("archive_annotation_drafts")
    assert draft["data"]["value"] == text
    assert complete(a, method, fields).status_code == (303 if method == "oauth" else 200)
    complete(a, method, fields)
    row, = a.a
    assert row["annotation_id"] == draft["annotation_id"] and row["data"]["value"] == text
    assert row["status"] == ("pending_unverified" if method == "guest" else "pending")


@pytest.mark.parametrize("method", ["password", "oauth"])
def test_two_simultaneous_signins_share_one_submission(archive, monkeypatch, method):
    a = archive
    barrier = Barrier(2, timeout=10)

    async def login(*args):
        barrier.wait()
        return {"id": a.viewer.id, "email": a.viewer.email}, None

    monkeypatch.setattr(main, "login_with_supabase" if method == "password" else "get_user_from_token", login)
    fields = form("Concurrent")
    assert send(a, "stash-and-login", fields).status_code == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: complete(a, method, fields), range(2)))
    assert any(r.status_code in (200, 303) for r in replies)
    assert len(a.a) == 1 and len({payload["annotation_id"] for _, _, payload in a.writes}) == 1


def test_failed_restash_preserves_original(archive, monkeypatch):
    a = archive
    assert send(a, "stash-and-login", form("Original")).status_code == 200
    with monkeypatch.context() as patch:
        patch.setattr(a.db, "rpc", Mock(side_effect=ConnectionError()))
        assert send(a, "stash-and-login", form("Replacement")).status_code == 503
    assert complete(a, "password", {}).status_code == 200
    assert a.a[0]["data"]["value"] == "Original"


@pytest.mark.parametrize("suffix", ["submit", "guest-submit"])
@pytest.mark.parametrize("mode", ["postgres", "json"])
def test_confirmed_backup_retry_repairs_original(archive, monkeypatch, tmp_path, mode, suffix):
    a = archive
    monkeypatch.setattr(main, "DATA_SOURCE", mode)
    fields = story("b_only") if mode == "postgres" else form("Backup")
    with monkeypatch.context() as patch:
        patch.setattr(engagement_routes, "_write_annotations_json", Mock(side_effect=OSError()))
        response = send(a, suffix, fields)
    assert response.status_code == 503 and "was saved" in response.text
    original, = deepcopy(a.a)
    assert send(a, suffix, fields).status_code == 200 and a.a == [original]
    assert json.loads((tmp_path / "annotations.json").read_text())["annotations"] == {
        original["annotation_id"]: original["data"]
    }


@pytest.mark.parametrize("corrupt", [None, "value", "target_id", "missing_status"])
def test_unlisted_rendered_form_checks_guarded_insert(archive, monkeypatch, corrupt):
    a = archive
    a.communities["fox-family"]["privacy"] = "unlisted"
    path = PREFIX + "/person/ident-b"
    (attrs, fields), = ContributionPage(a.c.get(path)).forms
    assert attrs["action"] == attrs["hx-post"] == BASE + "submit"
    fields["value"] = "Unlisted memory"
    real = FixtureQuery.execute
    attempts = []

    def observe(query):
        if query._table == "annotations" and query._op != "select":
            assert query._op == "insert" and query._membership_guard
            attempts.append(query._payload)
            if corrupt:
                wrong = deepcopy(query._payload)
                if corrupt == "value":
                    wrong["data"]["value"] = "Other"
                elif corrupt == "missing_status":
                    wrong["data"].pop("status")
                else:
                    wrong["target_id"] = "ident-a"
                return FixtureResult([wrong])
        return real(query)

    monkeypatch.setattr(FixtureQuery, "execute", observe)
    r = a.c.post(attrs["action"], data=fields, headers=GOOD)
    assert len(attempts) == 1
    if corrupt:
        assert r.status_code >= 400 and "pending review" not in r.text and not a.a
    else:
        assert r.status_code == 200 and "pending review" in r.text
        assert a.a[0]["status"] == "pending_unverified"
    assert fields["value"] not in a.c.get(path).text


def test_retry_after_moderation_does_not_reopen_or_duplicate(archive, monkeypatch):
    a = archive
    fields = story("b_only")
    with monkeypatch.context() as patch:
        patch.setattr(engagement_routes, "_write_annotations_json", Mock(return_value=False))
        assert send(a, "submit", fields).status_code == 503
    row, = a.a
    row["status"] = row["data"]["status"] = "rejected"
    before = deepcopy(a.a)
    assert send(a, "submit", fields).status_code == 503
    assert a.a == before and len(a.writes) == 1
