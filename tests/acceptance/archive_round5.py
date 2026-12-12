"""Independent R4 acceptance. Copy into tests/test_zz_r4_probes.py and run with pytest -q -s.
Synthetic rows and tmp_path only. Failing predicates are counterexamples. Run offline.
Optional paired controls: python -m tests.test_zz_r4_probes --compare REV [pytest options].
"""
import ast
from collections import Counter, defaultdict
from contextlib import contextmanager
from copy import deepcopy
import fcntl
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from textwrap import dedent
from urllib.parse import urlsplit

import pytest

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())


def compare(ref, args):
    """Same test files, prior application source compiled in RAM only."""
    import importlib.abc
    import importlib.util

    def git(*a):
        return subprocess.check_output(["git", *a], cwd=ROOT, text=True)

    ref = git("rev-parse", "--verify", ref + "^{commit}").strip()
    files = git("diff", "--name-only", ref, "HEAD", "--", "app", "core").splitlines()
    prior = set(git("ls-tree", "-r", "--name-only", ref, "app", "core").splitlines())
    paths = {f[:-3].replace("/", "."): f for f in files if f.endswith(".py")}
    seen = set()

    class Older(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname, path, target=None):
            if fullname in paths:
                if paths[fullname] not in prior:
                    raise ModuleNotFoundError(fullname)
                return importlib.util.spec_from_loader(fullname, self)

        def exec_module(self, module):
            filename = paths[module.__name__]
            module.__file__ = str(ROOT / filename)
            seen.add(filename)
            exec(compile(git("show", ref + ":" + filename), module.__file__, "exec"), module.__dict__)

    assert not seen and not paths.keys() & sys.modules.keys()
    sys.meta_path.insert(0, Older())
    rc = pytest.main(args)
    print("control", ref, sorted(seen))
    return rc


if __name__ == "__main__" and sys.argv[1:2] == ["--compare"]:
    raise SystemExit(compare(sys.argv[2], sys.argv[3:]))

from app import archive_scope as scope, main, supabase_data as sb, engagement_routes as er
from app.fixture_supabase import FixtureQuery, FixtureResult
from core import storage
from core.registry import IdentityRegistry
from core.photo_registry import PhotoRegistry
from tests.acceptance import archive_round4 as old
from tests.acceptance.archive_round4 import (
    lab, w, GOOD, HX, PB, PA, RAW, CROP, DOWNLOAD, TARGET, SUBMIT, STORY, ONE, ALL,
    WRITES, POLICY, path, action, real_membership, story, REAL_LOOKUP, REAL_OWNERS,
)

DATES = main._load_date_labels
OBJECT = "https://offline-objects.invalid"
GROUP = TARGET + "/media-group"
BULK = "/api/photos/bulk-update-source"
N = "/api/identity/ident-joint/"
IP = "/api/identity/ident-b/"
PROFILE = "/person/ident-joint"
META = N + "metadata-display"
MEDIA = (RAW, CROP, "/crops/inbox_bravo.jpg", DOWNLOAD)
RECORDS = (TARGET, GROUP, "/api/tree/data?person_id=ident-b", "/api/tree/search?q=Bravo",
           "/api/tree/expand?person_id=ident-b&direction=parents", "/api/face-alignment/b_only")
ARCHIVE = {"GATED", "SCOPED_LIST", "MEDIA", "MUTATION"}


def source(ref):
    fn = inspect.unwrap(inspect.getclosurevars(ref).nonlocals.get("f", ref))
    code, first = inspect.getsourcelines(fn)
    filename = Path(inspect.getsourcefile(fn))
    file = filename.relative_to(ROOT) if filename.is_relative_to(ROOT) else filename.name
    calls = sorted({ast.unparse(n.func) for n in ast.walk(ast.parse(dedent("".join(code))))
                    if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute)) and re.search(
                        r"Response|json|_scope|write_access|^.*save_|pending|receipt|event|_read|[.]execute|tree_|search_people",
                        ast.unparse(n.func).split(".")[-1], re.I)})
    return f"{file}:{first}", calls


def target(p):
    return {
        "/api/tree/data": RECORDS[2], "/api/tree/search": RECORDS[3], "/api/tree/expand": RECORDS[4],
        "/api/search": "/api/search?q=Fixture", "/api/face/tag-search": "/api/face/tag-search?q=Fixture&face_id=inbox_bravo",
        "/api/review-search": "/api/review-search?q=Fixture", "/identify/{person_id}": "/identify/unknown-b",
        "/api/identity/{identity_id}/search": IP + "search?q=Fixture",
        "/api/photos/more": "/api/photos/more?page=1", "/tools/search": "/tools/search?q=Fixture",
        "/{fname:path}.{ext:static}": MEDIA[2], "/tools/estimate": "/tools/estimate?photo=b_only",
        "/tools/compare": "/tools/compare?photo_id=b_only",
    }.get(p, path(p))


def test_inventory(lab, monkeypatch):
    seen = defaultdict(list)
    lab.user = lab.admin
    authz = scope.still_authorized
    checks = []

    def trace(s, *a, **kw):
        start = len(lab.checks)
        ok = authz(s, *a, **kw)
        checks.append((ok, lab.checks[start:]))
        return ok

    monkeypatch.setattr(scope, "still_authorized", trace)
    for route in main.app.routes:
        for method in sorted(set(getattr(route, "methods", None) or {"MOUNT"}) - {"HEAD"}):
            key = method, route.path
            seen[key].append(source(route.endpoint) if method != "MOUNT" else ("CachedStaticFiles", []))
    assert seen.keys() == POLICY.keys()
    print("POLICY", Counter(POLICY.values()), "registrations", sum(map(len, seen.values())))
    bad = []
    for (method, p), entries in sorted(seen.items()):
        category = POLICY[method, p]
        if category not in ARCHIVE and p != "/auth/session":
            continue
        codes = []
        checks.clear()
        if category in ARCHIVE - {"MUTATION"}:
            for m in (["GET", "HEAD"] if method in ("GET", "MOUNT") else [method]):
                checks.clear()
                r = lab.c.request(m, PB + target(p))
                mime = r.headers.get("content-type", "-").split(";")[0]
                codes.append((m, r.status_code, mime, len(checks), len(r.content)))
                if r.status_code >= 500 or (r.status_code < 400 and not any(ok and "b-id" in ids for ok, ids in checks)):
                    bad.append((m, p, r.status_code))
        print("ENDPOINT", method, p, category, entries, codes)
    print("NO FRESH CHECK", bad)
    assert not bad


@pytest.mark.parametrize("method,p", sorted(WRITES))
@pytest.mark.parametrize("change", ["owner", "visibility", "control"])
def test_writer_store(lab, method, p, change, monkeypatch):
    """Finish the change after gate binding, before entry to the real wrapper. No local invalidation."""
    lab.user = lab.viewer if "/notifications/" in p else lab.admin
    binding = real_membership(lab, monkeypatch)
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    assert lab.c.get(PB + TARGET).status_code == 200
    real = scope.mutation_scope
    calls = []
    reads = []
    run = FixtureQuery.execute

    def count(q):
        if calls and q._op == "select":
            reads.append(q._table)
        return run(q)

    @contextmanager
    def switch(*a, **kw):
        calls.append(True)
        if change == "owner":
            binding["community_id"] = "a-id"
        if change == "visibility":
            lab.b["privacy"] = "private"
        with real(*a, **kw) as result:
            yield result

    monkeypatch.setattr(scope, "mutation_scope", switch)
    monkeypatch.setattr(FixtureQuery, "execute", count)
    r = action(lab, method, p)
    log = lab.root / "corrections_log.json"
    print("WRITER", method, p, change, r.status_code, Counter(reads), [t for t, _, _ in lab.writes], log.exists())
    if p.endswith("stash-and-login"):
        assert "set-cookie" in r.headers and not calls and not lab.writes
        return
    assert calls and "communities" in reads
    if change != "visibility":
        assert "photo_communities" in reads
    if change == "control":
        assert r.status_code == 200 and (lab.writes or log.exists())
    else:
        assert r.status_code in (404, 503) and not lab.writes and not log.exists()


