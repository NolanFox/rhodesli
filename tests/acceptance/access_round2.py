"""Offline acceptance, synthetic archives only. Copy under tests/ and run with pytest.
Optional old-app control from repo root: ACCESS2_BASE=HEAD^ python -m tests.test_zz_access2_probes -k ...
Only changed application modules are substituted in memory. No checkout, DDL or network.
"""

import ast
import asyncio
import importlib.abc
import importlib.util
import inspect
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

HERE = Path(__file__).resolve()
ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=HERE.parent, text=True).strip())


def git(*args):
    return subprocess.check_output(["git", *args], text=True, cwd=ROOT).strip()


if __name__ == "__main__":
    rev = git("rev-parse", "--verify", os.environ["ACCESS2_BASE"] + "^{commit}")
    files = git("diff", "--name-only", "--diff-filter=M", rev, "HEAD", "--", "app").splitlines()
    sources = {f[:-3].replace("/", "."): (f, git("show", rev + ":" + f)) for f in files if f.endswith(".py")}
    loaded = set()

    class Earlier(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, fullname, path, target=None):
            if fullname in sources:
                return importlib.util.spec_from_loader(fullname, self)

        def exec_module(self, module):
            f, source = sources[module.__name__]
            module.__file__ = str(ROOT / f)
            exec(compile(source, module.__file__, "exec"), vars(module))
            loaded.add(module.__name__)

    assert sources and not sources.keys() & sys.modules.keys()
    sys.meta_path.insert(0, Earlier())
    code = pytest.main([str(HERE), *sys.argv[1:]])
    print("Old app control", rev, sorted(loaded))
    assert loaded == set(sources)
    raise SystemExit(code)


# Reuse the frozen synthetic world and recorder. No test functions are imported.
from tests.acceptance.access_round1 import w, PREFIX, STORY, ONE, ALL, DISC, GOOD, read, notice

ANNS = "/api/annotations/"
SUBMIT, GUEST = ANNS + "submit", ANNS + "guest-submit"
STORIES = (STORY, SUBMIT, GUEST)
WRITES = (*STORIES, ONE, ALL)


def form(value="Story", target="ident-b"):
    return dict(target_type="identity", target_id=target, annotation_type="story", value=value)


def post(w, path, value="Story", headers=None, target="ident-b"):
    if path in (ONE, ALL):
        w.user = w.viewer
        fields = None
    elif path == STORY:
        fields = {"text": value}
        path = path.replace("ident-b", target)
    else:
        fields = form(value, target)
    return w.c.post(PREFIX + path, headers=GOOD if headers is None else headers, data=fields)


@pytest.mark.parametrize("path", WRITES)
@pytest.mark.parametrize("scheme,host,header,raw,allowed", [
    ("http", "localhost", "Origin", "HTTP://LocalHost:80", True),
    ("http", "localhost:80", "Origin", "http://localhost", True),
    ("https", "localhost:443", "Origin", "https://LOCALHOST", True),
    ("https", "localhost", "Origin", "https://localhost:443", True),
    ("https", "localhost", "Origin", "https://localhost:80", False),
    ("http", "localhost", "Origin", "http://localhost:443", False),
    ("http", "localhost", "Origin", "http://localhost/", False),
    ("https", "[::1]", "Origin", "https://[::1]:443", True),
    ("http", "[::1]:8080", "Origin", "http://[::1]", False),
    ("https", "[::1]:9443", "Origin", "https://[::1]:9443", True),
    ("https", "localhost", "Referer", "https://LOCALHOST:443/path?q=two", True),
    ("http", "localhost", "Referer", "http://localhost?tab=photos", True),
    ("http", "localhost", "Referer", "http://localhost:8080/path?tab=photos", False),
])
def test_browser_origin(w, path, scheme, host, header, raw, allowed):
    w.c.base_url = scheme + "://localhost"
    r = post(w, path, headers={"host": host, header: raw})
    assert (r.status_code, bool(w.writes)) == ((200, True) if allowed else (404, False))


def test_precedence_and_absence(w, monkeypatch):
    from app import main
    monkeypatch.setattr(main, "get_oauth_url", lambda *a: None)
    r = post(w, ANNS + "stash-and-login", headers={})
    assert r.status_code == 200 and "samesite=strict" in r.headers["set-cookie"].lower()
    assert post(w, SUBMIT, headers={**GOOD, "Referer": "https://else.invalid/a"}).status_code == 200
    assert post(w, SUBMIT, headers=[("Referer", "http://localhost/a")] * 2).status_code == 404
    assert len(w.a) == 1


