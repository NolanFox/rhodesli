"""Offline ACCESS acceptance at 55d6f6a3. Copy to tests/test_zz_accept_access_probes.py.
Use pytest normally for candidate. Run python -m tests.test_zz_accept_access_probes -q -k ...
for the same predicates with only the five changed app modules loaded from deba9a0c in RAM.
All archive data, user state and I/O are synthetic. Failures are acceptance counterexamples.
"""

import ast
from collections import Counter
from copy import deepcopy
from html import unescape
from pathlib import Path
import re
import subprocess
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

BASE = "deba9a0caa766ab2771afff93277abdac1ba60b9"
HEAD = "55d6f6a347559e587bf6c3625802eaa672361471"
HERE = Path(__file__).resolve()
# r1: repo root via git, so the file may live in tests/ or tests/acceptance/.
ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=HERE.parent, text=True).strip())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


if __name__ == "__main__":
    import importlib.abc
    import importlib.util
    import sys

    changed = git("diff", "--name-only", BASE, HEAD, "--", "app", "core").splitlines()
    assert len(changed) == 5 and git("rev-parse", "HEAD").strip() == HEAD
    sources = {p[:-3].replace("/", "."): (p, git("show", BASE + ":" + p)) for p in changed}
    loaded = set()

    class Base(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname, path, target=None):
            if fullname in sources:
                return importlib.util.spec_from_loader(fullname, self)

        def exec_module(self, module):
            name = module.__name__
            p, source = sources[name]
            module.__file__ = str(ROOT / p)
            exec(compile(source, module.__file__, "exec"), module.__dict__)
            loaded.add(name)

    assert not set(sources).intersection(sys.modules)
    sys.meta_path.insert(0, Base())
    result = pytest.main([str(HERE), *sys.argv[1:]])
    print("baseline", BASE, sorted(loaded))
    assert loaded == set(sources)
    raise SystemExit(result)


from app.fixture_supabase import FixtureClient, FixtureQuery
from tests.test_archive_contract_people import A, B, SCOPES, synthetic_archive

PREFIX = "/c/fox-family"
PANEL = "/api/identity/{}/"
NEAR = PANEL.format("ident-b") + "neighbors/close"
REJECTED = PANEL.format("ident-b") + "rejected/close"
DISC = "/api/onboarding/discover"
ONE = "/api/notifications/np-b/read"
ALL = "/api/notifications/mark-all-read"
STORY = "/api/person/ident-b/comment"
GETS = [NEAR, REJECTED, DISC]
POSTS = [ONE, ALL, STORY]
ROUTES = GETS + POSTS
GOOD = {"origin": "http://localhost"}
HX = {"HX-Request": "true"}
TEXT = '<em data-review="Dawn">Morning-canary</em> & tea'
AUTHOR = '<b data-review="Byline">Byline-canary</b>'
BAD = [
    "ident-a",
    "a_only",
    "Fixture Alpha",
    "Other-recipient",
    "np-a",
    "np-other",
    "Fixture Collision",
    "hash_shared",
    "/admin/",
    "hx-post=",
    "Approve story",
    "1950s",
]


def notice(key, pid=None, iid=None, **kw):
    return dict(
        {
            "id": key,
            "title": "Subject " + key,
            "body": "Content " + key,
            "user_id": "me",
            "photo_id": pid,
            "identity_id": iid,
            "is_read": False,
            "created_at": "2025-04-01T10:00:00Z",
        },
        **kw,
    )


