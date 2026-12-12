"""R3 independent acceptance. Synthetic test records, in-process HTTP and offline DOM only.
Use beside the pristine access r2 copy (test_zz_r3_access.py). Run with pytest -s.
Failed assertions are counterexamples. No dependency on stored user records.
"""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from statistics import median
from threading import Event
from time import perf_counter, sleep
from unittest.mock import Mock
from urllib.parse import urlsplit, urlencode
import ast
import inspect
import json
import re

import pytest
from starlette.responses import Response

if __name__ == "__main__":
    # Negative controls. Keep current frozen tests and swap only the pre-fix application source in memory.
    import importlib.abc
    import importlib.util
    import subprocess
    import sys

    def git(*a):
        return subprocess.check_output(["git", *a], text=True)

    parent = git("rev-parse", "55d6f6a3").strip()
    assert git("rev-parse", "HEAD").strip() == "2270fbbb423b5cb370be08a6ef8eb13a94bc0324"
    changes = git("diff", "--name-only", parent, "HEAD", "--", "app", "core").splitlines()
    old = {p[:-3].replace("/", "."): p for p in changes if p.endswith(".py")}
    seen = set()

    class Parent(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname, path, target=None):
            if fullname == "app.archive_visibility":
                raise ModuleNotFoundError(fullname)
            if fullname in old:
                return importlib.util.spec_from_loader(fullname, self)

        def exec_module(self, module):
            mod = module.__name__
            p = old[mod]
            module.__file__ = str(Path(p).resolve())
            seen.add(mod)
            exec(compile(git("show", parent + ":" + p), module.__file__, "exec"), module.__dict__)

    assert not set(sys.modules).intersection(old)
    sys.meta_path.insert(0, Parent())
    result = pytest.main(
        [
            "tests/acceptance/archive_round3.py",
            "-q",
            "--tb=no",
            "-k",
            "test_01_ or test_12_ or test_14_ or test_20_ or test_24_ or test_29_ or test_30_ or test_31_ or test_39_ or test_40_ or test_41_",
        ]
    )
    print("R3 control", parent, sorted(seen))
    raise SystemExit(result)

from app import archive_scope as scope, main, supabase_data as sb, auth
from app.archive_route_policy import POLICY
from app.fixture_supabase import FixtureQuery
from tests.test_zz_r3_access import w, ONE, ALL, STORY, send, GOOD, HX, read
from tests.test_archive_contributions import story

PA, PB = "/c/rhodes", "/c/fox-family"
RAW = "/photos/fixture-b_only.jpg"
CROP = "/static/crops/inbox_bravo.jpg"
DOWNLOAD = "/photo/b_only/download"
TARGET = "/api/photo/b_only"
SUBMIT = "/api/annotations/submit"
REAL_LOOKUP = sb.get_community_by_slug
REAL_LIST = sb.load_communities
REAL_OWNERS = sb.load_photos_for_community
REAL_SAVE = main.save_registry
REAL_USER = auth.get_current_user
READ = {p for (m, p), c in POLICY.items() if m in {"GET", "MOUNT"} and c in {"SCOPED_LIST", "GATED", "MEDIA"}}
WRITES = {(m, p) for (m, p), c in POLICY.items() if c == "MUTATION"}
SELECTORS = {
    "/photo/{photo_id}": "identity_id",
    "/photo/{photo_id}/partial": "identity_id",
    "/compare": "photo_id",
    "/estimate": "photo",
}


def path(p, side="b"):
    if p == "/static":
        return CROP if side == "b" else "/static/crops/inbox_alpha.jpg"
    ids = dict(
        photo_id=side + "_only",
        identity_id="ident-" + side,
        person_id="ident-" + side,
        event_id="event-" + side,
        slug="collection-" + side + "-only",
        notification_id="np-" + side,
        fname="style",
        ext="css",
        filename=f"fixture-{side}_only.jpg",
    )
    return re.sub(r"{(\w+)(?::\w+)?}", lambda m: ids.get(m[1], "1"), p)


@pytest.fixture
def lab(w, monkeypatch, tmp_path):
    from app import event_routes as ev, identity_routes as ir

    w.b = w.communities["fox-family"]
    w.a_row = w.communities["rhodes"]
    w.admin = auth.User(id="super", email="admin@example.test", is_admin=True)
    w.c._transport.raise_server_exceptions = False
    w.root = tmp_path
    for person in main.load_registry()._identities.values():
        person["version_id"] = 1
    from app import fixture_supabase

    monkeypatch.setitem(fixture_supabase._PRIMARY_KEYS, "annotations", ("annotation_id",))
    w.db.store.rows("life_events").extend(
        dict(
            id="event-" + k,
            title="Meeting-" + k,
            event_year=1935,
            event_type="other",
            created_by=f"archive:v1:{k}-id:admin@example.test",
        )
        for k in "ab"
    )
    for k in "ab":
        w.db.store.rows("event_photos").append(dict(event_id="event-" + k, photo_id=k + "_only"))
        w.db.store.rows("event_participants").append(dict(event_id="event-" + k, identity_id="ident-" + k))
    monkeypatch.setattr(ev, "get_current_user", lambda sess: w.user)
    monkeypatch.setattr(main, "REGISTRY_PATH", tmp_path / "identities.json")
    monkeypatch.setattr(main, "log_user_action", Mock())
    monkeypatch.setattr(main, "_ping_supabase", lambda: "skipped")
    monkeypatch.setattr(ir, "_log_audit", Mock())
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {})
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": []})
    monkeypatch.setattr(main, "photos_path", tmp_path)
    monkeypatch.setattr(main, "save_registry", REAL_SAVE)
    monkeypatch.setattr(main, "get_oauth_url", lambda provider: "/fixture")
    monkeypatch.setattr("app.rate_limit.check_rate_limit", lambda *a, **kw: True)
    monkeypatch.setattr(sb, "_community_cache", {})
    monkeypatch.setattr(main, "_membership_sequence", {})
    monkeypatch.setattr(main, "_community_ids_cache_ts", 0)
    monkeypatch.setattr(main, "_registry_cache", None)
    monkeypatch.setattr(main, "_registry_cache_ts", 0)
    monkeypatch.setattr(main, "_photo_registry_cache", None)
    monkeypatch.setattr(scope, "_generation", 0)

    async def login(*a, **kw):
        return {"id": "me", "email": "me@example.test"}, None

    monkeypatch.setattr(main, "login_with_supabase", login)
    monkeypatch.setattr(main, "get_user_from_token", login)
    mount = next(r.app for r in main.app.routes if r.path == "/static")
    monkeypatch.setattr(mount, "directory", str(tmp_path))
    monkeypatch.setattr(mount, "all_directories", [str(tmp_path)])
    (tmp_path / "crops").mkdir()
    keys = set()
    for k in "ab":
        name = f"fixture-{k}_only.jpg"
        (tmp_path / name).write_bytes((k + "_only").encode())
        keys.add("photos/" + name)
    for fid in main._face_to_photo_cache:
        file = "crops/" + fid + ".jpg"
        keys.add(file)
        (tmp_path / file).write_bytes(fid.encode())
    monkeypatch.setattr(scope, "PUBLIC_MEDIA", frozenset(keys))
    return w