def test_referer_with_list_query(w):
    r = post(w, SUBMIT, headers={"Referer": "http://localhost/family-tree?people=one,two"})
    assert (r.status_code, len(w.a)) == (200, 1)


@pytest.mark.parametrize("is_admin", [False, True])
def test_receipt_recipient_not_archive_role(w, is_admin, monkeypatch):
    w.viewer.is_admin = is_admin
    w.user = w.viewer
    w.communities["fox-family"].update(privacy="private", owner_id=w.user.id)
    foreign = "1dd7ac6a-ee0b-45d2-a516-47c50279d85a"
    w.n.append(notice(foreign, "b_only", "ident-joint", community_id="b-id", user_id="other"))
    rpc = Mock(wraps=w.db.rpc)
    monkeypatch.setattr(w.db, "rpc", rpc)
    for key in (foreign, "bfa66b72-a1e3-48c5-b7e1-1710133ac4c3"):
        r = w.c.post(PREFIX + ONE.replace("np-b", key), headers=GOOD)
        assert (r.status_code, r.content) == (404, b"")
    assert not rpc.called and not w.writes
    assert post(w, ALL).status_code == 200
    assert read(w) == ["np-b", "np-legacy"]
    assert all(p.args[1]["p_expected"]["user_id"] == w.user.id for p in rpc.call_args_list)
    assert rpc.call_count == 2


def test_second_receipt_changes_recipient_at_execute(w):
    w.n[:] = [notice("first", "b_only"), notice("second", "b_only")]
    seen = []

    def handoff(q):
        seen.append(q._membership_guard)
        if len(seen) == 2:
            w.n[1]["user_id"] = "different"

    w.hook = handoff
    r = post(w, ALL)
    assert len(seen) == 2 and all(seen)
    assert r.status_code == 503 and not r.content and read(w) == ["first"]
    retry = post(w, ALL)
    assert retry.status_code == 200 and "Subject second" not in retry.text and read(w) == ["first"]


@pytest.mark.parametrize("path", STORIES)
def test_story_limit_independent_of_quota(w, path, tmp_path):
    for invalid in ("語" * 10001, " " + "語" * 10000, "  "):
        assert post(w, path, invalid).status_code in (400, 404)
    assert not w.a and not w.writes
    assert post(w, path, "語" * 10000).status_code == 200
    assert len(w.a) == 1 and w.a[0]["data"]["value"] == "語" * 10000
    assert not (tmp_path / "annotations.json").exists()


@pytest.mark.parametrize("last", STORIES)
def test_quota_shared_across_signed_guest_and_target(w, last):
    for i, path in enumerate([GUEST, SUBMIT, STORY, GUEST, SUBMIT]):
        w.user = w.viewer if path == SUBMIT else None
        assert post(w, path, str(i), target="ident-joint").status_code == 200
    w.user = None
    r = post(w, last, "sixth")
    assert r.status_code in (404, 429) and len(w.a) == 5 and len(w.writes) == 5
    assert {row["status"] for row in w.a} == {"pending", "pending_unverified"}


@pytest.mark.parametrize("path", WRITES)
@pytest.mark.parametrize("code", ["PGRST202", "42883"])
def test_missing_rpc_at_execute(w, monkeypatch, tmp_path, path, code):
    class Absent(RuntimeError):
        pass

    err = Absent("synthetic database diagnostic")
    err.code = code
    query = Mock()
    query.execute.side_effect = err
    rpc = Mock(return_value=query)
    monkeypatch.setattr(w.db, "rpc", rpc)
    r = post(w, path, "never echo this")
    assert not w.a and not read(w) and not w.writes and not (tmp_path / "annotations.json").exists()
    rpc.assert_called_once()
    assert rpc.call_args.args[0] == ("archive_insert_story" if path in STORIES else "archive_mark_read")
    query.execute.assert_called_once()
    assert "diagnostic" not in r.text and "never echo this" not in r.text
    assert r.status_code == 503, (r.status_code, r.text)


@pytest.mark.parametrize("path", WRITES)
def test_storage_move_then_read(w, path):
    # A failed write must not leave an already warmed, now-disproved read view.
    assert "1900s" in w.c.get(PREFIX + DISC).text
    seen = []

    def transfer(q):
        seen.append((q._table, q._op))
        w.owners["b-id"].discard("b_only")
        w.owners["a-id"].add("b_only")

    w.hook = transfer
    r = post(w, path)
    assert seen and "b_only" not in w.owners["b-id"]
    assert r.status_code in (404, 503) and not read(w) and not w.a, (r.status_code, seen, read(w), len(w.a))
    w.user = w.viewer
    inbox = w.c.get(PREFIX + "/notifications")
    person = w.c.get(PREFIX + "/person/ident-b")
    discover = w.c.get(PREFIX + DISC)
    result = "Subject np-b" in inbox.text, person.status_code, "1900s" in discover.text
    assert result == (False, 404, False), (result, w.checks)