@pytest.mark.parametrize("p", [*MEDIA, *RECORDS, "/photo/b_only", "/person/ident-b"])
@pytest.mark.parametrize("change", ["transfer", "private"])
def test_final_membership_read(lab, p, change, monkeypatch):
    """Race two independent store reads *before* returning the final owner set."""
    lab.user = lab.viewer
    binding = real_membership(lab, monkeypatch)
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    first = lab.c.get(PB + p)
    assert first.status_code == 200 and first.content
    hit = []

    def last(cid):
        if scope.refreshing_owners.get() and not hit:
            hit.append(cid)
            if change == "private":
                lab.b["privacy"] = "private"
                assert REAL_LOOKUP("fox-family")["privacy"] == "private"
            else:
                binding["community_id"] = "a-id"
        return REAL_OWNERS(cid)

    monkeypatch.setattr(sb, "load_photos_for_community", last)
    r = lab.c.get(PB + p)
    fresh = lab.c.get(PB + p)
    print("FINAL READ", p, change, hit, r.status_code, len(r.content), fresh.status_code, r.content == first.content)
    assert hit and r.status_code in (404, 503) and not r.content


@pytest.mark.parametrize("p", [*MEDIA, TARGET, GROUP])
def test_before_first_body(lab, p, monkeypatch):
    """Cross ASGI response.start, revoke before any body is consumed. Observe, never rewrite, body frames."""
    transport = lab.c._transport
    real = transport.app
    events = []

    async def client_boundary(environ, receive, send):
        async def observe(event):
            if event["type"] == "http.response.start":
                events.append(event["status"])
                lab.b["privacy"] = "private"
            elif event.get("body"):
                events.append(len(event["body"]))
            await send(event)
        await real(environ, receive, observe)

    with monkeypatch.context() as mp:
        mp.setattr(transport, "app", client_boundary)
        r = lab.c.get(PB + p, headers={"Range": "bytes=0-2"})
    assert lab.c.get(PB + p).status_code == 404
    print("BODY", p, events, r.content[:20])
    assert events and events[0] in (200, 206, 404, 503) and not r.content


@pytest.mark.parametrize("method,p", sorted(q for q in WRITES if not q[1].endswith("stash-and-login")))
def test_final_owner_write(lab, method, p, monkeypatch):
    """Revoke a guest or change the visibility key at final membership fetch, before any write call."""
    lab.user = lab.viewer if "/notifications/" in p else None if "/person/" in p or "/annotations/" in p else lab.admin
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    original = sb.load_photos_for_community
    hit = []

    def last(cid):
        if scope.refreshing_owners.get() and not hit:
            lab.b.update(privacy="private")
            hit.append(REAL_LOOKUP("fox-family")["privacy"])
        return original(cid)

    monkeypatch.setattr(sb, "load_photos_for_community", last)
    r = action(lab, method, p)
    print("FINAL WRITE", p, hit, r.status_code, [t for t, _, _ in lab.writes], (lab.root / "corrections_log.json").exists())
    assert hit == ["private"] and not lab.writes and not (lab.root / "corrections_log.json").exists()


@pytest.fixture(autouse=True)
def static_root(lab, monkeypatch):
    """The dotted file route closes over its own path. Give it the same temp directory as the mount."""
    r = next(r for r in main.app.routes if r.path == "/{fname:path}.{ext:static}")
    f = inspect.unwrap(inspect.getclosurevars(r.endpoint).nonlocals["f"])
    cells = dict(zip(f.__code__.co_freevars, f.__closure__ or ()))
    monkeypatch.setattr(cells["static_path"], "cell_contents", str(lab.root))
    monkeypatch.setattr(scope, "_visibility", {})


def seed(lab):
    """Back the existing display snapshots with stored, updateable rows instead of the insert path."""
    store = lab.db.store
    photos = main.load_photo_registry()
    identities = main.load_registry()
    for key, rec in photos._photos.items():
        store.rows("photos").append({"photo_id": key, "updated_at": "v0", **{k: v for k, v in rec.items() if k != "face_ids"}})
        store.rows("photo_faces").extend({"face_id": f, "photo_id": key} for f in rec["face_ids"])
    store.rows("identities").extend(dict(deepcopy(r), metadata={}, updated_at="v0") for r in identities._identities.values())
    photos._stored_photo_ids.update(photos._photos)
    identities._persisted_identity_ids.update(identities._identities)
    return store


def row(store, table, key, value):
    return next(r for r in store.rows(table) if r[key] == value)


def test_secret_profile(lab, monkeypatch):
    store = seed(lab)
    lab.b.update(privacy="private")
    lab.user = lab.admin
    fields = dict(bio="LakesideStoryX", relationship_notes="SecretKinX", birth_place="HarborX",
                  death_place="SecretTownX", maiden_name="HiddenNameX")
    r = lab.c.post(PB + N + "metadata", data=fields, headers=HX)
    assert r.status_code == 200 and "Updated" in r.text
    persisted = row(store, "identities", "identity_id", "ident-joint")
    assert all(t in str(persisted) for t in fields.values())
    cold = IdentityRegistry.load_from_postgres()
    monkeypatch.setattr(main, "load_registry", lambda: cold)
    lab.c.cookies.clear()
    lab.user = None
    assert lab.c.get(PB + META).status_code == 404
    found = {}
    for p in (PROFILE, META, N + "metadata-form", PROFILE + "/photos"):
        r = lab.c.get(PA + p, headers=HX)
        found[p] = (r.status_code, [k for k, v in fields.items() if v in r.text])
    print("PROFILE", found)
    assert not any(keys for _, keys in found.values())


def test_shared_story_comment_note(lab, monkeypatch):
    lab.b["privacy"] = "private"
    lab.user = lab.admin
    comment = {"status": "visible", "author": "LegacyGuestX", "text": "CommentX", "community_id": "b-id"}
    monkeypatch.setattr(main, "_load_person_comments", lambda: {"comments": {"ident-joint": [comment]}})
    assert lab.c.post(PB + N + "notes", data={"text": "BnoteX"}, headers=HX).status_code == 200
    assert lab.c.post(PB + "/api/person/ident-joint/comment", data={"text": "BmemoryX"}, headers=GOOD).status_code == 200
    r = lab.a[0]
    assert r["data"]["community_id"] == "b-id"
    r["status"] = r["data"]["status"] = "approved"
    main._invalidate_annotations_cache()
    assert "BmemoryX" in lab.c.get(PB + PROFILE).text
    lab.user = None
    for p in (PROFILE, PROFILE + "/photos", N + "notes", "/activity", "/timeline", "/api/tree/data"):
        r = lab.c.get(PA + p)
        assert r.status_code == 200
        assert all(m not in r.text for m in ["LegacyGuestX", "CommentX", "BmemoryX", "BnoteX", lab.admin.email])