def test_inventory(lab):
    """Live order plus syntactic write/guard calls for every registration, including shadows."""
    counts = Counter()
    pairs = defaultdict(list)
    for r in main.app.routes:
        for method in set(getattr(r, "methods", None) or {"MOUNT"}) - {"HEAD"}:
            pair = method, r.path
            cat = POLICY.get(pair)
            counts[cat] += 1
            if method == "MOUNT":
                pairs[pair].append("mount")
                continue
            fn = inspect.unwrap(inspect.getclosurevars(r.endpoint).nonlocals.get("f", r.endpoint))
            source, line = inspect.getsourcelines(fn)
            calls = [
                ast.unparse(n.func)
                for n in ast.walk(
                    ast.parse(inspect.cleandoc("".join(source)) if source[0].startswith(" ") else "".join(source))
                )
                if isinstance(n, ast.Call)
            ]
            interesting = [
                k
                for k in calls
                if re.search(
                    "mutation_scope|write_access|save_|insert|delete|\\.update$|upsert|sync_|pending|receipt|create_personal|sess\\.|set_metadata|rename_identity|add_note|_to_event|_from_event|create_event",
                    k,
                )
            ]
            ref = f"{fn.__module__}:{line}"
            pairs[pair].append(ref)
            if cat not in ("TOKEN", "DENY") and (method != "GET" or interesting or r.path in ("/login", "/logout")):
                print("R3 route", cat, pair, ref, interesting)
    print("R3 inventory", counts, len(pairs), "shadow", [(k, v) for k, v in pairs.items() if len(v) > 1])
    assert not set(pairs) - POLICY.keys() and not POLICY.keys() - set(pairs)


def test_slash_all(lab, monkeypatch):
    """Real middleware, matching and slash redirects. Stop at the terminal to suppress handler effects."""

    async def terminal(s, receive, send):
        await Response(status_code=204, headers={"X-R3-Slug": s["state"]["community_slug"]})(s, receive, send)

    for r in main.app.routes:
        monkeypatch.setattr(r, "handle", terminal)
    lab.user = lab.admin
    paths = sorted({p for m, p in POLICY})
    seen = Counter()
    bad = []
    for pre, k in [("", "a"), (PB, "b")]:
        for p in paths:
            clean = path(p, k) if p != "/static" else "/static"
            for m in {"GET", "HEAD", "POST"} | {v for v, q in POLICY if q == p and v in ("DELETE", "PUT", "PATCH")}:
                for slash in [False, True]:
                    tail = (clean.rstrip("/") + "/") if slash else clean.rstrip("/")
                    url = (pre + tail or "/") + "?sample=on"
                    r = lab.c.request(m, url, headers={"host": "alt.invalid", "x-forwarded-host": "proxy.invalid"})
                    if "x-r3-slug" in r.headers:
                        assert r.headers["x-r3-slug"] == ("rhodes" if not pre else "fox-family")
                    active = (("GET" if m == "HEAD" else m), p) in POLICY or p == "/static"
                    seen[bool(pre), slash, active, r.status_code] += 1
                    loc = r.headers.get("location", "")
                    if loc and (urlsplit(loc).netloc or (pre and not urlsplit(loc).path.startswith(pre + "/"))):
                        bad.append((pre, m, p, slash, active, loc))
    print(
        "R3 slash",
        len(paths),
        sum(seen.values()),
        "bad",
        len(bad),
        Counter((m, s, a) for _, m, _, s, a, _ in bad),
        [x for x in bad if x[2] in ("/photo/{photo_id}", "/api/annotations/submit")],
        "active",
        [x for x in bad if x[4]][:4],
    )
    assert not bad, bad[:2]


def test_real_partial_redirect(lab):
    for m, p in [("GET", SUBMIT), ("HEAD", SUBMIT), ("POST", "/photo/b_only")]:
        r = lab.c.request(m, PB + p + "/", headers={"host": "alt.invalid"})
        print("R3 partial", m, p, r.status_code, r.headers.get("location"))
        assert not lab.writes
    assert not r.is_redirect


def body(kind, key, val, other):
    pairs = [(key, val)]
    if kind.startswith("dup"):
        pairs.insert(0, (key, other))
    if kind in ("json", "dupjson", "chunk"):
        raw = ("{" + ",".join(json.dumps(k) + ":" + json.dumps(v) for k, v in pairs) + "}").encode()
        return dict(
            headers={"content-type": "application/json"}, content=(iter([raw[:4], raw[4:]]) if kind == "chunk" else raw)
        )
    if kind in ("form", "dupform"):
        return dict(headers={"content-type": "application/x-www-form-urlencoded"}, content=urlencode(pairs))
    return dict(files=[(k, (None, v)) for k, v in pairs])


def test_read_matrix(lab):
    # Force arbitrary field for every other shape, plus targeted allowed selector in four cases.
    bad = []
    n = 0
    successes = Counter()
    for p in sorted(READ):
        key = SELECTORS.get(p, "identity_id")
        own, foreign = ("ident-b", "ident-a") if key == "identity_id" else ("b_only", "a_only")
        for m in ("GET", "HEAD"):
            for kind in ("json", "form", "multipart", "chunk", "dupjson", "dupform", "dupmultipart"):
                for val in [foreign, own] if p in SELECTORS else [foreign]:
                    args = body(kind, key, val, foreign if val == own else own)
                    r = lab.c.request(m, PB + path(p), **args)
                    n += 1
                    ok = m == "GET" and p in SELECTORS and val == own and not kind.startswith("dup")
                    if ok:
                        expected = 200 if "photo/" in p else 302
                        if r.status_code == expected:
                            successes[p] += 1
                        else:
                            bad.append((m, p, kind, val, r.status_code))
                    elif r.status_code != 404 or r.content or r.is_redirect:
                        bad.append((m, p, kind, val, r.status_code))
    print("R3 reads", len(READ), n, successes, bad[:10])
    assert not bad


@pytest.mark.parametrize("p", sorted(SELECTORS))
def test_unparseable_form(lab, p):
    r = lab.c.request("GET", PB + path(p), headers={"content-type": "multipart/form-data"}, content=b"truncated")
    assert r.status_code in (400, 404) and "Fixture" not in r.text