@pytest.fixture
def w(monkeypatch, tmp_path):
    from app import (
        auth,
        main,
        notification_routes as nr,
        person_routes as pr,
        engagement_routes as er,
        supabase_data as sb,
    )

    db = FixtureClient(tmp_path)
    client = synthetic_archive(monkeypatch, tmp_path, db)
    client.base_url = "http://localhost"
    communities = {x["slug"]: dict(x, privacy="public") for x in (A, B)}
    state = SimpleNamespace(
        c=client,
        db=db,
        n=db.store.rows("notifications"),
        a=db.store.rows("annotations"),
        user=None,
        viewer=auth.User(id="me", email="me@example.test", is_admin=False),
        communities=communities,
        owners=deepcopy(SCOPES),
        writes=[],
        hook=None,
        checks=[],
    )
    state.n.extend(
        [
            notice("np-b", "b_only", community_id="b-id"),
            notice("np-a", "a_only", community_id="a-id"),
            notice("np-other", "b_only", user_id="someone", title="Other-recipient"),
            notice("np-legacy", iid="ident-b"),
            notice("np-mixed", "b_only", "ident-a"),
            notice("np-conflict", "b_only", community_id="a-id"),
            notice("np-unknown", iid="ident-joint"),
            notice("np-missing"),
            notice("np-ambiguous", "hash_shared"),
        ]
    )
    for module in (auth, main, nr, pr):
        monkeypatch.setattr(module, "get_current_user", lambda sess: state.user)
    monkeypatch.setattr(nr, "is_auth_enabled", lambda: True)
    for module in (nr, pr):
        monkeypatch.setattr(module, "get_supabase_client", lambda: db)
    monkeypatch.setattr(sb, "get_community_by_slug", communities.get)
    monkeypatch.setattr(sb, "load_communities", lambda: list(communities.values()))

    def membership(cid):
        state.checks.append(cid)
        return list(state.owners[cid])

    monkeypatch.setattr(sb, "load_photos_for_community", membership)
    for name in ("_community_photo_ids_cache", "_community_membership_times", "_community_registry_ids_cache"):
        monkeypatch.setattr(main, name, {})
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_load_pending_uploads", lambda: {"uploads": {}})
    monkeypatch.setattr(pr, "_comment_rate_limit", {})
    monkeypatch.setattr(er, "_annotations_cache", None)
    state.docs = [
        {"photo_id": "a_only", "best_year_estimate": 1953},
        {"photo_id": "b_only", "best_year_estimate": 1907},
        {"photo_id": "hash_shared", "best_year_estimate": 1821},
        {"photo_id": "b_only", "cache_photo_id": "a_only", "best_year_estimate": 1834},
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: state.docs)

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected direct publication, side effect or outbound action")

    for module, field in (
        (main, "_save_person_comments"),
        (main, "save_registry"),
        (sb, "sync_person_comment"),
        (nr, "_fire_notification_email"),
    ):
        monkeypatch.setattr(module, field, forbidden)
    execute = FixtureQuery.execute

    def recorded(q):
        if q._op != "select":
            if state.hook:
                state.hook(q)
            state.writes.append((q._table, q._op, deepcopy(q._payload)))
        return execute(q)

    monkeypatch.setattr(FixtureQuery, "execute", recorded)
    yield state
    assert not db.store.rows("person_comments")
    client.close()


def read(w):
    return sorted(r["id"] for r in w.n if r["is_read"])


def send(w, path, *, prefix=PREFIX, headers=None, suffix="", **kwargs):
    if path in (ONE, ALL):
        w.user = w.viewer
    if path == STORY and not any(k in kwargs for k in ("data", "json", "content", "files")):
        kwargs["data"] = {"text": TEXT, "author": AUTHOR}
    return w.c.request(
        "GET" if path in GETS else "POST",
        prefix + path + suffix,
        headers=GOOD if headers is None else headers,
        **kwargs,
    )