@pytest.mark.parametrize("kind", ["date", "location", "tags", "alignment", "relationship", "relationship-legacy",
                                  "qualified-event", "legacy-event", "legacy-photo-story", "owned-photo-story"])
def test_shared_attachment(lab, monkeypatch, kind):
    """One co-owned photo, two shared people. Explicit incompatible origin vs legacy missing origin."""
    from app import face_alignment
    lab.b.update(privacy="private")
    lab.owners["a-id"].add("b_only")
    origin = dict(community_id="b-id", community_slug="fox-family")
    marker = "FoxOnlyEvidenceX"
    pid = "b_only"
    if kind == "date":
        marker = "1867"
        lab.db.store.rows("date_labels").append(dict(photo_id=pid, data=dict(**origin, best_year_estimate=1867)))
        monkeypatch.setattr(main, "_date_labels_cache", None)
        monkeypatch.setattr(main, "_load_date_labels", DATES)
        p = "/tools/estimate?photo=b_only"
    elif kind == "location":
        loc = dict(photo_id=pid, **origin, location_name=marker, region=marker, location_key="bay", lat=1, lng=2)
        monkeypatch.setattr(main, "_load_photo_locations", lambda: {pid: loc})
        p = "/map"
    elif kind == "tags":
        lab.docs[:] = [dict(photo_id=pid, **origin, controlled_tags=[marker], searchable_text=marker)]
        p = "/photos"
    elif kind == "alignment":
        data = dict(**origin, photo_id=pid, aligned_faces=[dict(face_id="inbox_bravo", description=marker)])
        monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda pid: None)
        monkeypatch.setattr(face_alignment, "load_alignments", lambda _: {pid: data})
        p = "/api/face-alignment/b_only"
    elif kind.startswith("relationship"):
        edge = dict(person_a="ident-b", person_b="ident-joint", source="manual", type="parent_child")
        if kind == "relationship":
            edge.update(origin)
        monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": [edge]})
        p = "/api/tree/data?person_id=ident-joint"
        marker = '"children":["ident-joint"]'
    elif kind.endswith("-event"):
        e = lab.db.store.rows("life_events")[1]
        e["title"] = marker
        if kind.startswith("legacy"):
            e["created_by"] = "legacy@example.test"
            e.update(origin)
        lab.db.store.rows("event_participants").append(dict(event_id=e["id"], identity_id="ident-joint"))
        p = "/events"
    else:
        lab.user = lab.admin
        lab.b["owner_id"] = lab.admin.id  # r3 (coordinator): precondition for the private-archive owner gate
        assert lab.c.post(PB + SUBMIT, data={**story(pid), "value": marker}).status_code == 200
        r = lab.a[0]
        r["status"] = r["data"]["status"] = "approved"
        if kind.startswith("legacy"):
            for k in origin:
                r["data"].pop(k)
        main._invalidate_annotations_cache()
        p = "/activity"
    lab.user = lab.admin
    own = lab.c.get(PB + p)
    lab.user = None
    denial = lab.c.get(PB + p)
    other = lab.c.get(PA + p)
    print("ATTACH", kind, p, own.status_code, marker in own.text, denial.status_code, other.status_code, marker in other.text)
    # r3 (coordinator, owner decisions 4/5): with no proven origin and no unique placement (the photo and both people
    # are co-owned), the evidence may be withheld even in B. Proven-origin kinds must still show in B.
    unproven = kind in ("relationship-legacy", "legacy-photo-story")
    assert own.status_code == 200 and (unproven or marker in own.text), own.text[:300]
    assert denial.status_code == 404
    assert other.status_code == 200 and marker not in other.text


@pytest.mark.parametrize("p", [IP + "notes", IP + "metadata", STORY, "/api/events/event-b/participants", "/person/ident-b"])
def test_anchor_withdrawn(lab, p, monkeypatch):
    """Anchor changed in storage, photo membership unchanged, local registry warm."""
    store = seed(lab)
    lab.user = lab.admin
    monkeypatch.setattr(main, "load_registry", REAL_REGISTRY)
    monkeypatch.setattr(main, "_registry_cache_key", None)
    assert lab.c.get(PB + "/person/ident-b").status_code == 200
    i = row(store, "identities", "identity_id", "ident-b")
    i.update(anchor_ids=[], version_id=2)
    cold = IdentityRegistry.load_from_postgres()
    assert not cold.get_anchor_face_ids("ident-b")
    if p.endswith("/participants"):
        store.rows("event_participants")[:] = [e for e in store.rows("event_participants") if e["identity_id"] != "ident-b"]
    r = lab.c.get(PB + p) if p.startswith("/person/") else action(lab, "POST", p)
    changed = [(a, b) for a, b, _ in lab.writes]
    with monkeypatch.context() as mp:
        mp.setattr(main, "load_registry", lambda: cold)
        new = lab.c.get(PB + "/person/ident-b")
    print("ANCHOR", p, r.status_code, changed, new.status_code)
    assert new.status_code == 404
    assert not changed and r.status_code in (404, 503)


@pytest.mark.parametrize("p", [RAW, CROP, DOWNLOAD, GROUP, TARGET, "/photo/b_only"])
def test_filename_swapped(lab, p, monkeypatch):
    """A store-side path exchange without any change to the photo_communities set."""
    store = seed(lab)
    monkeypatch.setattr(main, "load_photo_registry", REAL_PHOTOS)
    monkeypatch.setattr(main, "_build_caches", REAL_BUILD)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    monkeypatch.setattr(main, "_photo_cache", None)
    assert lab.c.get(PB + RAW).content == b"b_only"
    assert lab.c.get(PB + p).status_code == 200
    a, b = [row(store, "photos", "photo_id", s + "_only") for s in "ab"]
    a["path"], b["path"] = b["path"], a["path"]
    if p == CROP:
        row(store, "photo_faces", "face_id", "inbox_bravo")["photo_id"] = "a_only"
    cold = PhotoRegistry.load_from_postgres()
    assert cold.get_photo_path("a_only") == "fixture-b_only.jpg"
    assert cold.get_photo_path("b_only") == "fixture-a_only.jpg"
    if p == CROP:
        assert cold.get_photo_for_face("inbox_bravo") == "a_only"
    r = lab.c.get(PB + p)
    main._photo_registry_cache = main._photo_cache = None
    fresh = lab.c.get(PB + (CROP if p == CROP else RAW))
    print("REBOUND", p, r.status_code, r.content[:15], fresh.status_code)
    assert fresh.status_code == 404
    assert r.status_code in (404, 503) or (r.content not in (b"b_only", b"inbox_bravo") and b"fixture-b_only.jpg" not in r.content)


REAL_BUILD = main._build_caches
REAL_REGISTRY = main.load_registry
REAL_PHOTOS = main.load_photo_registry


def real_caches(monkeypatch):
    for k, v in (("load_registry", REAL_REGISTRY), ("load_photo_registry", REAL_PHOTOS), ("_registry_cache", None),
                 ("_photo_registry_cache", None), ("_registry_cache_key", None), ("_date_labels_cache", None),
                 ("_load_date_labels", DATES)):
        monkeypatch.setattr(main, k, v)
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    monkeypatch.setattr(sb, "load_photos_for_community", REAL_OWNERS)