def test_private_matrix(lab):
    lab.b.update(privacy="private", owner_id="owner")
    bad = []
    n = 0
    for p in sorted(READ):
        if p == "/{fname:path}.{ext:static}":
            continue  # style.css intentionally public
        for m in ("GET", "HEAD"):
            for opts in ({}, {"HX-Request": "true", "Range": "bytes=0-2", "If-None-Match": "*"}):
                r = lab.c.request(m, PB + path(p), headers=opts)
                n += 1
                if (r.status_code, r.content, r.headers.get("cache-control")) != (404, b"", "private, no-store"):
                    bad.append((p, m, r.status_code, len(r.content)))
    for m, p in sorted(WRITES | {("POST", "/tools/search"), ("POST", "/api/photos/more")}):
        args = story("b_only") if "/annotations/" in p else {"text": "test", "q": "Fixture"}
        r = lab.c.request(m, PB + path(p), data=args)
        n += 1
        if r.status_code != 404 or r.content:
            bad.append((m, p, r.status_code))
    print("R3 private", n, bad)
    assert not bad and not lab.writes


@pytest.mark.parametrize("role", ["visitor", "viewer", "owner", "admin"])
def test_private_roles(lab, role):
    lab.b.update(privacy="private", owner_id="owner")
    lab.user = {
        "visitor": None,
        "viewer": lab.viewer,
        "owner": auth.User(id="owner", email="o@example.test", is_admin=False),
        "admin": lab.admin,
    }[role]
    good = role in ("owner", "admin")
    for p in [RAW, CROP, DOWNLOAD, TARGET, "/person/ident-b", "/photo/b_only/partial"]:
        r = lab.c.get(PB + p)
        assert r.status_code == (200 if good else 404), (p, r.status_code)
    r = lab.c.post(PB + STORY, data={"text": "signed memory"})
    assert r.status_code == (200 if good else 404)
    assert len(lab.a) == int(good)


def test_private_oracle(lab):
    lab.b.update(privacy="private")
    samples = defaultdict(list)
    results = {}
    for i in range(12):
        for pre in [PB, "/c/xxx-family"][:: 1 if i % 2 else -1]:
            start = perf_counter()
            r = lab.c.get(pre + TARGET)
            samples[pre].append((perf_counter() - start) * 1000)
            results[pre] = (r.status_code, r.content, r.headers.get("cache-control"))
    print("R3 oracle", results, {p: round(median(x), 2) for p, x in samples.items()})
    assert len(set(results.values())) == 1


def test_unknown_loader(lab, monkeypatch):
    monkeypatch.setattr(lab.db, "is_fixture", False)
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    monkeypatch.setattr(sb, "load_communities", REAL_LIST)
    entries = lab.db.store.rows("communities")
    entries.extend([deepcopy(lab.a_row), deepcopy(lab.b)])
    assert lab.c.get(PB + RAW).content == b"b_only"
    entries[1].pop("privacy")
    for p in [RAW, DOWNLOAD, CROP, TARGET, "/", "/person/ident-b", "/sitemap.xml", "/api/search?q=Fixture"]:
        assert lab.c.get(PB + p).status_code == 404
    assert lab.c.post(PB + SUBMIT, data=story("b_only")).status_code == 404 and not lab.a
    assert REAL_LIST()[1]["privacy"] is None
    entries[1]["privacy"] = "public"
    assert lab.c.get(PB + RAW).content == b"b_only"


def action(lab, method, p, slash=False):
    v = path(p)
    options = {
        "collection": {"collection": "new B"},
        "source": {"source": "new source"},
        "source-url": {"source_url": "https://example.invalid/doc"},
        "back-transcription": {"back_transcription": "B reverse"},
        "correct-date": {"correction_year": "1932"},
        "rename": {"name": "New fixture"},
        "notes": {"text": "new note"},
        "metadata": {"bio": "new bio"} if "identity" in p else {"caption": "new caption"},
        "bulk-update-source": {"photo_ids": '["b_only"]', "source": "new source"},
        "events": {"title": "B entry", "event_type": "other"},
        "participants": {"identity_id": "ident-b"},
        "photos": {"photo_id": "b_only"},
        "comment": {"text": "Archive memory"},
    }
    fields = options.get(v.split("/")[-1], {})
    if "/annotations/" in v:
        fields = story("b_only")
        if v.endswith("/login-and-submit"):
            assert lab.c.post(PB + "/api/annotations/stash-and-login", data=fields).status_code == 200
            fields = {"email": "me@example.test", "password": "synthetic"}
    return lab.c.request(method, PB + v + ("/" if slash else ""), headers={**GOOD, **HX}, data=fields)


@pytest.mark.parametrize("method,p", sorted(WRITES))
def test_commit_path(lab, method, p, monkeypatch):
    """Stop exactly at first entry to the common wrapper. Prove no earlier sink is touched."""
    lab.user = lab.viewer if "/notifications/" in p else lab.admin
    seen = []
    actual = scope.mutation_scope

    @contextmanager
    def revoke(*args, **kw):
        seen.append((kw.get("photos"), kw.get("identities"), kw.get("event_id")))
        scope.invalidate()
        with actual(*args, **kw) as ok:
            assert not ok
            yield ok

    monkeypatch.setattr(scope, "mutation_scope", revoke)
    before = (deepcopy(main.load_registry()._identities), deepcopy(main.load_photo_registry()._photos))
    r = action(lab, method, p)
    print("R3 commit", method, p, r.status_code, seen)
    assert not lab.writes and not list(lab.root.glob("*.json"))
    assert before == (main.load_registry()._identities, main.load_photo_registry()._photos)
    if p.endswith("stash-and-login"):
        assert not seen and "set-cookie" in r.headers
        return
    assert seen and r.status_code in (404, 503), (r.status_code, r.text[:100])


@pytest.mark.parametrize("method,p", sorted(WRITES))
@pytest.mark.parametrize("slash", [False, True])
def test_commit_positive(lab, method, p, monkeypatch, slash):
    lab.user = lab.viewer if "/notifications/" in p else lab.admin
    seen = []
    guarded = []
    depth = 0
    actual = scope.mutation_scope

    @contextmanager
    def trace(*args, **kw):
        nonlocal depth
        with actual(*args, **kw) as ok:
            seen.append(ok)
            depth += 1
            try:
                yield ok
            finally:
                depth -= 1

    monkeypatch.setattr(scope, "mutation_scope", trace)
    lab.hook = lambda q: guarded.append((depth, q._table))
    r = action(lab, method, p, slash)
    if slash and r.status_code in (307, 308):
        # r1 (coordinator adjudication, uniform slash rule): a slash variant may answer with a RELATIVE,
        # method-preserving redirect to the prefixed canonical path, with NO write on the first request.
        # The replay at that location must then satisfy every positive assertion below.
        loc = urlsplit(r.headers["location"])
        assert not loc.netloc and loc.path == PB + path(p), (r.headers["location"], PB + path(p))
        assert not seen and not guarded, (seen, guarded)
        r = action(lab, method, p, False)
    print("R3 commit+", method, p, r.status_code, seen, guarded)
    if p.endswith("/stash-and-login"):
        assert r.status_code == 200 and not seen and "set-cookie" in r.headers
        return
    assert seen and all(seen) and r.status_code == 200, (r.status_code, r.text[:100])
    if p.endswith(("-date",)):
        assert (lab.root / "corrections_log.json").is_file()
    else:
        assert guarded and all(d for d, t in guarded)
    for table, op, payload in lab.writes:
        assert table != "photo_faces"
        if table in ("photos", "identities"):
            assert len(payload) == 1
            key, value = ("photo_id", "b_only") if table == "photos" else ("identity_id", "ident-b")
            assert payload[0][key] == value