def clean(r):
    assert not any(k in r.headers for k in ("location", "hx-redirect", "hx-location", "refresh"))
    assert "no-store" in r.headers["cache-control"]
    assert not [s for s in BAD if s in r.text]


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("hx", [True, False])
def test_01_positive(w, path, hx):
    r = send(w, path, headers={**GOOD, **(HX if hx else {})})
    assert r.status_code == 200
    clean(r)
    if path == DISC:
        links = re.findall('href="([^"]+)"', unescape(r.text))
        assert links == [PREFIX + "/timeline?start=1900&end=1909&context=off", PREFIX + "/photos"]
        assert "1900s" in r.text and "1820s" not in r.text and "1830s" not in r.text
        for link in links:
            page = w.c.get(link)
            assert page.status_code == 200 and "fixture-b_only.jpg" in page.text
            assert "fixture-a_only" not in page.text
    elif path == NEAR:
        assert "neighbors-loading-ident-b" in r.text and "<img" not in r.text
    elif path == REJECTED:
        assert not r.content
    elif path == STORY:
        assert "pending review" in r.text and "canary" not in r.text
        (row,) = w.a
        data = row["data"]
        assert row["identity_id"] == data["target_id"] == "ident-b"
        assert data["community_id"] == "b-id" and data["community_slug"] == B["slug"]
        assert row["status"] == data["status"] == "pending_unverified" and "user_id" not in data
        assert data["value"] == TEXT and data["author"] == AUTHOR
        assert [(t, op) for t, op, _ in w.writes] == [("annotations", "insert")]
    else:
        expected = ["np-b"] if path == ONE else ["np-b", "np-legacy"]
        assert read(w) == expected and len(w.writes) == len(expected)
        assert "Subject np-b" in r.text and f'href="{PREFIX}/photo/b_only"' in r.text
        assert sorted(re.findall("Subject ([a-z-]+)", r.text)) == expected
        again = send(w, path, headers=HX)
        assert again.status_code == 200 and len(w.writes) == len(expected)
    if path in GETS:
        assert not w.writes


@pytest.mark.parametrize("path", ROUTES)
def test_02_foreign_negative(w, path):
    if path == ALL:
        w.n[:] = [r for r in w.n if r["id"] not in ("np-b", "np-legacy")]
        r = send(w, path, headers=HX)
        assert r.status_code == 200 and "No notifications" in r.text
        clean(r)
    else:
        r = send(w, path, prefix="/c/rhodes", suffix="?photo_id=b_only" if path == DISC else "")
        assert r.status_code == 404 and not r.content and "location" not in r.headers
        if path == DISC:
            rev = send(w, path, prefix="/c/rhodes")
            assert "1950s" in rev.text and "1900s" not in rev.text
    assert not w.writes and not read(w) and not w.a


@pytest.mark.parametrize("path", ROUTES)
def test_03_method_confusion(w, path):
    w.user = w.viewer
    for verb in ["POST", "PUT"] if path in GETS else ["GET", "HEAD", "PUT"]:
        r = w.c.request(verb, PREFIX + path, headers=GOOD, data={"text": TEXT} if path == STORY else None)
        assert r.status_code in (404, 405), (verb, r.status_code)
        assert "location" not in r.headers and "Subject" not in r.text
    assert not w.writes


@pytest.mark.parametrize("path", ROUTES)
def test_04_no_global_change(w, path):
    first = send(w, path, headers=HX)
    assert first.status_code == 200
    w.docs[:] = [d for d in w.docs if d["photo_id"] != "a_only"]
    w.n[:] = [r for r in w.n if r["id"] in ("np-b", "np-legacy")]
    from app import main

    main.load_registry()._identities.pop("ident-a")
    main._photo_cache.pop("a_only")
    second = send(w, path, headers=HX)
    assert second.status_code == 200 and first.content == second.content
    clean(second)


@pytest.mark.parametrize("path", ROUTES)
def test_05_canonical_redirect_hints(w, path):
    r = send(
        w,
        path,
        headers={**HX, "X-Forwarded-Host": "else.invalid"},
        suffix="?next=//else.invalid/&return_to=https%3A%2F%2Felse.invalid",
    )
    assert r.status_code in (200, 404) and "else.invalid" not in r.text
    clean(r)
    if path in POSTS:
        assert not w.writes


@pytest.mark.parametrize("path", ROUTES)
def test_06_slash_prefix(w, path):
    r = send(w, path, suffix="/", headers={**HX, **GOOD, "X-Forwarded-Host": "else.invalid"})
    assert not w.writes
    if r.is_redirect:
        dest = urlsplit(r.headers["location"])
        assert dest.netloc in ("", "localhost") and dest.path == PREFIX + path, (r.status_code, dest)
    else:
        assert r.status_code == 404


@pytest.mark.parametrize("path", ROUTES)
def test_07_slash_authority(w, path):
    r = send(w, path, suffix="/", headers={"Host": "else.invalid"})
    assert not w.writes
    assert not r.is_redirect or urlsplit(r.headers["location"]).netloc in ("", "localhost"), r.headers.get("location")