@pytest.mark.parametrize("path", WRITES)
def test_new_member_before_execute(w, path):
    seen = []

    def addition(q):
        seen.append((q._table, q._op))
        w.owners["b-id"].add("a_only")

    w.hook = addition
    r = post(w, path)
    assert seen and "a_only" in w.owners["b-id"]
    assert r.status_code in (404, 503) and not read(w) and not w.a


@pytest.mark.parametrize("callback", ["login", "oauth"])
def test_stashed_person_story_after_login(w, callback, monkeypatch):
    from app import main
    logins = []

    async def login(*_):
        logins.append(True)
        w.user = w.viewer
        return {"id": w.user.id, "email": w.user.email}, None

    monkeypatch.setattr(main, "login_with_supabase", login)
    monkeypatch.setattr(main, "get_user_from_token", login)
    monkeypatch.setattr(main, "get_oauth_url", lambda *a: None)
    r = post(w, ANNS + "stash-and-login", "Remembered")
    assert r.status_code == 200 and "Remembered" in r.text and not w.a
    if callback == "login":
        r = w.c.post(PREFIX + ANNS + "login-and-submit", headers=GOOD,
                     data={"email": w.viewer.email, "password": "fixture"})
    else:
        r = w.c.post("/auth/session", data={"access_token": "fixture"}, headers=GOOD)
    assert logins == [True] and w.user is w.viewer
    assert (r.status_code, len(w.a)) == (200 if callback == "login" else 303, 1)
    row = w.a[0]["data"]
    assert (row["status"], row["value"], row["community_id"]) == ("pending", "Remembered", "b-id")
    assert row["submitted_by"] == w.user.email


def test_signed_in_person_story_without_stash(w):
    w.user = w.viewer
    assert post(w, SUBMIT, "Remembered").status_code == 200
    row, = w.a
    assert row["status"] == "pending" and row["data"]["user_id"] == w.user.id
    assert row["data"]["submitted_by"] == w.user.email and row["data"]["community_id"] == "b-id"


def test_connected_rollback_does_not_shadow_upsert_person_story(w, monkeypatch, tmp_path):
    # Explicit rollback model only. The fixture still supplies a configured client and scope.
    from app import main
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    missing = Mock(side_effect=NotImplementedError())
    monkeypatch.setattr(w.db, "rpc", missing)
    r = post(w, SUBMIT)
    result = (r.status_code, missing.call_count, [(t, op) for t, op, _ in w.writes],
              len(w.a), (tmp_path / "annotations.json").exists())
    assert r.status_code in (404, 503) and not w.writes and not w.a and not result[-1], result


def test_photo_story_boundary(w, monkeypatch):
    # Deliberately separate from the person-story RPC. Test the broader "pending stories" claim.
    rpc = Mock(side_effect=NotImplementedError())
    monkeypatch.setattr(w.db, "rpc", rpc)
    r = w.c.post(PREFIX + SUBMIT, headers=GOOD, data=dict(form(target="b_only"), target_type="photo"))
    result = (r.status_code, rpc.call_count, [(t, op) for t, op, _ in w.writes], len(w.a))
    assert r.status_code in (404, 503) and not w.writes and not w.a, result


def isolated_admin(method, path):
    """Unit-test a legacy component in isolation. Never change scoped route policy."""
    from app import admin_routes
    tree = ast.parse(inspect.getsource(admin_routes))
    fn, = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method
           and any(isinstance(d, ast.Call) and d.args and getattr(d.args[0], "value", None) == path
                   for d in n.decorator_list)]
    fn.decorator_list = []
    ns = vars(admin_routes).copy()
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "<review-component>", "exec"), ns)
    return ns[method]


def moderation_page(w):
    from app import admin_routes, main
    req = SimpleNamespace(state=SimpleNamespace(community=w.communities["fox-family"], community_slug="fox-family"))
    assert main._check_admin({}) is None
    return admin_routes.to_xml(isolated_admin("get", "/admin/approvals")(req, sess={}))