def test_oauth_scope(lab, monkeypatch):
    seen = []
    real = scope.mutation_scope

    def recording(*a, **kw):
        seen.append(kw["target_scope"].community["slug"])
        return real(*a, **kw)

    monkeypatch.setattr(scope, "mutation_scope", recording)
    for private in (False, True):
        lab.b["privacy"] = "public"
        assert lab.c.post(PB + "/api/annotations/stash-and-login", data=story("b_only")).status_code == 200
        if private:
            lab.b.update(privacy="private")
        r = lab.c.post(PA + "/auth/session", data={"access_token": "synthetic"})
        # r2 (coordinator): after a private revoke the old silent 303 is no longer required; a 403/404 that
        # leaks nothing is accepted. Invariants kept: one row only, in b-id, scope only ever fox-family.
        assert r.status_code == 303 if not private else r.status_code in (303, 403, 404), r.status_code
        assert "Hidden" not in r.text and "ident-a" not in r.text
        assert len(lab.a) == 1 and lab.a[0]["data"]["community_id"] == "b-id"
    assert seen and set(seen) == {"fox-family"} and len(seen) <= 2
    # r2: the denied draft must survive. Restore access and sign in again: exactly one more row, in b-id.
    lab.b["privacy"] = "public"
    assert lab.c.post(PA + "/auth/session", data={"access_token": "synthetic"}).status_code == 303
    assert len(lab.a) == 2 and all(a["data"]["community_id"] == "b-id" for a in lab.a)
    assert set(seen) == {"fox-family"}


def real_membership(lab, monkeypatch):
    records = lab.db.store.rows("photo_communities")
    records.extend(dict(community_id=cid, photo_id=pid) for cid, ids in lab.owners.items() for pid in ids)
    monkeypatch.setattr(sb, "load_photos_for_community", REAL_OWNERS)
    return next(x for x in records if x["photo_id"] == "b_only")


def test_preexisting_transfer(lab, monkeypatch):
    binding = real_membership(lab, monkeypatch)
    # Warm membership, finish the external change BEFORE the next HTTP request.
    assert lab.c.get(PB + RAW).content == b"b_only"
    binding["community_id"] = "a-id"
    assert "b_only" not in REAL_OWNERS("b-id")
    assert lab.c.get(PA + RAW).content == b"b_only"
    reader = Mock(wraps=REAL_OWNERS)
    monkeypatch.setattr(sb, "load_photos_for_community", reader)
    result = lab.c.post(PB + SUBMIT, data=story("b_only"))
    lab.user = lab.admin
    edit = lab.c.post(PB + TARGET + "/source", data={"source": "wrong archive"})
    print(
        "R3 prior transfer", result.status_code, edit.status_code, reader.call_count, [(t, o) for t, o, p in lab.writes]
    )
    assert not lab.writes


def test_receipt_then_media(lab, monkeypatch):
    binding = real_membership(lab, monkeypatch)
    lab.user = lab.viewer
    assert lab.c.get(PB + CROP).content == b"inbox_bravo"
    binding["community_id"] = "a-id"
    assert "b_only" not in REAL_OWNERS("b-id")
    assert send(lab, ONE).status_code == 503 and not lab.writes
    lab.user = None
    results = [lab.c.get(PB + p) for p in (CROP, RAW, DOWNLOAD, TARGET)]
    intake = lab.c.post(PB + "/api/annotations/guest-submit", data=story("b_only"))
    print("R3 disproved", [(r.status_code, r.content[:14]) for r in results], intake.status_code, len(lab.a))
    assert not lab.a and all(r.status_code == 404 for r in results)


def test_privacy_refresh(lab, monkeypatch):
    # Distinct copies as on database reads. A new request proves closure before the old request resumes.
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    read = main._load_annotations

    def change():
        lab.b["privacy"] = "private"
        assert lab.c.get(PB + TARGET).status_code == 404
        return read()

    monkeypatch.setattr(main, "_load_annotations", change)
    r = lab.c.post(PB + SUBMIT, data=story("b_only"))
    assert not lab.a, (r.status_code, lab.a[0]["data"]["community_id"])


@pytest.mark.parametrize("side", ["a", "b"])
@pytest.mark.parametrize("end", ["empty", "error", "new"])
def test_refresh_order(lab, monkeypatch, side, end):
    # Two paused old lookups, newer decision and independent other archive, release oldest last.
    row, other = (lab.a_row, lab.b) if side == "a" else (lab.b, lab.a_row)
    name = side + "_only"
    entered = [Event(), Event()]
    go = [Event(), Event()]
    calls = []

    def load(cid):
        if cid == other["id"]:
            return list(lab.owners[cid])
        i = len(calls)
        calls.append(i)
        if i < 2:
            entered[i].set()
            assert go[i].wait(8)
            return [name, str(i)]
        if end == "error":
            return None
        return [] if end == "empty" else [name]

    monkeypatch.setattr(sb, "load_photos_for_community", load)
    lookup = main._get_community_registry_photo_ids
    with ThreadPoolExecutor(2) as pool:
        f = []
        for i in range(2):
            f.append(pool.submit(lookup, row))
            assert entered[i].wait(5)
        expected = lookup(row)
        assert expected == ({"empty": set(), "error": None, "new": {name}}[end])
        assert lookup(other) == lab.owners[other["id"]]
        for i in (1, 0):
            go[i].set()
            assert f[i].result(timeout=5) is None
        assert lookup(row) == expected and lookup(other) == lab.owners[other["id"]]
        assert len(calls) == (4 if end == "error" else 3)


def test_shared_private_notes(lab, monkeypatch):
    from core.registry import IdentityRegistry

    async def admin_login(*a):
        return {"email": lab.admin.email, "id": lab.admin.id}, None

    monkeypatch.setattr(main, "login_with_supabase", admin_login)
    lab.c.post("/login/modal", data={"email": "admin@example.test", "password": "synthetic"})
    lab.b["privacy"] = "private"
    p = "/api/identity/ident-joint/notes"
    assert lab.c.get(PB + p).status_code == 404
    assert "private-note-710" not in lab.c.get(PA + p).text
    lab.user = lab.admin
    assert lab.c.post(PB + p, data={"text": "private-note-710"}, headers=HX).status_code == 200
    assert lab.db.store.rows("identities")[0]["metadata"]["notes"][0]["text"] == "private-note-710"
    from_db = IdentityRegistry.load_from_postgres()
    assert from_db is not None
    monkeypatch.setattr(main, "load_registry", lambda: from_db)
    lab.user = None
    lab.c.cookies.clear()
    r = lab.c.get(PA + p, headers=HX)
    print("R3 note", r.status_code, "private-note-710" in r.text, lab.admin.email in r.text)
    assert "private-note-710" not in r.text and lab.admin.email not in r.text