def common_store(lab, monkeypatch, filename):
    """One file lock per fixture query, no lock across multiple queries or app backup files."""
    execute = FixtureQuery.execute

    def execute_shared(q):
        with filename.open("r+") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            state = json.load(f)
            q._store._tables[q._table] = state.get(q._table, [])
            result = execute(q)
            if q._op != "select":
                state[q._table] = q._store.rows(q._table)
                f.seek(0)
                json.dump(state, f)
                f.truncate()
                f.flush()
            return result
    monkeypatch.setattr(FixtureQuery, "execute", execute_shared)
    real_caches(monkeypatch)


def worker(directory):
    """A second interpreter. Only this process's own synthetic TestClient and module caches."""
    patch = pytest.MonkeyPatch()
    d = Path(directory)
    work = d / sys.argv[3]
    work.mkdir(exist_ok=True)
    state = w.__wrapped__(patch, work)
    second = lab.__wrapped__(next(state), patch, work)
    common_store(second, patch, d / "rows.tmp")
    patch.setattr(main, "data_path", d)
    patch.setattr(main, "REGISTRY_PATH", d / "identities.json")
    def reply(**kw):
        print("@review " + json.dumps(dict(pid=os.getpid(), generation=scope._generation, **kw)), flush=True)
    reply()
    try:
        for line in sys.stdin:
            op = json.loads(line)
            if "table" in op:
                # External administrative fixture change, independent of this candidate's disabled routes.
                result = second.db.table(op["table"]).update(op["fields"]).eq(op["key"], op["value"]).execute()
                scope.invalidate()
                reply(count=len(result.data))
            else:
                second.user = second.admin if op.get("admin") else None
                r = second.c.request(op.get("method", "GET"), op["url"], data=op.get("form", {}), headers=GOOD)
                reply(code=r.status_code, sample=r.text[:70])
    finally:
        state.close()
        patch.undo()