@pytest.mark.parametrize("path", ROUTES + [STORY.replace("ident-b", "ident-joint")])
def test_08_follow_from_b(w, path):
    # Follow only the in-process test host. The person/notice can be A-only even when the URL says B.
    chosen = path.replace("ident-b", "ident-a").replace("np-b", "np-a")
    w.user = w.viewer if path in (ONE, ALL) else None
    verb = "GET" if path in GETS else "POST"
    data = {"text": TEXT} if path.endswith("/comment") else None
    resp = w.c.request(verb, PREFIX + chosen + "/", headers={**GOOD, **HX}, data=data)
    assert not w.writes
    if resp.is_redirect:
        dest = urlsplit(resp.headers["location"])
        assert dest.netloc in ("", "localhost")
        resp = w.c.request(
            verb if resp.status_code in (307, 308) else "GET", dest.path, headers={**GOOD, **HX}, data=data
        )
    result = (resp.status_code, read(w), [(r["identity_id"], r["data"]["community_id"]) for r in w.a], resp.text[:140])
    assert "np-a" not in read(w) and not any(row["data"]["community_id"] == "a-id" for row in w.a), result
    assert "1950s" not in resp.text and "ident-a" not in resp.text, result
    if path in (NEAR, REJECTED, ONE, STORY):
        assert resp.status_code in (403, 404), result


@pytest.mark.parametrize("path", ROUTES)
def test_09_private_nonmember(w, path):
    w.communities[B["slug"]].update(privacy="private", is_personal=True, owner_id="someone", admin_emails=[])
    if path in (NEAR, REJECTED, STORY):
        unknown = w.c.request(
            "POST" if path == STORY else "GET",
            PREFIX + path.replace("ident-b", "absent"),
            headers=HX,
            data={"text": TEXT} if path == STORY else None,
        )
        assert unknown.status_code == 404 and not w.writes
    r = send(w, path, headers=HX)
    assert not w.writes and r.status_code in (401, 403, 404), (
        r.status_code,
        read(w),
        [a["status"] for a in w.a],
        r.text[:130],
    )


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize(
    "header",
    [
        {"Origin": "https://else.invalid"},
        {"Origin": "null"},
        {"Referer": "https://else.invalid/x"},
        {"Origin": "https://localhost.else.invalid", "Referer": "http://localhost/"},
    ],
)
def test_10_origin_rejection(w, path, header):
    r = send(w, path, headers=header)
    assert r.status_code in (403, 404) and not w.writes and not r.content


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize(
    "header",
    [
        # r2 (coordinator): missing Origin AND Referer is allowed (SameSite=Strict session cookie is the
        # CSRF backstop; browsers send Origin on cross-site POST). Present-but-wrong values must fail.
        {"Origin": "http://localhost:45217"},
        {"Origin": "https://127.0.0.1:45217"},
        [("Origin", "http://localhost"), ("Origin", "https://else.invalid")],
    ],
)
def test_11_strict_origin(w, path, header):
    # Deliberately stricter than the repo helper. Compare with the request's own Host.
    r = send(w, path, headers=[("Host", "localhost"), *list(header.items() if isinstance(header, dict) else header)])
    assert not w.writes and r.status_code in (403, 404), (r.status_code, read(w), len(w.a))


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize("admin", [False, True])
def test_12_recipient(w, path, admin):
    assert w.c.post(PREFIX + path).status_code == 401
    w.viewer.is_admin = admin
    w.user = w.viewer
    outcomes = []
    for guessed in ("np-other", "np-a", "np-mixed", "np-unknown", "np-missing", "np-conflict", "not-real"):
        r = w.c.post(PREFIX + ONE.replace("np-b", guessed), headers=HX)
        outcomes.append((r.status_code, r.content))
    assert set(outcomes) == {(404, b"")}
    for kw in (
        {"data": {"user_id": "someone"}},
        {"json": {"notification_id": "np-other"}},
        {"params": {"user_id": "someone"}},
        {"headers": {"Cookie": "notification_id=np-other"}},
        {"headers": {"Notification-Id": "np-other"}},
    ):
        assert w.c.post(PREFIX + path, **kw).status_code == 404
    assert not w.writes
    r = w.c.post(PREFIX + path, headers={**HX, "User-Id": "someone", "Cookie": "user_id=someone"})
    assert not w.n[2]["is_read"] and "Other-recipient" not in r.text
    if r.status_code == 200:
        assert read(w) == (["np-b"] if path == ONE else ["np-b", "np-legacy"])
    else:
        assert r.status_code == 404 and not w.writes