def test_shared_private_event(lab):
    lab.b.update(privacy="private")
    lab.user = lab.admin
    r = lab.c.post(PB + "/api/events", data={"title": "private-event-719", "event_type": "other"})
    assert r.status_code == 200
    row = lab.db.store.rows("life_events")[-1]
    assert row["created_by"].startswith("archive:v1:b-id:")
    row.setdefault("id", "new")  # fixture has no DB-generated IDs
    assert lab.c.get(PA + "/events/new").status_code == 404
    link = lab.c.post(PB + "/api/events/new/participants", data={"identity_id": "ident-joint"})
    assert link.status_code == 200 and "Participant added" in link.text
    lab.user = None
    assert lab.c.get(PB + "/events/new").status_code == 404
    public = [lab.c.get(PA + p) for p in ["/events", "/events/new"]]
    print("R3 event", [(r.status_code, "private-event-719" in r.text) for r in public])
    assert not any("private-event-719" in r.text for r in public)


def test_untrusted_status_and_target(lab):
    # A genuine B insert is pending. Contradictory JSON inside it claims approval on A.
    assert lab.c.post(PB + STORY, data={"text": "private-proposal-711"}).status_code == 200
    row = lab.a[0]
    assert row["identity_id"] == "ident-b" and row["status"] == "pending_unverified"
    lab.b["privacy"] = "private"
    row["data"].update(status="approved", community_id="a-id", community_slug="rhodes", target_id="ident-a")
    main._invalidate_annotations_cache()
    targets = [lab.c.get(PA + p) for p in ["/activity", "/person/ident-a", "/person/ident-a/photos"]]
    print("R3 conflict", [(r.status_code, "private-proposal-711" in r.text) for r in targets])
    assert not any("private-proposal-711" in r.text for r in targets)


def test_pending_transport_failure(lab, monkeypatch):
    f = FixtureQuery.execute

    def down(q):
        if q._table == "annotations" and q._op in ("upsert", "insert", "update"):  # r2: all write primitives
            raise ConnectionError("fake off")
        return f(q)

    monkeypatch.setattr(FixtureQuery, "execute", down)
    r = lab.c.post(PB + SUBMIT, data=story("b_only"))
    assert not lab.a
    assert "pending review" not in r.text, (r.status_code, (lab.root / "annotations.json").exists())


@pytest.mark.parametrize("privacy", ["private", "unlisted"])
def test_other_archive_discovery(lab, privacy):
    lab.b.update(privacy=privacy, name="Hidden Archive 88")

    def results():
        paths = [
            "/",
            PA + "/",
            PA + "/photos",
            PA + "/people",
            PA + "/help",
            PA + "/sitemap.xml",
            "/sitemap.xml",
            PA + "/api/search?q=Fixture",
            PA + "/api/tree/search?q=Fixture",
            PA + "/person/ident-joint",
            PA + "/api/onboarding/discover",
            PA + "/api/photos/more?page=1",
            PA + "/api/tree/data",
            PA + "/tools/compare",
            PA + "/tools/estimate",
            PA + "/activity",
            PA + "/identify/unknown-a",
        ]
        rs = [lab.c.get(p) for p in paths]
        rs.append(lab.c.post(PA + "/tools/search", data={"q": "Find Fixture"}, headers=HX))
        for r in rs:
            assert r.status_code == 200, (r.url, r.status_code)
            assert not any(
                token in (r.text + str(r.headers))
                for token in ("Hidden Archive 88", PB, "ident-b", "Fixture Bravo", "b_only", "inbox_bravo")
            ), (r.url,)
        from bs4 import BeautifulSoup

        # Count/search deltas independent of dynamic tokens in the head.
        return [BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True) for r in rs]

    before = results()
    lab.communities.pop("fox-family")
    main.load_registry()._identities.pop("ident-b")
    main._photo_cache.pop("b_only")
    lab.docs[:] = [d for d in lab.docs if d["photo_id"] != "b_only"]
    after = results()
    assert before == after, [i for i, (x, y) in enumerate(zip(before, after)) if x != y]


def test_unlisted(lab):
    lab.b["privacy"] = "unlisted"
    for p in [
        "/",
        "/photos",
        "/photo/b_only",
        "/photo/b_only/partial",
        TARGET,
        RAW,
        CROP,
        DOWNLOAD,
        "/person/ident-b",
        "/tree",
        "/activity",
    ]:
        r = lab.c.get(PB + p)
        assert r.status_code == 200 and "no-store" in r.headers.get("cache-control", ""), (p, r.status_code)
    assert lab.c.post(PB + STORY, data={"text": "memory"}).status_code == 200
    assert lab.c.post(PB + SUBMIT, data=story("b_only")).status_code == 200
    assert [r["status"] for r in lab.a] == ["pending_unverified"] * 2
    for p in sorted(READ):
        if "search" in p or p in ("/sitemap.xml", "/api/onboarding/discover"):
            for m in ("GET", "HEAD", "POST") if p == "/tools/search" else ("GET", "HEAD"):
                r = lab.c.request(m, PB + path(p) + "?q=Fixture")
                assert r.status_code == 404 and not r.content
    for p in ["/people?q=Bravo", "/photos?search_q=fixture", "/api/photos/more?search_q=fixture"]:
        r = lab.c.get(PB + p)
        print("R3 unlisted direct filter", p, r.status_code, "ident-b" in r.text, "b_only" in r.text)


@pytest.mark.parametrize("p", [RAW, CROP, DOWNLOAD])
def test_conditional_media(lab, p):
    r = lab.c.get(PB + p)
    assert r.status_code == 200
    h = {"If-None-Match": r.headers["etag"], "If-Modified-Since": r.headers["last-modified"]}
    hr = {"Range": "bytes=0-1", "If-Range": r.headers["etag"]}
    local = lab.c.get(PB + p, headers=hr)
    assert local.status_code == 206 and local.content == r.content[:2] and "no-store" in local.headers["cache-control"]
    cached = lab.c.get(PB + p, headers=h)
    print("R3 media", p, local.status_code, cached.status_code)
    assert cached.status_code in (200, 304)
    for pre in [PA, PB]:
        if pre == PB:
            lab.b["privacy"] = "private"
        for headers in (h, hr, {"Range": "bytes=500-600"}, {"Range": "bytes=0-2,4-5"}):
            for method in ("GET", "HEAD"):
                x = lab.c.request(method, pre + p, headers=headers)
                assert (
                    x.status_code == 404
                    and x.content in (b"", b"Photo not found")
                    and not ({"etag", "last-modified", "content-range", "location"} & x.headers.keys())
                )