@pytest.mark.parametrize("batch", [True, False])
def test_isolated_approval_reaches_annotation_store(w, batch, monkeypatch):
    from app import admin_routes, main
    from starlette.requests import Request
    assert post(w, SUBMIT).status_code == 200
    aid = w.a[0]["annotation_id"]
    w.user = w.viewer
    w.viewer.is_admin = True
    monkeypatch.setattr(admin_routes, "get_current_user", lambda sess: w.viewer)
    monkeypatch.setattr(admin_routes, "_log_audit", Mock())
    monkeypatch.setattr(main, "log_user_action", Mock())
    path = "/admin/approvals/" + ("batch-approve" if batch else "{ann_id}/approve")
    assert w.c.post(PREFIX + path.format(ann_id=aid), headers=GOOD).status_code == 404
    assert w.a[0]["status"] == "pending_unverified"
    w.writes.clear()
    approve = isolated_admin("post", path)
    if batch:
        approve(sess={})
    else:
        req = Request({"type": "http", "method": "POST", "headers": [(b"origin", b"http://localhost")]})
        asyncio.run(approve(aid, request=req, sess={}))
    (table, op, payload), = w.writes
    item, = payload
    assert (table, op, item["annotation_id"], item["status"]) == ("annotations", "upsert", aid, "approved")
    assert item["data"]["community_id"] == "b-id" and item["data"]["status"] == "approved"


def test_moderation_text_and_scoped_denial(w):
    from app import main
    from playwright.sync_api import sync_playwright
    marker = '<script data-probe="review">Note</script>'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(offline=True, java_script_enabled=False)
            page.route("**/*", lambda route: route.abort())
            page.set_content(w.c.get(PREFIX + "/person/ident-b").text, wait_until="domcontentloaded")
            form_el = page.locator('form:has(#person-story)')
            assert form_el.get_attribute("action") == form_el.get_attribute("hx-post") == PREFIX + SUBMIT
            data = {el.get_attribute("name"): el.get_attribute("value") for el in form_el.locator("input").all()}
            data[form_el.locator("textarea").get_attribute("name")] = marker
            assert w.c.post(form_el.get_attribute("action"), data=data, headers=GOOD).status_code == 200
            assert post(w, STORY, '<em data-probe="review">Other</em>').status_code == 200
            assert "data-probe" not in w.c.get(PREFIX + "/activity").text
            w.user = w.viewer
            w.viewer.is_admin = True
            assert w.c.get(PREFIX + "/admin/approvals").status_code == 404
            for reviewed in (False, True):
                if reviewed:
                    w.a[0]["status"] = "approved"
                    w.a[0]["data"].update(status="approved", reviewed_at="2026-01-01T00:00:00Z")
                    main._invalidate_annotations_cache()
                page.set_content(moderation_page(w), wait_until="domcontentloaded")
                body = page.locator("body").inner_text()
                assert marker[:40] in body and '<em data-probe="review">Other</em>' in body
                assert page.locator("[data-probe]").count() == 0
                assert ("Recently Approved" in body) == reviewed
        finally:
            browser.close()


def test_column_status_both_directions_and_missing(w):
    from app import main
    assert post(w, SUBMIT, "REVIEWSTATUS").status_code == 200
    row, = w.a
    for column, nested, visible in [
        ("approved", "pending", False), ("pending", "approved", False),
        (None, "approved", False), ("approved", None, True),
    ]:
        row["status"] = column
        if nested is None:
            row["data"].pop("status")
        else:
            row["data"]["status"] = nested
        main._invalidate_annotations_cache()
        assert ("REVIEWSTATUS" in w.c.get(PREFIX + "/person/ident-b").text) == visible


def test_null_column_with_legacy_missing_json_status(w):
    from app import main
    w.user = w.viewer
    assert post(w, SUBMIT, "UnknownStatus").status_code == 200
    row, = w.a
    row["status"] = None
    row["data"].pop("status")
    main._invalidate_annotations_cache()
    assert "UnknownStatus" not in w.c.get(PREFIX + "/activity").text
    assert w.c.get(PREFIX + "/my-contributions").status_code == 200


def test_direct_mention_only_is_caught():
    from tests.test_data_parity_invariants import _require_comment_sync
    for mention in ["# sync_person_comment()", "sync_person_comment", "'sync_person_comment()'"]:
        with pytest.raises(AssertionError, match="sync_person_comment"):
            _require_comment_sync("async def approve():\n    store._save_person_comments({})\n    " + mention)
    _require_comment_sync("def approve():\n    _save_person_comments({})\n    db.sync_person_comment()")


def test_direct_dead_call_must_fail():
    from tests.test_data_parity_invariants import _require_comment_sync
    with pytest.raises(AssertionError):
        _require_comment_sync("def approve():\n    _save_person_comments({})\n    return\n    sync_person_comment()")