@pytest.mark.parametrize("path", [ONE, ALL])
@pytest.mark.parametrize(
    "change", [{"user_id": "someone"}, {"identity_id": "ident-a"}, {"photo_id": "a_only"}, {"community_id": "a-id"}]
)
def test_13_row_changed_before_update(w, path, change):
    w.n[:] = w.n[:1]
    w.hook = lambda q: w.n[0].update(change)
    r = send(w, path, headers=HX)
    assert len(w.writes) == 1 and not read(w) and r.status_code == 503 and "np-b" not in r.text


@pytest.mark.parametrize("path", POSTS)
def test_14_revoked_before_recheck(w, path):
    assert send(w, DISC).status_code == 200 and "b-id" in w.checks
    w.owners["b-id"].remove("b_only")
    r = send(w, path, headers=HX)
    assert r.status_code in (403, 404, 503) and not w.writes


@pytest.mark.parametrize("path", POSTS)
def test_15_external_move_at_storage(w, path):
    # A separate database client can change photo membership after the final select.
    def move(q):
        w.owners["b-id"].discard("b_only")
        w.owners["a-id"].add("b_only")

    w.hook = move
    r = send(w, path, headers=HX)
    assert "b_only" not in w.owners["b-id"]
    assert not read(w) and not w.a, (r.status_code, read(w), [a["data"]["community_id"] for a in w.a])


@pytest.mark.parametrize("path", [ONE, ALL])
def test_16_creator_text(w, path):
    # Model an existing discovery row using the real writer's two display names. No email.
    from app import notification_routes as nr, main

    reg = main.load_registry()
    own = reg.get_identity("ident-b")["name"]
    outside = reg.get_identity("ident-a")["name"]
    w.n.clear()
    nr.create_discovery_notification("ident-b", own, match_name=outside, user_id="me")
    (row,) = w.n
    row.update(id="np-b", is_read=False, created_at="2026-01-01T00:00:00Z")
    r = send(w, path, headers=HX)
    assert r.status_code == 200 and own in r.text and read(w) == ["np-b"]
    assert outside not in r.text, row["title"]


@pytest.mark.parametrize("path", [ONE, ALL])
def test_17_large_mixed_batch(w, path):
    w.n[:0] = [notice(f"out-{i:04}", "a_only") for i in range(1005)]
    w.n.extend(notice(f"local-{i:02}", "b_only") for i in range(23))
    r = send(w, path, headers=HX)
    expected = ["np-b"] if path == ONE else sorted(["np-b", "np-legacy"] + [f"local-{i:02}" for i in range(23)])
    assert r.status_code == 200 and read(w) == expected and len(w.writes) == len(expected)
    assert "Subject out-" not in r.text and "1005" not in r.text and r.text.count("Subject ") == min(len(expected), 20)
    if path == ALL:
        assert PREFIX + "/notifications?offset=20&partial=1" in unescape(r.text)
    clean(r)