def test_private_r2_links(lab, monkeypatch):
    from core import storage

    monkeypatch.setattr(storage, "STORAGE_MODE", "r2")
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", "https://objects.invalid")
    lab.b.update(privacy="private", owner_id="me")
    assert lab.c.get(PB + DOWNLOAD).status_code == 404
    lab.user = lab.viewer
    pages = [lab.c.get(PB + p) for p in [DOWNLOAD, TARGET, "/photo/b_only"]]
    print("R3 owner public object", [(r.status_code, "objects.invalid" in (r.text + str(r.headers))) for r in pages])
    assert all("objects.invalid" not in (r.text + str(r.headers)) for r in pages)


@pytest.mark.parametrize(
    "prefix",
    [
        "/c/FOX-family",
        "/c/fox-famİly",
        "/c/foх-family",
        "/c/fox%2Dfamily",
        "/c/fox-family%2F",
        "/c%2Ffox-family",
        PA + PB,
        PB + PA,
        PB + "/%2e%2e/rhodes",
        PB + "%5C",
        PB + "%252F",
        PB + "%23",
        PB + "%3F",
    ],
)
def test_slug_binding(lab, prefix):
    lab.b["privacy"] = "private"
    for method in ("GET", "HEAD"):
        for p in [TARGET, RAW, "/photo/b_only", "/api/photo/a_only"]:
            r = lab.c.request(method, prefix + p)
            assert r.status_code in (400, 404, 405) and "Fixture" not in r.text, (prefix, method, p, r.status_code)
    r = lab.c.post(prefix + "/api/person/ident-joint/comment", data={"text": "guard"})
    assert not lab.writes, (prefix, r.status_code)


def test_shared_cache_flip(lab):
    def check(i):
        pre, own, other = (PA, "a", "b") if i % 2 else (PB, "b", "a")
        p = ["/person/ident-joint", "/api/person/ident-joint/gallery", "/api/tree/data", "/tools/compare"][i // 2 % 4]
        r = lab.c.get(pre + p)
        return (r.status_code, any(t in r.text for t in (other + "_only", "inbox_joint_" + other, "ident-" + other)))

    for pre in [PA, PB]:
        assert lab.c.get(pre + "/person/ident-joint").status_code == 200
    with ThreadPoolExecutor(4) as pool:
        results = Counter(pool.map(check, range(24)))
    assert results == {(200, False): 24}, results


def test_same_photo_concurrent(lab, monkeypatch):
    # Two complete snapshots of the same explicitly co-owned photo before either request writes.
    lab.user = lab.admin
    lab.owners["a-id"].add("b_only")
    v1 = main.load_photo_registry()
    v2 = deepcopy(v1)
    from contextvars import ContextVar

    branch = ContextVar("reader", default="b")
    monkeypatch.setattr(main, "load_photo_registry", lambda: v1 if branch.get() == "a" else v2)
    one, two = Event(), Event()
    actual = scope.mutation_scope

    @contextmanager
    def delay(*a, **kw):
        if scope.current_scope().community["id"] == "b-id":
            one.set()
            assert two.wait(8)
        with actual(*a, **kw) as ok:
            yield ok

    monkeypatch.setattr(scope, "mutation_scope", delay)
    with ThreadPoolExecutor(1) as pool:
        rb = pool.submit(lab.c.post, PB + TARGET + "/source", data={"source": "B edit"})
        assert one.wait(6)
        tok = branch.set("a")
        try:
            ra = lab.c.post(PA + TARGET + "/collection", data={"collection": "A edit"})
            assert lab.db.store.rows("photos")[0]["collection"] == "A edit"
        finally:
            branch.reset(tok)
            two.set()
        result = rb.result()
    rows = lab.db.store.rows("photos")
    print("R3 concurrent", ra.status_code, result.status_code, rows)
    assert rows[0]["collection"] == "A edit"


def test_photo_roundtrip(lab):
    from core.photo_registry import PhotoRegistry

    lab.user = lab.admin
    r = lab.c.post(PB + TARGET + "/metadata", data={"caption": "local caption", "back_transcription": "reverse text"})
    assert r.status_code == 200 and "2 field" in r.text
    stored = lab.db.store.rows("photos")[0]
    cold = PhotoRegistry.load_from_postgres()._photos["b_only"]
    print("R3 fields", sorted(stored), sorted(cold))
    assert cold.get("caption") == "local caption" and cold.get("back_transcription") == "reverse text"


def test_identity_roundtrip(lab):
    from core.registry import IdentityRegistry

    lab.user = lab.admin
    r = lab.c.post(PB + "/api/identity/ident-b/metadata", data={"birth_year": "1901", "bio": "local bio"})
    assert r.status_code == 200 and "2 field" in r.text
    cold = IdentityRegistry.load_from_postgres().get_identity("ident-b")
    assert "local bio" in str(cold) and "1901" in str(cold), cold.get("metadata")


@pytest.mark.parametrize("kind", ["identity", "annotations"])
def test_backup_delta(lab, monkeypatch, kind):
    lab.user = lab.admin
    if kind == "identity":
        p = lab.root / "identities.json"
        p.write_text(json.dumps({"schema_version": 1, "identities": {"ident-a": {"name": "newer-A"}}}))
        r = lab.c.post(PB + "/api/identity/ident-b/notes", data={"text": "new note"})
        for _ in range(150):
            if "new note" in p.read_text():
                break
            sleep(0.01)
        assert "new note" in p.read_text()
    else:
        p = lab.root / "annotations.json"
        p.write_text(json.dumps({"schema_version": 1, "annotations": {"a": {"value": "newer-A"}}}))
        r = lab.c.post(PB + SUBMIT, data=story("b_only"))
        assert "Fixture story" in p.read_text()
    assert r.status_code == 200
    assert "newer-A" in p.read_text(), kind


def test_duplicate_name_error(lab):
    lab.user = lab.admin
    lab.b["privacy"] = "private"
    # Admin-only oracle. No name from the registry is supplied by the response independently.
    r = lab.c.post(PA + "/api/identity/ident-a/rename", data={"name": "Fixture Bravo"})
    assert "ident-b" not in r.text, (r.status_code, r.text[:170])


@pytest.mark.parametrize("signed", [False, True])
def test_browser_journey(lab, monkeypatch, signed):
    from playwright.sync_api import sync_playwright
    from app import person_routes, notification_routes

    for module in (auth, main, person_routes, notification_routes):
        monkeypatch.setattr(module, "get_current_user", REAL_USER)
    monkeypatch.setattr(auth, "CONTRIBUTOR_EMAILS", {"me@example.test"})
    if signed:
        r = lab.c.post("/login", data={"email": "me@example.test", "password": "synthetic", "next": PB + "/"})
        assert r.status_code == 303 and r.headers["location"] == PB + "/"
    visited = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                offline=True, java_script_enabled=False, viewport={"width": 390 if signed else 1340, "height": 844}
            )
            page.route("**/*", lambda r: r.abort())

            def visit(url):
                assert url.startswith(PB + "/")
                r = lab.c.get(url)
                assert r.status_code == 200, (url, r.status_code)
                assert not any(t in r.text for t in ("ident-a", "a_only", "Fixture Alpha"))
                visited.append(url)
                page.set_content(r.text, wait_until="domcontentloaded")
                return r

            def link(part):
                a = page.locator('a[href^="' + PB + part + '"]').first
                assert a.count(), (
                    visited,
                    part,
                    page.locator("a[href]").evaluate_all("ns=>ns.map(n=>n.getAttribute('href'))")[:28],
                )
                return a.get_attribute("href")

            def submit(form, message):
                assert form.count() == 1 and form.locator("textarea").is_visible()
                form.locator("textarea").fill(message)
                dest = form.get_attribute("hx-post")
                assert form.get_attribute("action") == dest and dest.startswith(PB + "/")
                fields = form.evaluate("f=>Object.fromEntries(new FormData(f))")
                receipt = lab.c.post(dest, data=fields, headers={**HX, **GOOD})
                assert receipt.status_code == 200 and "pending review" in receipt.text and message not in receipt.text
                visited.append(dest)

            visit(PB + "/")
            visit(link("/photos"))
            visit(link("/photo/b_only"))
            person = link("/person/ident-b")
            compare = link("/tools/compare")
            photoform = page.locator('form[hx-post$="/api/annotations/submit"]')
            submit(photoform, "print-913")
            visit(person)
            assert page.locator('a[href="#annotations"]').count() == 1
            # r2 (coordinator): access_round1 forbids the legacy /comment form; exercise whichever single
            # story form the person page actually renders. A submit form must target the identity as a story.
            personform = page.locator('#annotations form:is([hx-post$="/comment"], [hx-post$="/api/annotations/submit"])')
            if personform.count() == 1 and personform.get_attribute("hx-post").endswith("/api/annotations/submit"):
                assert personform.locator('input[name="target_type"]').get_attribute("value") == "identity"
                assert personform.locator('input[name="annotation_type"]').get_attribute("value") == "story"
            submit(personform, "story-914")
            assert len(lab.a) == 2
            for row, tid in zip(lab.a, ["b_only", "ident-b"]):
                d = row["data"]
                assert d["target_id"] == tid and d["community_id"] == "b-id"
                assert row["status"] == d["status"] == ("pending" if signed else "pending_unverified")
                assert d["submitted_by"] == ("me@example.test" if signed else "anonymous")
            for p in ("/activity", "/photo/b_only", "/person/ident-b"):
                r = lab.c.get(PB + p)
                assert "story-914" not in r.text and "print-913" not in r.text
            if signed:
                history = lab.c.get(PB + "/my-contributions")
                assert history.status_code == 200 and all(x in history.text for x in ("story-914", "print-913"))
                assert "story-914" not in lab.c.get(PA + "/my-contributions").text
                assert lab.c.post(PB + TARGET + "/collection", data={"collection": "No"}).status_code == 403
            # Use the photo's link if the person nav does not itself offer tools.
            tools = page.locator('a[href="' + PB + '/tools"]')
            if tools.count():
                visit(link("/tools"))
            else:
                visit(link("/photo/b_only"))
                visit(compare)
                visit(link("/tools"))
            search, estimate = link("/tools/search"), link("/tools/estimate")
            visit(estimate)
            assert "1908" in visit(link("/tools/estimate?photo=")).text
            visit(search)
            searchurl = page.locator("form:has([name=q])").get_attribute("hx-post")
            result = lab.c.post(searchurl, data={"q": "Find Fixture"}, headers={**GOOD, **HX})
            assert result.status_code == 200 and PB + "/person/ident-b" in result.text and "ident-a" not in result.text
        finally:
            print("R3 journey", signed, visited, [(r["status"], r["data"]["target_id"]) for r in lab.a])
            browser.close()