def _callee(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)


def _null_calls(source, match, value):
    """r1 (coordinator): form-agnostic AST mutant. Replace every matching call with a constant, so
    'return f(..)', 'if not f(..):', 'if f(..) is False:' and bare statements are all neutralised."""
    hits = []

    class T(ast.NodeTransformer):
        def visit_Call(self, node):
            self.generic_visit(node)
            if match(node):
                hits.append(node.lineno)
                return ast.copy_location(ast.Constant(value), node)
            return node

    tree = T().visit(ast.parse(source))
    assert hits, "mutation site not found"
    return ast.unparse(ast.fix_missing_locations(tree))


def _changed_id_sync(n):
    return (_callee(n) == "sync_annotations" and n.args and isinstance(n.args[0], ast.Dict)
            and any(isinstance(k, ast.Name) and k.id == "changed_id" for k in n.args[0].keys))


def _moderation_sync(n):
    a = n.args[0] if n.args else None
    return (_callee(n) == "sync_annotations" and isinstance(a, ast.Call) and _callee(a) == "get"
            and a.args and isinstance(a.args[0], ast.Constant) and a.args[0].value == "annotations")


@pytest.mark.parametrize("kind", ["approval", "sync", "sync_moderation", "generic", "rpc", "control"])
def test_actual_parity_mutations(monkeypatch, kind):
    """Run the real invariant against in-memory source variants. No edits to the app.
    r1: 'sync' and 'generic' are AST mutants (the frozen text forms no longer parse on R4+);
    'sync_moderation' added; 'control' proves an unparse round-trip alone is NOT flagged."""
    from tests.test_data_parity_invariants import TestSecondaryTableSyncWired
    check = TestSecondaryTableSyncWired().test_person_comments_synced_to_supabase
    check()
    text = {
        "approval": ("admin_routes", "_main_mod._save_annotations(annotations)", "pass  # _main_mod._save_annotations(annotations)"),
        "rpc": ("person_routes", 'db.rpc("archive_insert_story",', 'db.rpc("different_operation",'),
    }
    tree = {
        "sync": ("engagement_routes", _changed_id_sync, None),
        "sync_moderation": ("engagement_routes", _moderation_sync, None),
        "generic": ("engagement_routes", lambda n: _callee(n) == "_save_pending_story", True),
    }
    if kind == "control":
        name = "engagement_routes"
        path = ROOT / "app" / (name + ".py")
        changed = ast.unparse(ast.parse(path.read_text()))
    elif kind in text:
        name, old, replacement = text[kind]
        path = ROOT / "app" / (name + ".py")
        source = path.read_text()
        assert old in source
        changed = source.replace(old, replacement)
    else:
        name, match, value = tree[kind]
        path = ROOT / "app" / (name + ".py")
        changed = _null_calls(path.read_text(), match, value)
    ast.parse(changed)
    read_text, getsource = Path.read_text, inspect.getsource

    def substituted(p, *args, **kwargs):
        return changed if p.resolve() == path else read_text(p, *args, **kwargs)

    def inspected(obj):
        return changed if getattr(obj, "__name__", "") == "app." + name else getsource(obj)

    monkeypatch.setattr(Path, "read_text", substituted)
    monkeypatch.setattr(inspect, "getsource", inspected)
    if kind == "control":
        check()
        return
    with pytest.raises(AssertionError):
        check()


@pytest.mark.parametrize("signed", [False, True])
def test_private_intake_no_existence_signal(w, signed, monkeypatch):
    w.communities["fox-family"].update(privacy="private", owner_id="other")
    w.user = w.viewer if signed else None
    rpc = Mock(wraps=w.db.rpc)
    monkeypatch.setattr(w.db, "rpc", rpc)
    for path in STORIES:
        for target in ("ident-b", "absent"):
            r = post(w, path, target=target)
            assert (r.status_code, r.content) == (404, b"")
    assert not w.checks and not rpc.called and not w.writes


def test_configured_json_sync_failure_is_not_success(w, monkeypatch, tmp_path):
    from app import main
    from app.fixture_supabase import FixtureQuery
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    unavailable = Mock(side_effect=ConnectionError("offline"))
    monkeypatch.setattr(FixtureQuery, "upsert", unavailable)
    monkeypatch.setattr(w.db, "rpc", Mock(side_effect=NotImplementedError()))
    r = post(w, SUBMIT)
    result = (r.status_code, "pending review" in r.text, unavailable.called, len(w.a),
              (tmp_path / "annotations.json").exists())
    assert r.status_code in (404, 503) and not result[-1] and not w.a, result