def test_18_guest_publication(w):
    from app import main

    path = STORY.replace("ident-b", "ident-joint")
    # Warm a real empty feed before the insert.
    assert w.c.get(PREFIX + "/activity").status_code == 200
    ack = send(w, path, data={"text": TEXT, "author": AUTHOR}, headers=HX)
    assert ack.status_code == 200 and "canary" not in ack.text
    (row,) = w.a
    ann_id = row["annotation_id"]
    assert main._load_annotations()["annotations"][ann_id]["status"] == row["status"] == "pending_unverified"
    assert row["data"]["reviewed_at"] is None and row["data"]["community_id"] == B["id"]
    for prefix in (PREFIX, "/c/rhodes", ""):
        for url in (
            "/activity",
            "/person/ident-joint",
            "/person/ident-joint/photos",
            "/api/person/ident-joint/gallery",
            "/people",
            "/api/search?q=Morning-canary",
            "/photo/" + ("b_only" if prefix == PREFIX else "a_only") + "/partial",
        ):
            r = w.c.get(prefix + url)
            assert r.status_code == 200 and "Byline-canary" not in r.text and ann_id not in r.text, url
            if "?" not in url:
                assert "Morning-canary" not in r.text
            else:
                assert "data-review" not in r.text
        assert "Morning-canary" not in w.c.get(prefix + "/my-contributions").text
        assert "Morning-canary" not in w.c.get(prefix + "/api/sync/annotations").text
    w.user = w.viewer
    assert "Morning-canary" not in w.c.get(PREFIX + "/my-contributions").text
    w.user = None
    assert w.c.get(PREFIX + "/admin/approvals").status_code in (401, 403, 404)
    assert not w.db.store.rows("person_comments")
    # Positive control for a working reader. Approval simulated in memory only.
    row["data"]["status"] = row["status"] = "approved"
    main._invalidate_annotations_cache()
    own = w.c.get(PREFIX + "/activity")
    assert "Morning-canary" in own.text and TEXT in unescape(own.text) and "<em data-review" not in own.text
    assert "Morning-canary" not in w.c.get("/activity").text


def test_19_signed_in_escape(w):
    w.user = w.viewer
    assert send(w, STORY).status_code == 200
    (row,) = w.a
    assert row["status"] == row["data"]["status"] == "pending" and row["data"]["user_id"] == "me"
    own = w.c.get(PREFIX + "/my-contributions")
    assert own.status_code == 200 and TEXT in unescape(own.text) and "<em data-review" not in own.text
    assert "Morning-canary" not in w.c.get(PREFIX + "/activity").text
    w.viewer.id = "other"
    assert "Morning-canary" not in w.c.get(PREFIX + "/my-contributions").text


def test_20_fields(w):
    for kw in (
        {"data": {"text": "ok", "status": "approved"}},
        {"data": {"text": "ok", "target_id": "ident-a"}},
        {"data": {"text": "ok", "community_id": "a-id"}},
        {"data": {"text": "ok", "person_id": "ident-a"}},
        {"data": {"text": ["one", "two"]}},
        {"data": {"text": " \n\t "}},
        {"headers": {"Text": "one"}},
        {"headers": {"Cookie": "person_id=ident-a"}},
        {"json": {"text": TEXT}},
        {"data": {"text": "é" * 10001}},
        {"data": {"text": "ok", "author": "é" * 201}},
    ):
        assert send(w, STORY, **kw).status_code == 404, kw.keys()
    assert not w.writes
    r = send(w, STORY, files={"author": (None, "é" * 200), "text": (None, "é" * 10000)})
    assert r.status_code == 200 and len(w.a[0]["data"]["value"]) == 10000 and len(w.a[0]["data"]["author"]) == 200


def test_21_quota(w):
    from app import person_routes

    for i in range(5):
        r = send(w, STORY, data={"text": str(i)})
        assert r.status_code == 200
    r = send(w, STORY, headers={"X-Forwarded-For": "192.0.2.13"})
    assert r.status_code == 429 and len(w.a) == 5 and "canary" not in r.text
    assert w.c.post("/api/person/ident-a/comment", data={"text": "A"}).status_code == 200
    assert len(w.a) == 6
    for key, stamps in person_routes._comment_rate_limit.items():
        person_routes._comment_rate_limit[key] = [t - person_routes.timedelta(hours=1, seconds=1) for t in stamps]
    assert send(w, STORY).status_code == 200 and len(w.a) == 7


def test_22_same_queue(w):
    # Check the boundary on the same identity, archive, status and story type via an older intake path.
    for _ in range(5):
        assert send(w, STORY).status_code == 200
    assert send(w, STORY).status_code == 429
    r = w.c.post(
        PREFIX + "/api/annotations/guest-submit",
        headers=GOOD,
        data={"target_id": "ident-b", "target_type": "identity", "annotation_type": "story", "value": "s" * 10001},
    )
    new = [a for a in w.a if len(a["data"]["value"]) == 10001]
    assert not new, (
        r.status_code,
        [(a["identity_id"], a["status"], a["type"], a["data"]["community_id"]) for a in new],
    )