def test_true_chunks(lab, monkeypatch):
    # TestClient normally coalesces byte iterators. Also split at the ASGI receive channel.
    transport = lab.c._transport
    app = transport.app
    messages = []

    async def split(s, receive, send):
        assert (b"transfer-encoding", b"chunked") in s["headers"]
        payload = (await receive())["body"]
        chunks = [payload[:2], payload[2:-3], payload[-3:]]

        async def read_chunk():
            if not chunks:
                return await receive()
            data = chunks.pop(0)
            messages.append(bool(chunks))
            return {"type": "http.request", "body": data, "more_body": bool(chunks)}

        await app(s, read_chunk, send)

    monkeypatch.setattr(transport, "app", split)
    n = 0
    for p in sorted(READ):
        key = SELECTORS.get(p, "identity_id")
        val = "ident-a" if key == "identity_id" else "a_only"
        for m in ("GET", "HEAD"):
            x = lab.c.request(m, PB + path(p), **body("chunk", key, val, ""))
            assert x.status_code == 404 and not x.content, (p, m, x.status_code)
            n += 1
    assert messages == [True, True, False] * n


def test_deny_and_token(lab):
    lab.user = lab.admin
    for (method, p), cat in sorted(POLICY.items()):
        if cat not in ("DENY", "TOKEN"):
            continue
        r = lab.c.request(method, PB + path(p))
        assert r.status_code == 404 and not r.content, (method, p, r.status_code)
    assert not lab.writes


def test_stale_visibility_reader(lab, monkeypatch):
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    before, done = Event(), Event()
    loader = main.get_photo_metadata

    def slow(pid, *a, **kw):
        res = loader(pid, *a, **kw)
        if pid == "b_only":
            before.set()
            assert done.wait(6)
        return res

    monkeypatch.setattr(main, "get_photo_metadata", slow)
    with ThreadPoolExecutor(1) as pool:
        older = pool.submit(lab.c.get, PB + DOWNLOAD)
        assert before.wait(5)
        lab.b.update(privacy="private")
        try:
            assert lab.c.get(PB + DOWNLOAD).status_code == 404
        finally:
            done.set()
        r = older.result(timeout=6)
    assert r.status_code in (404, 503) and not r.content, (r.status_code, r.content)


def test_json_selective(lab, monkeypatch):
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    lab.user = lab.admin
    file = lab.root / "photo_index.json"
    main.load_photo_registry().save(file)
    data = json.loads(file.read_text())
    data["photos"]["a_only"]["collection"] = "newer A"
    data["photos"]["b_only"]["face_ids"].append("new-face")
    data["face_to_photo"]["new-face"] = "b_only"
    file.write_text(json.dumps(data))
    r = lab.c.post(PB + TARGET + "/collection", data={"collection": "B edit"})
    assert r.status_code == 200 and not lab.writes
    data["photos"]["b_only"]["collection"] = "B edit"
    assert json.loads(file.read_text()) == data


def test_identity_shared_projection(lab):
    # A new face assignment already exists in the same version of the shared row.
    lab.user = lab.admin
    rows = lab.db.store.rows("identities")
    rows.append(
        dict(
            identity_id="ident-joint",
            name="Fixture Joint",
            anchor_ids=["inbox_joint_b"],
            state="CONFIRMED",
            version_id=1,
            metadata={"bio": "newer in B"},
        )
    )
    r = lab.c.post(PA + "/api/identity/ident-joint/notes", data={"text": "note A"})
    assert r.status_code == 200 and rows[0]["metadata"]["notes"][0]["text"] == "note A"
    assert rows[0]["anchor_ids"] == ["inbox_joint_b"] and rows[0]["metadata"].get("bio") == "newer in B"