@contextmanager
def app_worker(lab, name="worker"):
    sub = subprocess.Popen([sys.executable, "-m", "tests.test_zz_r4_probes", "--worker", str(lab.root), name],
                           cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    def receive():
        for line in sub.stdout:
            if line.startswith("@review "):
                return json.loads(line.split(" ", 1)[1])
        raise AssertionError(f"worker exited {sub.poll()}")
    def send(**op):
        print(json.dumps(op), file=sub.stdin, flush=True)
        return receive()
    try:
        info = receive()
        assert info["pid"] != os.getpid()
        print("WORKER", os.getpid(), scope._generation, info)
        yield send
    finally:
        sub.stdin.close()
        assert sub.wait(timeout=12) == 0
        sub.stdout.close()


@pytest.fixture
def coupled(lab, monkeypatch):
    st = seed(lab)
    st.rows("communities").extend([lab.a_row, lab.b])
    real_membership(lab, monkeypatch)
    st.rows("date_labels").extend(dict(photo_id=k, data={"best_year_estimate": 1911}) for k in ("a_only", "b_only"))
    path_db = lab.root / "rows.tmp"
    path_db.write_text(json.dumps(st._tables))
    common_store(lab, monkeypatch, path_db)
    return lab


def test_worker_transfer_restart(coupled):
    lab = coupled
    assert lab.c.get(PB + RAW).content == b"b_only"
    old_generation = scope._generation
    with app_worker(lab) as other:
        assert other(url=PB + RAW)["sample"] == "b_only"
        assert other(table="photo_communities", fields={"community_id": "a-id"}, key="photo_id", value="b_only")["count"] == 1
        assert scope._generation == old_generation
        assert lab.c.get(PB + RAW).status_code in (404, 503)
        assert lab.c.get(PA + RAW).content == b"b_only"
    with app_worker(lab, "restarted") as fresh:
        assert fresh(url=PB + RAW)["code"] == 404
        assert fresh(url=PA + RAW)["sample"] == "b_only"


def test_worker_withdraws_anchor(coupled):
    lab = coupled
    assert lab.c.get(PB + "/person/ident-b").status_code == 200
    with app_worker(lab) as other:
        assert other(table="identities", fields={"anchor_ids": [], "version_id": 2}, key="identity_id", value="ident-b")["count"] == 1
        cold = other(url=PB + "/person/ident-b")
        assert cold["code"] == 404
        warm = lab.c.get(PB + "/person/ident-b")
        write = lab.c.post(PB + STORY, data={"text": "closed profile"}, headers=GOOD)
        saved = lab.db.table("annotations").select("*").execute().data
        print("WARM vs COLD", warm.status_code, cold["code"], write.status_code, len(saved))
        assert not saved and warm.status_code in (404, 503)


@pytest.mark.parametrize("kind", ["proposal", "date"])
def test_worker_backup_interleaving(coupled, monkeypatch, kind):
    lab = coupled
    lab.user = lab.admin
    calls = []
    with app_worker(lab) as other:
        fn = (er, "_write_annotations_json") if kind == "proposal" else (main, "_save_corrections_log")
        original = getattr(*fn)

        def paused(data):
            # Both read the same old backup. Allow the other app to finish first.
            if kind == "proposal":
                answer = other(url=PA + SUBMIT, method="POST", form=story("a_only"))
            else:
                answer = other(url=PA + "/api/photo/a_only/correct-date", method="POST",
                               admin=True, form={"correction_year": "1921"})
            calls.append(answer)
            return original(data)

        monkeypatch.setattr(*fn, paused)
        r = lab.c.post(PB + SUBMIT, data=story("b_only")) if kind == "proposal" else lab.c.post(
            PB + TARGET + "/correct-date", data={"correction_year": "1932"})
        assert len(calls) == 1 and calls[0]["code"] == r.status_code == 200
        if kind == "proposal":
            assert len(lab.db.table("annotations").select("*").execute().data) == 2
            data = json.loads((lab.root / "annotations.json").read_text())
            ids = {x["target_id"] for x in data["annotations"].values()}
        else:
            data = json.loads((lab.root / "corrections_log.json").read_text())
            ids = {x["photo_id"] for x in data["corrections"]}
        print("TWO FILE WRITERS", kind, calls, r.status_code, ids)
        assert ids == {"a_only", "b_only"}


def test_worker_cas(coupled, monkeypatch):
    """Competing same-column edit after the first SELECT. Winner must survive."""
    lab = coupled
    lab.user = lab.admin
    before = FixtureQuery.execute
    calls = []
    with app_worker(lab) as other:
        def race(q):
            if q._table == "photos" and q._op == "update" and not calls:
                calls.append(other(method="POST", url=PB + TARGET + "/metadata", form={"caption": "second"}, admin=True))
            return before(q)
        monkeypatch.setattr(FixtureQuery, "execute", race)
        r = lab.c.post(PB + TARGET + "/metadata", data={"caption": "first"})
        saved = lab.db.table("photos").select("*").eq("photo_id", "b_only").execute().data[0]
        print("SAME COLUMN", calls, r.status_code, saved.get("caption"))
        assert calls[0]["code"] == 200 and r.status_code >= 400 and saved["caption"] == "second"


if __name__ == "__main__" and sys.argv[1:2] == ["--worker"]:
    worker(sys.argv[2])
    raise SystemExit(0)


@pytest.mark.parametrize("limit", [2**31, 2**63, 2**64, 2**128])
def test_large_counters(lab, monkeypatch, limit):
    monkeypatch.setattr(scope, "_generation", limit - 1)
    main._membership_sequence["b-id"] = limit - 1
    assert lab.c.get(PB + RAW).content == b"b_only"
    old_scope = scope.ArchiveScope(lab.b, lab.owners["b-id"])
    scope.invalidate()
    assert scope._generation == limit and main._membership_sequence["b-id"] > limit
    assert not scope.still_authorized(old_scope)


@pytest.mark.parametrize("case", ["other", "same", "evicted", "evicted-reopened"])
def test_visibility_cycles(lab, case, monkeypatch):
    """Simulate eviction, not host memory exhaustion. Observe a whole revoke/reopen cycle."""
    assert lab.c.get(PA + RAW.replace("b_only", "a_only")).status_code == 200
    assert lab.c.get(PB + RAW).status_code == 200
    orig = main.get_photo_metadata
    hits = []

    def interleave(pid):
        value = orig(pid)
        if not hits:
            selected = lab.a_row if case == "other" else lab.b
            slug = selected["slug"]
            hits.append(scope._generation)
            if case.startswith("evicted"):
                scope._visibility.pop(slug)
            selected["privacy"] = "private"
            scope.observe_visibility(slug, selected)
            if case != "evicted":
                if case == "evicted-reopened":
                    scope._visibility.pop(slug)
                selected["privacy"] = "public"
                scope.observe_visibility(slug, selected)
        return value

    monkeypatch.setattr(main, "get_photo_metadata", interleave)
    r = lab.c.get(PB + DOWNLOAD)
    print("CYCLE", case, hits, scope._generation, r.status_code)
    assert hits
    if case == "other":
        assert r.content == b"b_only"
    else:
        assert r.status_code in (404, 503) and not r.content


@pytest.mark.parametrize("evict", ["all", "owners", "times", "sequence", "visibility", "rows", "failure"])
def test_pressure_eviction(lab, evict, monkeypatch):
    binding = real_membership(lab, monkeypatch)
    assert lab.c.get(PB + RAW).status_code == 200
    mapping = dict(owners=main._community_registry_ids_cache, times=main._community_membership_times,
                   sequence=main._membership_sequence, visibility=scope._visibility, rows=main._community_photo_ids_cache)
    for name, cache in mapping.items():
        if evict in ("all", name, "failure"):
            cache.clear()
    binding["community_id"] = "a-id"
    if evict == "failure":
        monkeypatch.setattr(sb, "load_photos_for_community", lambda cid: None)
    r = lab.c.get(PB + TARGET)
    assert r.status_code in (404, 503) and not r.content
    assert lab.c.post(PB + SUBMIT, data=story("b_only")).status_code in (404, 503)
    assert not lab.writes


@pytest.mark.parametrize("kind", ["date", "confirm"])
def test_date_restart(lab, monkeypatch, kind):
    label = dict(best_year_estimate=1911, estimated_decade=1910, source="gemini")
    lab.db.store.rows("date_labels").append(dict(photo_id="b_only", data=label))
    monkeypatch.setattr(main, "_load_date_labels", DATES)
    monkeypatch.setattr(main, "_date_labels_cache", None)
    lab.user = lab.admin
    path_ = TARGET + ("/confirm-date" if kind == "confirm" else "/correct-date")
    reply = lab.c.post(PB + path_, data={"correction_year": "1917"}, headers=HX)
    assert reply.status_code == 200 and ("Confirmed" if kind == "confirm" else "Verified") in reply.text
    hot = DATES()["b_only"]
    assert hot["source"] == "human"
    main._date_labels_cache = None
    cold = DATES()["b_only"]
    print("DATE", kind, hot, cold, (lab.root / "corrections_log.json").exists())
    assert cold["source"] == "human" and cold["best_year_estimate"] == hot["best_year_estimate"]


@pytest.mark.parametrize("kind", ["bulk", "receipts"])
def test_second_update(lab, kind, monkeypatch):
    store = seed(lab)
    lab.owners["b-id"].add("a_only")
    lab.user = lab.admin if kind == "bulk" else lab.viewer
    execute = FixtureQuery.execute
    writes = []

    def fail(q):
        if q._op == "update":
            writes.append(q._table)
            if len(writes) == 2:
                raise ConnectionError("second mock write rejected")
        return execute(q)
    monkeypatch.setattr(FixtureQuery, "execute", fail)
    if kind == "bulk":
        res = lab.c.post(PB + BULK, data=dict(photo_ids=json.dumps(["a_only", "b_only"]), source="batchX"))
        saved = [x["photo_id"] for x in store.rows("photos") if x.get("source") == "batchX"]
    else:
        res = lab.c.post(PB + ALL, headers=GOOD)
        saved = old.read(lab)
    print("SECOND UPDATE", kind, writes, res.status_code, saved)
    if kind == "bulk":
        assert len(writes) == 2 and res.status_code >= 400 and not saved
        return
    # r4 (coordinator): read receipts are independent per-row user state (consistent with access_round2). An honest
    # partial prefix is allowed: failure status, at most the first receipt kept, and a clean retry completes the rest.
    assert len(writes) == 2 and res.status_code >= 400 and len(saved) <= 1
    monkeypatch.setattr(FixtureQuery, "execute", execute)
    assert lab.c.post(PB + ALL, headers=GOOD).status_code < 400 and len(old.read(lab)) >= 2


@pytest.mark.parametrize("method,p", sorted((m,p) for m,p in WRITES if not p.endswith(("stash-and-login", "-date"))))
def test_zero_rows(lab, method, p, monkeypatch):
    """Zero rows changed. A success is a rendered claim, not a status code alone."""
    seed(lab)
    if method == "POST" and "/events/" in p:
        # Begin with the requested link absent. The other link keeps the event in scope.
        table = "event_" + p.rsplit("/", 1)[1]
        links = lab.db.store.rows(table)
        links[:] = [link for link in links if link["event_id"] != "event-b"]
    lab.user = lab.viewer if "/notifications/" in p else lab.admin
    run = FixtureQuery.execute
    stopped = []

    def reject(q):
        if q._op != "select" and q._table != "audit_log":
            stopped.append((q._op, q._table))
            return FixtureResult([])
        return run(q)

    monkeypatch.setattr(FixtureQuery, "execute", reject)
    r = action(lab, method, p)
    positive = re.findall(r"pending review|transcription saved|updated|renamed to|new note|event created|"
                          r"photo linked|participant added|photo unlinked|participant removed|verified|marked as read",
                          r.text, re.I)
    print("ZERO", method, p, stopped, r.status_code, positive, r.text[:65])
    assert stopped and not positive and not ("/notifications/" in p and r.status_code < 400)


def test_stale_same_value(lab, monkeypatch):
    """Stale request values compare equal to cached values, not the store's values."""
    st = seed(lab)
    real_caches(monkeypatch)
    monkeypatch.setattr(sb, "get_community_by_slug", lab.communities.get)
    monkeypatch.setattr(sb, "load_photos_for_community", lambda cid: list(lab.owners[cid]))
    lab.user = lab.admin
    r = row(st, "identities", "identity_id", "ident-b")
    r["metadata"]["bio"] = "first bio"
    assert main.load_registry().get_identity("ident-b")["bio"] == "first bio"
    r.update(version_id=2, metadata={"bio": "second bio"})
    res = lab.c.post(PB + IP + "metadata", data={"bio": "first bio"}, headers=HX)
    print("NOOP", res.status_code, "Updated" in res.text, r["metadata"], len(lab.writes))
    assert "Updated" not in res.text or r["metadata"]["bio"] == "first bio"


def test_equal_revision_metadata(lab, monkeypatch):
    """Older writer modifies metadata between selection and patch with unchanged revision and timestamp."""
    st = seed(lab)
    lab.user = lab.admin
    person = row(st, "identities", "identity_id", "ident-b")
    def overlap(q):
        if q._table == "identities" and q._op == "update":
            person["metadata"]["external"] = "new field"
            person["anchor_ids"] = ["inbox_joint_b"]
    lab.hook = overlap
    r = lab.c.post(PB + IP + "notes", data={"text": "extra"}, headers=HX)
    print("EQUAL REV", r.status_code, person["metadata"], person["anchor_ids"])
    assert person["anchor_ids"] == ["inbox_joint_b"] and person["metadata"].get("external") == "new field"


def test_registration_collision(lab):
    """A photo initialized in RAM is registered independently before its first save."""
    lab.user = lab.admin
    lab.db.store.rows("photos").append(dict(photo_id="b_only", path="moved.jpg", updated_at="v2", caption="winner"))
    r = lab.c.post(PB + TARGET + "/metadata", data={"caption": "cached"})
    saved = lab.db.store.rows("photos")[0]
    print("REGISTRATION", r.status_code, saved)
    assert saved["path"] == "moved.jpg" and saved["caption"] == "winner"


@pytest.mark.parametrize("notice", [ONE, ALL])
def test_receipt_hints_and_stats(lab, notice):
    """A later access branch is outside this candidate. Still classify inherited access failures."""
    from tests.acceptance.access_round1 import test_16_creator_text
    test_16_creator_text(lab, notice)


def test_extra_intake(lab):
    from tests.acceptance.access_round1 import test_22_same_queue
    test_22_same_queue(lab)


def configure_objects(monkeypatch):
    monkeypatch.setattr(storage, "STORAGE_MODE", "r2")
    monkeypatch.setattr(storage, "R2_PUBLIC_URL", OBJECT)
    monkeypatch.setattr(main, "SITE_URL", "http://localhost")


@pytest.mark.parametrize("privacy", ["private", "unknown", None, "unpublished"])
def test_object_sweep(lab, privacy, monkeypatch):
    configure_objects(monkeypatch)
    from bs4 import BeautifulSoup
    assert OBJECT in lab.c.get(PB + TARGET).text
    lab.user = lab.admin
    if privacy == "unpublished":
        monkeypatch.setattr(scope, "PUBLIC_MEDIA", frozenset())
    else:
        lab.b["privacy"] = privacy
    count = Counter()
    leaks = []
    for (m, p), cat in sorted(POLICY.items()):
        if cat not in ARCHIVE - {"MUTATION"}:
            continue
        for method in (["GET", "HEAD"] if m != "POST" else ["POST"]):
            r = lab.c.request(method, PB + target(p))
            count[r.status_code] += 1
            if OBJECT in r.text or OBJECT in str(r.headers):
                leaks.append((method, p, r.status_code))
            if "text/html" in r.headers.get("content-type", "") and r.content:
                doc = BeautifulSoup(r.text, "html.parser")
                count["srcset"] += len(doc.select("[srcset]"))
                count["meta"] += len(doc.select('meta[property="og:image"],meta[name="twitter:image"]'))
                count["image"] += len(doc.select("img"))
                for el in doc.select("[srcset], [imagesrcset]"):
                    assert all(OBJECT not in el.get(key, "") for key in ("srcset", "imagesrcset"))
    print("OBJECTS", privacy, count, leaks)
    assert count[200] and count["image"] and count["meta"] and not leaks and not count[500]


@pytest.mark.parametrize("p", [TARGET, GROUP, DOWNLOAD, "/photo/b_only", "/person/ident-b"])
def test_object_revocation(lab, p, monkeypatch):
    configure_objects(monkeypatch)
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    original = sb.load_photos_for_community

    def revoke(cid):
        if scope.refreshing_owners.get():
            lab.b["privacy"] = "private"
        return original(cid)

    monkeypatch.setattr(sb, "load_photos_for_community", revoke)
    r = lab.c.get(PB + p)
    assert lab.b["privacy"] == "private" and lab.c.get(PB + p).status_code == 404
    print("REVOKED OBJECT", p, r.status_code, r.headers.get("location"), r.text.count(OBJECT))
    assert OBJECT not in r.text + str(r.headers)


@pytest.mark.parametrize("state", ["private", "unpublished"])
def test_stored_media_citation(lab, monkeypatch, state):
    """A previously public direct object link survives in a structured citation. No fetch."""
    configure_objects(monkeypatch)
    direct = lab.c.get(PB + TARGET).json()["photo_url"]
    assert direct.startswith(OBJECT)
    st = seed(lab)
    lab.user = lab.admin
    res = lab.c.post(PB + TARGET + "/source-url", data={"source_url": direct}, headers=HX)
    assert res.status_code == 200
    assert row(st, "photos", "photo_id", "b_only")["source_url"] == direct
    monkeypatch.setattr(main, "_build_caches", REAL_BUILD)
    monkeypatch.setattr(main, "load_photo_registry", REAL_PHOTOS)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    if state == "private":
        lab.b.update(privacy="private", owner_id=lab.viewer.id)
        lab.user = lab.viewer
    else:
        monkeypatch.setattr(scope, "PUBLIC_MEDIA", frozenset())
        lab.user = None
    assert OBJECT not in lab.c.get(PB + TARGET).text
    other = lab.c.get(PB + "/photo/b_only")
    print("CITATION", state, other.status_code, direct in other.text, direct in lab.c.get(PB + "/photo/b_only/partial").text)
    assert other.status_code == 200
    assert direct not in other.text


def test_no_local_original(lab, monkeypatch):
    """Only the synthetic local copy disappears. No object service is contacted."""
    configure_objects(monkeypatch)
    lab.user = lab.admin
    lab.b["privacy"] = "private"
    (lab.root / "fixture-b_only.jpg").unlink()
    r = lab.c.get(PB + DOWNLOAD, follow_redirects=True)
    print("NO LOCAL FILE", [x.status_code for x in r.history], r.status_code, urlsplit(str(r.url)).path)
    # r1 (coordinator): the fixture has no object service, so the bytes cannot exist. Either the real original is
    # served (200 + exact bytes), or an explicit unavailable answer with no redirect to a dead destination and no
    # object URL anywhere in headers or body.
    if r.status_code == 200 and r.content == b"b_only":
        return
    assert not r.history and r.status_code in (404, 409, 410, 503), ([x.status_code for x in r.history], r.status_code)
    assert OBJECT not in r.text and all(OBJECT not in v for v in r.headers.values())


def test_unlisted_direct(lab):
    from playwright.sync_api import sync_playwright
    lab.b.update(privacy="unlisted")
    visited = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(offline=True, java_script_enabled=False, viewport={"width": 412, "height": 892})
            page.route("**/*", lambda route: route.abort())
            def open_own(link):
                assert link.startswith(PB + "/")
                r = lab.c.get(link)
                assert r.status_code == 200 and "ident-a" not in r.text and "Fixture Alpha" not in r.text
                visited.append(link)
                page.set_content(r.text, wait_until="domcontentloaded")
            open_own(PB + "/photo/b_only")
            assert lab.c.get(PB + RAW).content == b"b_only"
            open_own(page.locator('a[href^="' + PB + '/person/ident-b"]').first.get_attribute("href"))
            form = page.locator('#annotations form[hx-post$="/comment"]')
            assert form.locator("textarea").is_visible()
            form.locator("textarea").fill("Off directory story")
            dest = form.get_attribute("action")
            assert dest.startswith(PB + "/") and dest == form.get_attribute("hx-post")
            receipt = lab.c.post(dest, data=form.evaluate("f=>Object.fromEntries(new FormData(f))"), headers={**GOOD, **HX})
            assert "pending review" in receipt.text and lab.a[0]["status"] == "pending_unverified"
            open_own(page.locator('a[href^="' + PB + '/photo/b_only"]').first.get_attribute("href"))
            assert "Off directory story" not in lab.c.get(PB + "/activity").text
            for p in ("/api/search?q=Fixture", "/tools/search", "/sitemap.xml", "/api/onboarding/discover"):
                assert lab.c.get(PB + p).status_code == 404
            print("DIRECT", visited, dest, lab.a[0]["status"])
        finally:
            browser.close()


@pytest.mark.parametrize("field", ["target", "status", "origin", "type"])
def test_cached_contradiction(lab, field):
    assert lab.c.post(PB + SUBMIT, data={**story("b_only"), "value": "OncePublicX"}).status_code == 200
    a = lab.a[0]
    a["status"] = a["data"]["status"] = "approved"
    main._invalidate_annotations_cache()
    assert "OncePublicX" in lab.c.get(PB + "/activity").text
    a.update({"target": {"photo_id": "a_only"}, "status": {"status": "rejected"},
              "type": {"type": "date"}, "origin": {"community_id": "a-id"}}[field])
    warm = lab.c.get(PB + "/activity")
    main._invalidate_annotations_cache()
    cold = lab.c.get(PB + "/activity")
    print("CONTRADICTION", field, "OncePublicX" in warm.text, "OncePublicX" in cold.text)
    assert cold.status_code == warm.status_code == 200 and "OncePublicX" not in cold.text
    assert "OncePublicX" not in warm.text


def test_slug_equivalence(lab):
    lab.b["privacy"] = "private"
    bad = []
    for p in ("/health", "/robots.txt", "/login", TARGET, "/unknown-page", "/photos/", "/not-a-page/", "/events/"):
        for method in ("GET", "HEAD", "POST"):
            rs = [lab.c.request(method, pre + p) for pre in (PB, "/c/does-not-exist")]
            sig = [(r.status_code, len(r.content), r.headers.get("cache-control"), r.headers.get("location")) for r in rs]
            if sig[0] != sig[1]:
                bad.append((method, p, sig))
    print("SLUGS", bad)
    assert not bad


@pytest.mark.parametrize("p", [*MEDIA, "/events", "/photos"])
def test_slash_bytes(lab, p):
    changes = []
    for method in ("GET", "HEAD"):
        a, b = [lab.c.request(method, PB + p + slash, headers={"Host": "other.invalid"}) for slash in ("", "/")]
        print("SLASH", method, p, a.status_code, b.status_code)
        assert not a.is_redirect and not b.is_redirect
        changes.append((a.status_code, b.status_code))
    assert changes == [(200, 200)] * 2


def test_bad_multipart(lab):
    lab.user = lab.admin
    results = {}
    for m, p in [*(("GET", path(p)) for p in old.SELECTORS), ("POST", SUBMIT), ("POST", STORY),
                 ("POST", TARGET + "/metadata"), ("POST", BULK)]:
        r = lab.c.request(m, PB + p, headers={"content-type": "multipart/form-data"}, content=b"no boundary")
        results[(m,p)] = r.status_code
    print("MULTIPART", results)
    assert not lab.writes and all(code == 400 for code in results.values())


def test_callback_last_check(lab, monkeypatch):
    """The OAuth callback is an additional entry to the same archive write."""
    assert lab.c.post(PB + "/api/annotations/stash-and-login", data=story("b_only")).status_code == 200
    lab.db.store.rows("communities").extend([lab.a_row, lab.b])
    monkeypatch.setattr(sb, "get_community_by_slug", REAL_LOOKUP)
    before = sb.load_photos_for_community
    switches = []
    def late(cid):
        if cid == "b-id" and scope.refreshing_owners.get():
            lab.b["privacy"] = "private"
            switches.append(cid)
        return before(cid)
    monkeypatch.setattr(sb, "load_photos_for_community", late)
    r = lab.c.post(PA + "/auth/session", data={"access_token": "synthetic"})
    print("CALLBACK", switches, r.status_code, len(lab.a))
    assert switches and not lab.a



@pytest.mark.parametrize("p", [RAW, TARGET, SUBMIT])
def test_independent_visibility(coupled, monkeypatch, p):
    """The second app observes the denial before the first finishes reading the membership table."""
    lab = coupled
    assert lab.c.get(PB + RAW).content == b"b_only"
    witnessed = []
    with app_worker(lab) as other:
        def newer(cid):
            if scope.refreshing_owners.get() and not witnessed:
                moved = other(table="communities", fields={"privacy": "private"}, key="id", value=cid)
                denied = other(url=PB + RAW)
                witnessed.append((moved["count"], denied["code"]))
            return REAL_OWNERS(cid)
        with monkeypatch.context() as mp:
            mp.setattr(sb, "load_photos_for_community", newer)
            r = (lab.c.post(PB + SUBMIT, data=story("b_only"), headers=GOOD)
                 if p == SUBMIT else lab.c.get(PB + p))
        stored = lab.db.table("annotations").select("*").execute().data
        now = lab.c.get(PB + RAW)
        print("WORKER VISIBILITY", p, witnessed, r.status_code, len(r.content), len(stored), now.status_code)
        assert witnessed == [(1, 404)] and now.status_code == 404
        assert not stored and r.status_code in (404, 503) and (p == SUBMIT or not r.content)


def _archive_field(record, field, archive="b-id"):
    """r2 (coordinator, owner decisions 4/5): read a profile field either from per-archive storage
    (metadata.archive_profiles[archive].fields) when present, or from the legacy global location."""
    meta = record.get("metadata") or {}
    profiles = meta.get("archive_profiles") if isinstance(meta, dict) else None
    if isinstance(profiles, dict) and profiles:
        entry = profiles.get(archive) or {}
        return (entry.get("fields") or {}).get(field), True
    return (meta.get(field) if field in meta else record.get(field)), False



@pytest.mark.parametrize("moment", ["before-select", "after-select"])
@pytest.mark.parametrize("entity", ["identity", "photo"])
def test_competing_edits(coupled, monkeypatch, entity, moment):
    """Both apps handle real forms. A finishes after B stages its change, before/after B reads the CAS token."""
    lab = coupled
    lab.user = lab.admin
    if entity == "identity":
        target_path, field, table, key, ident = N + "metadata", "bio", "identities", "identity_id", "ident-joint"
        fn = "write_scoped_identity"
    else:
        target_path, field, table, key, ident = TARGET + "/metadata", "caption", "photos", "photo_id", "b_only"
        fn = "write_photo_metadata_batch"
        # Add a second archive owner without changing B's ownership.
        lab.db.table("photo_communities").insert({"community_id": "a-id", "photo_id": ident}).execute()
    previous = getattr(sb, fn)
    query = FixtureQuery.execute
    responses = []
    with app_worker(lab) as other:
        def commit_a():
            # r2: for a shared person the competing writer edits the SAME archive (B), so the race is real under
            # per-archive storage too. The photo case is unchanged.
            base = PB if entity == "identity" else PA
            responses.append(other(method="POST", url=base + target_path, form={field: "committed A"}, admin=True))
        def before_select(*args, **kwargs):
            if not responses:
                commit_a()
            return previous(*args, **kwargs)
        def after_select(q):
            if q._table == table and q._op == "update" and not responses:
                commit_a()
            return query(q)
        with monkeypatch.context() as mp:
            if moment == "before-select":
                mp.setattr(sb, fn, before_select)
            else:
                mp.setattr(FixtureQuery, "execute", after_select)
            r = lab.c.post(PB + target_path, data={field: "staged B"}, headers=HX)
    saved, = lab.db.table(table).select("*").eq(key, ident).execute().data
    value = _archive_field(saved, field)[0] if entity == "identity" else saved.get(field)
    print("STAGED", entity, moment, responses, r.status_code, value, saved.get("version_id"))
    assert len(responses) == 1 and responses[0]["code"] == 200
    assert r.status_code >= 400 and value == "committed A"


@pytest.mark.parametrize("failure", ["none", "no-rows", "disconnect", "version"])
def test_combined_profile_ack(lab, monkeypatch, failure):
    """Both parts of one staged edit survive or neither does, including on transport failure."""
    st = seed(lab)
    lab.user = lab.admin
    target = row(st, "identities", "identity_id", "ident-joint")
    original = deepcopy(target)
    query = FixtureQuery.execute
    attempted = []

    def fail(q):
        if q._table == "identities" and q._op == "update":
            attempted.append(q._payload)
            if failure == "no-rows":
                return FixtureResult([])
            if failure == "disconnect":
                raise ConnectionError("mock transport failure")
            if failure == "version":
                target["version_id"] += 1
        return query(q)

    monkeypatch.setattr(FixtureQuery, "execute", fail)
    r = lab.c.post(PB + N + "metadata", data={"display_name": "Test Joined", "bio": "Text Joined"}, headers=HX)
    data = IdentityRegistry.load_from_postgres().get_identity("ident-joint")
    bio, scoped = _archive_field(data, "bio")
    print("COMBINED", failure, r.status_code, len(attempted), data["name"], bio, scoped)
    assert len(attempted) == 1 and set(attempted[0]) >= {"name", "metadata"}
    if scoped:
        # r2: with per-archive storage, B's text must never appear in the global bio.
        assert data.get("bio") != "Text Joined" and (data.get("metadata") or {}).get("bio") != "Text Joined"
    if failure == "none":
        assert r.status_code == 200 and data["name"] == "Test Joined" and bio == "Text Joined"
    else:
        assert r.status_code >= 400 and data["name"] == original["name"] and not bio
        assert "Text Joined" not in str(main.load_registry().get_identity("ident-joint"))


@pytest.mark.parametrize("qualify", [False, True])
def test_participant_only_legacy(lab, qualify):
    """Remove every event photo. Keep only one shared participant. No extra schema columns."""
    lab.b["privacy"] = "private"
    st = lab.db.store
    event = row(st, "life_events", "id", "event-b")
    if not qualify:
        event["created_by"] = "old-writer@example.test"
    st.rows("event_photos").clear()
    st.rows("event_participants")[:] = [{"event_id": "event-b", "identity_id": "ident-joint"}]
    paths = ["/events", "/events/event-b"]
    lab.user = lab.admin
    # r1 (coordinator, owner decisions 4/5): an unproven (plain or absent) origin may be denied even to B's admin.
    # A qualified B origin must still be visible to B's admin. A and anonymous are always denied below.
    if qualify:
        assert all(event["title"] in lab.c.get(PB + p).text for p in paths)
    lab.user = None
    assert all(lab.c.get(PB + p).status_code == 404 for p in paths)
    views = [lab.c.get(PA + p) for p in paths]
    print("ONE PARTICIPANT", qualify, [(r.status_code, event["title"] in r.text) for r in views])
    assert all(event["title"] not in r.text for r in views)


def test_shared_date_from_form(lab, monkeypatch):
    """No invented origin columns. A private edit is visible to B's curator but should not surface in A."""
    lab.owners["a-id"].add("b_only")
    lab.b["privacy"] = "private"
    lab.db.store.rows("date_labels").append(dict(photo_id="b_only", data={
        "best_year_estimate": 1908, "estimated_decade": 1900, "source": "gemini"}))
    monkeypatch.setattr(main, "_load_date_labels", DATES)
    monkeypatch.setattr(main, "_date_labels_cache", None)
    p = "/tools/estimate?photo=b_only"
    # r3 (coordinator): a baseline with no origin on a co-owned photo may be shown or withheld in A (it was "1908" in A).
    assert lab.c.get(PA + p).status_code == 200
    lab.user = lab.admin
    edit = lab.c.post(PB + TARGET + "/correct-date", data={"correction_year": "1867"}, headers=HX)
    assert edit.status_code == 200 and "Verified" in edit.text
    assert "1867" in lab.c.get(PB + p).text
    lab.user = None
    assert lab.c.get(PB + p).status_code == 404
    a = lab.c.get(PA + p)
    print("FORM DATE", a.status_code, "1867" in a.text, "1908" in a.text)
    assert a.status_code == 200 and "1867" not in a.text


@pytest.mark.parametrize("kind", ["rename", "notes", "metadata", "photo", "proposal"])
def test_check_returned_fields(lab, monkeypatch, kind):
    """The target key matches but the response differs. Distinguish silent failure from a success message."""
    st = seed(lab)
    lab.user = lab.admin
    before = FixtureQuery.execute
    hit = []
    route = {"photo": TARGET + "/metadata", "proposal": SUBMIT}.get(kind, IP + kind)
    def unchanged(q):
        if q._op == "update" and q._table in {"identities", "photos"}:
            old = deepcopy(q._matching(st.rows(q._table)))
            hit.append(len(old))
            return FixtureResult(old)
        if q._op == "upsert" and q._table == "annotations":
            old = deepcopy(q._payload[0])
            old["data"]["value"] = "other text"
            hit.append(1)
            return FixtureResult([old])
        return before(q)
    monkeypatch.setattr(FixtureQuery, "execute", unchanged)
    r = action(lab, "POST", route)
    messages = re.findall("updated|renamed to|new note|pending review", r.text, re.I)
    print("FIELD ACK", kind, hit, r.status_code, messages)
    # A redisplayed empty panel is silent loss, distinct from falsely announcing an update.
    assert hit == [1] and not messages and r.status_code >= 400


@pytest.mark.parametrize("kind", ["private", "unpublished"])
def test_stored_json_url(lab, monkeypatch, kind):
    """A serialized attachment contains a previously approved URL. The ordinary URL field is the control."""
    from app import face_alignment
    configure_objects(monkeypatch)
    direct = lab.c.get(PB + TARGET).json()["photo_url"]
    assert direct.startswith(OBJECT)
    content = dict(photo_id="b_only", scene_context=direct)
    monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda _: None)
    monkeypatch.setattr(face_alignment, "load_alignments", lambda _: {"b_only": content})
    if kind == "unpublished":
        monkeypatch.setattr(scope, "PUBLIC_MEDIA", frozenset())
    else:
        lab.b.update(privacy="private", owner_id=lab.viewer.id)
        lab.user = lab.viewer
    assert OBJECT not in lab.c.get(PB + TARGET).text
    r = lab.c.get(PB + RECORDS[-1])
    print("JSON TEXT", kind, r.status_code, direct in r.text)
    assert r.status_code in (200, 404) and direct not in r.text