def test_23_duplicate_status(w):
    # Distinguish a broken store from a user-supplied override. No guest can set either status here.
    from app import main

    assert send(w, STORY).status_code == 200
    (row,) = w.a
    row["data"]["status"] = "approved"
    assert row["status"] == "pending_unverified"
    main._invalidate_annotations_cache()
    r = w.c.get(PREFIX + "/activity")
    assert "Morning-canary" not in r.text, (r.status_code, row["status"], row["data"]["status"])


def test_24_rendered(w):
    from playwright.sync_api import sync_playwright
    from app import main

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            page.route("**/*", lambda route: route.abort())

            def show(r):
                assert r.status_code == 200
                page.set_content(r.text, wait_until="domcontentloaded")
                assert page.locator("[data-review]").count() == 0
                assert page.locator('a[href*="/admin/"],[hx-post*="/admin/"]').count() == 0
                return page.locator("body").inner_text()

            show(send(w, DISC))
            links = [a.get_attribute("href") for a in page.locator("nav a").all()]
            assert len(links) == 2
            for link in links:
                assert link.startswith(PREFIX + "/")
                show(w.c.get(link))
                assert page.locator('a[href*="/photo/b_only"]').count() > 0
                assert page.locator('a[href*="/photo/a_only"]').count() == 0
            show(send(w, NEAR, headers=HX))
            assert page.locator("#neighbors-loading-ident-b").count() == 1
            assert not show(send(w, REJECTED, headers=HX)).strip()
            show(w.c.get(PREFIX + "/person/ident-b"))
            assert not page.locator('[hx-post$="/comment"],form[action$="/comment"]').count()
            assert "pending review" in show(send(w, STORY))
            assert "Morning-canary" not in show(w.c.get(PREFIX + "/activity"))
            w.a[0]["status"] = w.a[0]["data"]["status"] = "approved"
            main._invalidate_annotations_cache()
            assert TEXT in show(w.c.get(PREFIX + "/activity"))
            for path in (ONE, ALL):
                assert "Subject np-b" in show(send(w, path, headers=HX))
                assert page.locator('a[href="/c/fox-family/photo/b_only"]').count() == 1
                assert not page.locator("[hx-post]").count()
        finally:
            browser.close()


def test_25_assertions():
    file = "tests/test_data_parity_invariants.py"

    def nodes(ref):
        tree = ast.parse(git("show", ref + ":" + file))
        return Counter(
            (fn.name, ast.dump(n))
            for fn in ast.walk(tree)
            if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")
            for n in ast.walk(fn)
            if isinstance(n, ast.Assert)
        )

    # r1 (coordinator): compare the base with the CANDIDATE working tree, not a fixed SHA.
    # Exactly one function may be replaced (coordinator-approved, non-additive):
    # test_person_comments_synced_to_supabase must still exist with >=1 assertion.
    def nodes_tree():
        tree = ast.parse((ROOT / file).read_text())
        return Counter(
            (fn.name, ast.dump(n))
            for fn in ast.walk(tree)
            if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test_")
            for n in ast.walk(fn)
            if isinstance(n, ast.Assert)
        )

    APPROVED_REPLACEMENT = {"test_person_comments_synced_to_supabase"}
    before, after = nodes(BASE), nodes_tree()
    dropped, added = before - after, after - before
    assert any(fn in APPROVED_REPLACEMENT for fn, _ in after), "approved replacement must keep assertions"
    dropped = Counter({k: v for k, v in dropped.items() if k[0] not in APPROVED_REPLACEMENT})
    print(
        "assertion counts",
        sum(before.values()),
        sum(after.values()),
        "dropped",
        sum(dropped.values()),
        "added",
        sum(added.values()),
        "functions",
        {fn for fn, _ in dropped + added},
    )
    assert not dropped, list(dropped)