def test_identity_second_step(lab, monkeypatch):
    lab.user = lab.admin
    count = []
    real = scope.mutation_scope

    def track(*a, **kw):
        count.append(kw.get("identities"))
        if len(count) == 2:
            scope.invalidate()
        return real(*a, **kw)

    monkeypatch.setattr(scope, "mutation_scope", track)
    r = lab.c.post(PB + "/api/identity/ident-b/metadata", data={"display_name": "New name", "bio": "new bio"})
    assert count == [("ident-b",)] * 2 and r.status_code == 404
    assert not lab.db.store.rows("identities"), "first field persisted despite failed second guard"


def test_slash_actual_read(lab):
    # Contrast real read terminal behavior with the all-route dispatch sweep.
    bad = []
    changes = []
    n = 0
    for pre, k in [("", "a"), (PB, "b")]:
        for p in sorted(READ):
            raw = path(p, k)
            for m in ("GET", "HEAD"):
                responses = [
                    lab.c.request(
                        m,
                        (pre + raw.rstrip("/") + s) or "/",
                        headers={"host": "alt.invalid", "x-forwarded-host": "other.invalid"},
                    )
                    for s in ("", "/")
                ]
                n += 2
                for r in responses:
                    for h in ("location", "hx-location", "hx-redirect"):
                        u = urlsplit(r.headers.get(h, ""))
                        if u.netloc or (pre and u.path and not u.path.startswith(pre + "/") and u.path != "/login"):
                            bad.append((p, m, h, u.netloc, u.path))
                if responses[0].status_code != responses[1].status_code:
                    changes.append((p, pre, m, [r.status_code for r in responses]))
    print("R3 real slashes", n, bad[:10], changes)
    assert not bad and not lab.writes
    assert not [x for x in changes if x[0] in ("/events", "/photos")]


def test_body_channels(lab):
    for p, key in SELECTORS.items():
        own, foreign = ("ident-b", "ident-a") if key == "identity_id" else ("b_only", "a_only")
        for args in [
            dict(headers=[("content-type", "application/json")] * 2, content=json.dumps({key: own})),
            dict(json={key: [own, foreign]}),
            dict(json={key: own, "extra": foreign}),
            dict(files={key: ("file.txt", foreign)}),
            dict(json={key: own}, headers={key.replace("_", "-"): foreign}),
            dict(json={key: own}, headers={"cookie": key + "=" + foreign}),
        ]:
            r = lab.c.request("GET", PB + path(p), **args)
            assert r.status_code == 404 and not r.content, (p, r.status_code)


def test_head_private_oracle(lab):
    lab.b["privacy"] = "private"
    for m in ("HEAD", "GET"):
        for p in ["/health", "/robots.txt", "/login"]:
            valid = lab.c.request(m, PB + p)
            invalid = lab.c.request(m, "/c/xxx-family" + p)
            print("R3 public oracle", m, p, valid.status_code, invalid.status_code)
            assert "Fixture Bravo" not in valid.text and "b_only" not in valid.text
    assert valid.status_code == invalid.status_code


def test_unlisted_matrix(lab):
    # Listing endpoints are suppressed. Everything else should match a direct public link.
    def snapshot():
        result = {}
        for template in sorted(READ):
            for m in ("GET", "HEAD"):
                r = lab.c.request(m, PB + path(template))
                result[(template, m)] = r.status_code
                assert all(x not in r.text for x in ["Fixture Alpha", "fixture-a_only", "inbox_alpha"])
        return result

    before = snapshot()
    lab.b["privacy"] = "unlisted"
    after = snapshot()
    diffs = {k: v for k, v in after.items() if v != before[k]}
    print("R3 unlisted matrix", len(after), Counter(after.values()), sorted(diffs))
    for (p, m), v in after.items():
        if "search" in p or p in ("/sitemap.xml", "/api/onboarding/discover"):
            assert v == 404
        else:
            assert v == before[p, m], (m, p, before[p, m], v)


def test_externalized_media_and_meta(lab):
    from bs4 import BeautifulSoup

    for privacy in ("public", "unlisted", "private"):
        lab.b["privacy"] = privacy
        for p in ("/photo/b_only", "/person/ident-b", "/photos", "/"):
            r = lab.c.get(PB + p, headers={"host": "alt.invalid"})
            if privacy == "private":
                assert r.status_code == 404 and not r.content
                continue
            assert r.status_code == 200
            doc = BeautifulSoup(r.text, "html.parser")
            og = [e.get("content") for e in doc.select("meta[property^='og:']")]
            can = [e["href"] for e in doc.select('link[rel="canonical"]')]
            assert "a_only" not in str(og) and "Fixture Alpha" not in str(og)
            print("R3 meta", privacy, p, can, [v for v in og if v and PB in v][:2])
        for p in ("/crops/inbox_bravo.jpg", CROP, RAW, DOWNLOAD):
            for m in ("GET", "HEAD"):
                r = lab.c.request(m, PB + p, headers={"Range": "bytes=0-2"})
                if privacy == "private":
                    assert r.status_code == 404 and not r.content


def test_two_host_posts(lab):
    # Exposes the distinction between the old "no writes on slash" check and actual routing.
    from tests.test_zz_r3_access import ROUTES, POSTS

    for p in ROUTES:
        hdrs = {"Host": "else.invalid", **HX}
        before = (read(lab), [dict(a) for a in lab.a])
        r = send(lab, p, suffix="/", headers=hdrs)
        if r.is_redirect:
            # r2 (coordinator, uniform slash rule): relative method-preserving redirect to the prefixed
            # canonical path, zero writes on the first request; then replay at canonical and require 200.
            dest = urlsplit(r.headers["location"])
            assert r.status_code in (307, 308) and not dest.netloc and dest.path == PB + p, (r.status_code, r.headers["location"])
            assert (read(lab), [dict(a) for a in lab.a]) == before
            r = send(lab, p, suffix="", headers=hdrs)
        assert r.status_code == 200 and not r.is_redirect
        assert "np-a" not in read(lab)
        if p in POSTS:
            assert all(a["data"]["community_id"] == "b-id" for a in lab.a)
    assert read(lab) == ["np-b", "np-legacy"] and len(lab.a) == 1


def test_real_owner_reassignment(lab, monkeypatch):
    """A fresh ownership check by the story route gives the correctly closed control."""
    binding = real_membership(lab, monkeypatch)
    assert lab.c.get(PB + RAW).status_code == 200
    binding["community_id"] = "a-id"
    assert lab.c.post(PB + STORY, data={"text": "control"}).status_code == 404
    assert lab.c.get(PB + RAW).status_code == 404 and not lab.a