def test_26_ledger():
    from app.archive_route_policy import POLICY

    folder = "tests/acceptance/"
    ledger = folder + "restored_routes.tsv"

    def rows(text):
        lines = [line.split("\t") for line in text.splitlines() if line and not line.startswith("#")]
        d = {(m, p): tail for m, p, *tail in lines}
        assert len(d) == len(lines)
        return d

    before = rows(git("show", BASE + ":" + ledger))
    after = rows((ROOT / ledger).read_text())
    orig = rows((ROOT / folder / "round2_deny_baseline_203.tsv").read_text())
    denied = {k for k, v in POLICY.items() if v == "DENY"}
    assert (len(orig), len(before), len(after), len(denied)) == (203, 21, 27, 176)
    assert set(orig) == set(after) | denied and not (set(after) & denied)
    assert before.items() <= after.items()
    restored = {
        (
            ("GET" if path in GETS else "POST"),
            path.replace("ident-b", "{person_id}" if path == STORY else "{identity_id}").replace(
                "np-b", "{notification_id}"
            ),
        )
        for path in ROUTES
    }
    assert set(after) - set(before) == restored
    for pair, (policy, ref) in after.items():
        assert policy == POLICY[pair]
        src, test = ref.split("::")
        assert test in {
            node.name
            for node in ast.parse((ROOT / src).read_text()).body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }, ref


@pytest.mark.parametrize("path", [ONE, ALL])
def test_27_rejected_membership_cache(w, path):
    w.user = w.viewer
    url = PREFIX + "/notifications"
    assert "Subject np-b" in w.c.get(url).text
    w.owners["b-id"].remove("b_only")
    w.owners["a-id"].add("b_only")
    assert send(w, path).status_code == 503 and not w.writes and w.checks.count("b-id") >= 2
    after = w.c.get(url)
    retry = send(w, DISC)
    assert "Subject np-b" not in after.text and "1900s" not in retry.text, (
        after.status_code,
        "Subject np-b" in after.text,
        "1900s" in retry.text,
        w.checks,
    )


@pytest.mark.parametrize("path", [ALL, STORY, ONE])
def test_28_real_follow(w, path):
    # Starlette's in-process transport performs the 307 replay, with matching localhost Origin.
    w.user = w.viewer if path != STORY else None
    url = PREFIX + path.replace("np-b", "np-a").replace("ident-b", "ident-joint") + "/"
    response = w.c.post(url, data={"text": TEXT} if path == STORY else None, headers=GOOD, follow_redirects=True)
    assert all(r.url.host == "localhost" for r in [*response.history, response])
    details = (
        [r.status_code for r in response.history],
        response.status_code,
        response.request.method,
        response.url.path,
        read(w),
        [(row["identity_id"], row["data"]["community_id"]) for row in w.a],
    )
    assert "np-a" not in read(w) and all(row["data"]["community_id"] == "b-id" for row in w.a), details


@pytest.mark.parametrize("path", GETS)
def test_29_foreign_hint(w, path):
    for headers in (HX, {}):
        r = w.c.request("GET", PREFIX + path, headers=headers, data={"identity_id": "ident-a", "photo_id": "a_only"})
        assert r.status_code in (200, 404)
        clean(r)
        if r.status_code == 200 and path == NEAR:
            assert "neighbors-loading-ident-b" in r.text
        res = send(w, path, headers=headers, suffix="?surnames=Alpha&next=//else.invalid/&people=ident-a")
        assert res.status_code in (200, 404)
        assert "else.invalid" not in res.text and "Alpha" not in res.text
        clean(res)


@pytest.mark.parametrize("path", [ONE, ALL])
def test_30_recipient_change_before_render(w, path, monkeypatch):
    from app import notification_routes as nr

    original = nr._owned_notices
    selected = []

    def change(*a, **kw):
        rows = original(*a, **kw)
        selected.append(len(rows))
        if len(selected) == 2:
            w.user = None
        return rows

    monkeypatch.setattr(nr, "_owned_notices", change)
    r = send(w, path)
    assert len(selected) == 2 and read(w)
    assert r.status_code == 503 and not r.content
