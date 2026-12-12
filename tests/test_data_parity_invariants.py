"""Structural tests to prevent split-brain regression.

Session 105b: These tests read source code and verify that dual-write patterns
are maintained. They catch if someone removes a Supabase write path in a future session.
"""

import ast
import inspect

import pytest


class TestSaveRegistryDualWrite:
    """save_registry() must write to both JSON and Supabase."""

    def test_save_registry_calls_shadow_write_identities_batch(self):
        """save_registry() must call shadow_write_identities_batch."""
        from app.main import save_registry

        source = inspect.getsource(save_registry)
        assert "shadow_write_identities_batch" in source, (
            "save_registry() must call shadow_write_identities_batch for Supabase dual-write"
        )

    def test_save_photo_registry_calls_shadow_write_photos_batch(self):
        """save_photo_registry() must call shadow_write_photos_batch."""
        from app.main import save_photo_registry

        source = inspect.getsource(save_photo_registry)
        assert "shadow_write_photos_batch" in source, (
            "save_photo_registry() must call shadow_write_photos_batch for Supabase dual-write"
        )

    def test_save_photo_registry_calls_shadow_write_photo_faces_batch(self):
        """save_photo_registry() must call shadow_write_photo_faces_batch (Lesson 145)."""
        from app.main import save_photo_registry

        source = inspect.getsource(save_photo_registry)
        assert "shadow_write_photo_faces_batch" in source, (
            "save_photo_registry() must call shadow_write_photo_faces_batch — "
            "photo_faces must be written alongside photos (Lesson 145)"
        )


class TestBackgroundIngestDualWrite:
    """_background_ingest() must write photo_faces to Supabase."""

    def test_background_ingest_calls_shadow_write_photo_faces_batch(self):
        """_background_ingest() must call shadow_write_photo_faces_batch."""
        import app.upload_routes

        source = inspect.getsource(app.upload_routes)
        assert "shadow_write_photo_faces_batch" in source, (
            "upload_routes must call shadow_write_photo_faces_batch — "
            "upload pipeline must write photo_faces to Supabase (Lesson 145)"
        )


class TestSyncPushDualWrite:
    """sync push handler must write photo_faces to Supabase."""

    def test_sync_push_calls_shadow_write_photo_faces_batch(self):
        """/api/sync/push handler must call shadow_write_photo_faces_batch."""
        import app.sync_routes

        source = inspect.getsource(app.sync_routes)
        assert "shadow_write_photo_faces_batch" in source, (
            "sync_routes must call shadow_write_photo_faces_batch — /api/sync/push must write photo_faces (Lesson 145)"
        )


class TestNoSilentExceptionSwallowing:
    """supabase_data.py must not silently swallow exceptions with bare pass."""

    def test_no_broad_except_pass_in_supabase_data(self):
        """No broad `except Exception` blocks should use bare `pass` — must at minimum log.

        Narrow exceptions (ImportError for optional deps, json.JSONDecodeError for parsing)
        are acceptable with pass since they have well-defined fallback behavior.
        """
        import app.supabase_data

        source = inspect.getsource(app.supabase_data)

        tree = ast.parse(source)
        broad_pass_handlers = []

        allowed_narrow = {"ImportError", "JSONDecodeError", "TypeError", "ValueError"}

        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    if node.type is None:
                        broad_pass_handlers.append(node.lineno)
                    elif isinstance(node.type, ast.Name) and node.type.id == "Exception":
                        broad_pass_handlers.append(node.lineno)
                    elif isinstance(node.type, ast.Tuple):
                        names = {elt.id for elt in node.type.elts if isinstance(elt, ast.Name)}
                        if not names.issubset(allowed_narrow):
                            broad_pass_handlers.append(node.lineno)
                    elif isinstance(node.type, ast.Name) and node.type.id not in allowed_narrow:
                        broad_pass_handlers.append(node.lineno)

        assert len(broad_pass_handlers) == 0, (
            f"supabase_data.py has broad `except: pass` at lines {broad_pass_handlers} — "
            "all broad exception handlers must at minimum log the error (Lesson 136)"
        )


class TestHealthParityUsesTotalIdentities:
    """Health endpoint must compare total identities (including merged) for parity."""

    def test_health_passes_include_merged_to_parity_check(self):
        """Health endpoint must use include_merged=True for identity count."""
        from app import page_routes

        source = inspect.getsource(page_routes.health)
        assert "include_merged=True" in source, (
            "Health endpoint must pass include_merged=True to _check_data_parity "
            "so JSON count matches Supabase (which stores all identities including merged)"
        )


class TestStartupParityCheck:
    """Startup event must include a parity check."""

    def test_startup_event_has_parity_check(self):
        """startup_event must reference _startup_parity_check or _check_data_parity."""
        from app.main import startup_event

        source = inspect.getsource(startup_event)
        assert "_startup_parity_check" in source or "_check_data_parity" in source, (
            "startup_event must include a parity check (Session 105b Phase 2)"
        )


def _call_name(node):
    if isinstance(node, ast.Call):
        return getattr(node.func, "attr", getattr(node.func, "id", None))


def _route(fn):
    return next(
        (
            d.args[0].value
            for d in fn.decorator_list
            if _call_name(d) == "rt" and d.args and isinstance(d.args[0], ast.Constant)
        ),
        None,
    )


def _require_comment_sync(source):
    """Fail closed on future direct publication. A sync must follow the save on the same straight-line path."""
    tree = ast.parse(source)
    unmatched = {n for n in ast.walk(tree) if _call_name(n) == "_save_person_comments"}
    if not unmatched:
        return
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        hide = _route(fn) == "/api/person/{person_id}/comment/{comment_id}/hide"
        pending = None
        for stmt in fn.body:
            value = stmt.value if isinstance(stmt, (ast.Expr, ast.Assign, ast.Return)) else None
            if isinstance(value, ast.Await):
                value = value.value
            if value in unmatched:
                if hide:
                    unmatched.remove(value)
                else:
                    pending = value
            elif _call_name(value) == "sync_person_comment":
                unmatched.discard(pending)
                pending = None
            if not isinstance(stmt, (ast.Expr, ast.Assign, ast.Import, ast.ImportFrom, ast.Pass)):
                pending = None  # No credit across exits, branches or nested definitions.
    assert not unmatched, "Direct publication requires sync_person_comment"


def _writers(module, *keys):
    """Compile just the candidate functions, including in-memory source substitutions.

    FastHTML reuses the name post. Select each by route and omit registration so
    even the legacy admin components run without changing the route policy.
    """
    namespace = vars(module).copy()
    result = {}
    for fn in ast.parse(inspect.getsource(module)).body:
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        key = _route(fn) if fn.name == "post" else fn.name
        if key not in keys:
            continue
        assert key not in result, key
        if key == "_save_pending_story":
            assert not any(_call_name(n) == "insert" for n in ast.walk(fn)), "No unguarded story insert"
        fn.decorator_list = []
        exec(compile(ast.Module(body=[fn], type_ignores=[]), module.__file__, "exec"), namespace)
        result[key] = namespace[fn.name]
    assert result.keys() == set(keys), module.__name__
    return result


def _check_story_writes(patch, directory):
    import asyncio
    from copy import deepcopy
    from unittest.mock import Mock

    from starlette.requests import Request

    from app import main
    from app import admin_routes, archive_scope, auth, auth_routes, engagement_routes, person_routes, supabase_data
    from app.fixture_supabase import FixtureClient, FixtureQuery
    from tests.test_archive_contract_people import B, SCOPES, synthetic_archive

    db = FixtureClient(directory)
    synthetic_archive(patch, directory, db).close()  # Only use the synthetic registry and client bindings.
    rows = db.store.rows("annotations")
    rpc = Mock(wraps=db.rpc)
    patch.setattr(db, "rpc", rpc)
    # Isolate persistence after authorization. The HTTP tests cover fresh scope resolution on login.
    scope = archive_scope.ArchiveScope(dict(B, privacy="public"), SCOPES[B["id"]])
    patch.setattr(archive_scope, "_visibility", {})
    patch.setattr(supabase_data, "get_community_by_slug", lambda slug: scope.community if slug == B["slug"] else None)
    viewer = auth.User(id="writer", email="writer@example.test")
    patch.setattr(archive_scope, "current_scope", lambda: scope)
    patch.setattr(archive_scope, "scope_for", lambda request: scope)
    patch.setattr(archive_scope, "retire_membership", Mock())
    patch.setattr(main, "DATA_SOURCE", "postgres")
    for module in (auth, main, person_routes, admin_routes):
        patch.setattr(module, "get_current_user", lambda sess: scope.viewer)
    patch.setattr(main, "get_oauth_url", lambda *args: None)
    patch.setattr(main, "log_user_action", Mock())
    patch.setattr(admin_routes, "_log_audit", Mock())
    patch.setattr(person_routes, "get_supabase_client", lambda: db)
    patch.setattr(person_routes, "_comment_rate_limit", {})
    patch.setattr(engagement_routes, "_annotations_cache", None)
    patch.setattr(engagement_routes, "_annotations_cache_ts", 0.0)

    async def login(*args):
        scope.viewer = viewer
        return {"id": viewer.id, "email": viewer.email}, None

    patch.setattr(main, "login_with_supabase", login)
    patch.setattr(main, "get_user_from_token", login)
    writes = []
    execute = FixtureQuery.execute

    def record(query):
        result = execute(query)
        if query._op != "select":
            writes.append((query._table, query._op, query._membership_guard, deepcopy(query._payload)))
        return result

    patch.setattr(FixtureQuery, "execute", record)
    direct = "/api/person/{person_id}/comment"
    submit, guest, stash, password = (
        "/api/annotations/" + suffix for suffix in ("submit", "guest-submit", "stash-and-login", "login-and-submit")
    )
    oauth = "/auth/session"
    single, batch = "/admin/approvals/{ann_id}/approve", "/admin/approvals/batch-approve"
    person = _writers(person_routes, direct, "_save_pending_story")
    patch.setattr(person_routes, "_save_pending_story", person["_save_pending_story"])
    forms = _writers(
        engagement_routes, submit, guest, stash, password,
        "_save_proposal", "_submit_pending_annotation", "_save_annotations",
    )
    # Preserve the actual import edges. Don't silently repair a broken re-export.
    for name in ("_save_annotations", "_submit_pending_annotation"):
        assert getattr(main, name) is getattr(engagement_routes, name)
        patch.setattr(main, name, forms[name])
    patch.setattr(supabase_data, "sync_annotations", _writers(supabase_data, "sync_annotations")["sync_annotations"])
    callback = _writers(auth_routes, oauth)[oauth]
    approvals = _writers(admin_routes, single, batch)

    headers = [(b"origin", b"http://localhost"), (b"host", b"localhost")]
    intake = ((direct, None), (guest, None), (submit, None), (submit, viewer), (password, None), (oauth, None))
    db.store.rows("photos").extend({"photo_id": pid} for pid in scope.ids)
    cases = [(path, user, "identity", "postgres") for path, user in intake]
    cases.extend([
        (direct, viewer, "identity", "postgres"),
        (submit, None, "photo", "postgres"),
        (guest, None, "identity", "json"),
    ])
    for path, user, kind, mode in cases:
        patch.setattr(main, "DATA_SOURCE", mode)
        backup = directory / "annotations.json"
        backup.unlink(missing_ok=True)
        rows.clear()
        writes.clear()
        rpc.reset_mock()
        person_routes._comment_rate_limit.clear()
        main._invalidate_annotations_cache()
        scope.viewer = user
        sess = {}
        request = Request({"type": "http", "method": "POST", "headers": headers, "session": sess, "path": path})
        request.state.community_slug = B["slug"]
        request.state.community = scope.community
        target = "ident-b" if kind == "identity" else "b_only"
        fields = dict(target_type=kind, target_id=target, annotation_type="story", value=path)
        if path == direct:
            author = "Fixture author" if user else ""
            request.state.story_form = ("ident-b", author, path)
            person[path]("ident-b", author=author, text=path, request=request, sess=sess)
        elif path == guest:
            forms[path](**fields, request=request)
        elif path == submit:
            forms[path](**fields, request=request, sess=sess)
        else:
            forms[stash](**fields, sess=sess)
            assert not rows and not writes and "pending_annotation" in sess
            assert rpc.call_count == 1 and rpc.call_args.args[0] == "archive_stash_annotation"
            rpc.reset_mock()
            if path == password:
                asyncio.run(forms[path](viewer.email, "fixture", sess, request=request))
            else:
                asyncio.run(callback("fixture", request=request, sess=sess))

        assert rpc.call_count == 1 and rpc.call_args.args[0] == "archive_insert_story", path
        assert len(rows) == 1 and backup.exists() == (kind == "photo" or mode == "json"), path
        row = rows[0]
        assert writes == [("annotations", "insert", (B["id"], sorted(scope.ids)), row)], path
        data = row["data"]
        assert row[kind + "_id"] == data["target_id"] == target
        assert data["target_type"] == kind
        if path == direct and user:
            assert data["author"] == author
        assert row["annotation_id"] == data["annotation_id"] and row["type"] == data["type"] == "story"
        assert (data["value"], data["community_id"], data["community_slug"]) == (path, B["id"], B["slug"])
        if path in (direct, guest, submit) and user is None:
            assert row["status"] == data["status"] == "pending_unverified" and "user_id" not in data
            assert data["submitted_by"] == "anonymous"
            if mode == "postgres" and kind == "identity":
                pending = deepcopy(row)
        else:
            assert row["status"] == data["status"] == "pending"
            assert (data["user_id"], data["submitted_by"]) == (viewer.id, viewer.email)

    backup.unlink(missing_ok=True)
    patch.setattr(main, "DATA_SOURCE", "postgres")
    scope.viewer = auth.User(id="reviewer", email="reviewer@example.test", is_admin=True)
    for path in (single, batch):
        rows[:] = [deepcopy(pending)]
        writes.clear()
        main._invalidate_annotations_cache()
        if path == batch:
            approvals[path](sess={})
        else:
            request = Request({"type": "http", "method": "POST", "headers": headers})
            asyncio.run(approvals[path](pending["annotation_id"], request=request, sess={}))
        assert writes == [("annotations", "upsert", None, rows)], path
        assert len(rows) == 1 and rows[0]["annotation_id"] == pending["annotation_id"], path
        data = rows[0]["data"]
        assert rows[0]["status"] == data["status"] == "approved"
        assert rows[0]["identity_id"] == data["target_id"] == pending["identity_id"]
        assert data["community_id"] == B["id"] and data["value"] == pending["data"]["value"]
    # Rollback mode also syncs a non-story delta. Observe the actual changed
    # key, independently of the moderation snapshot and guarded story paths.
    patch.setattr(main, "DATA_SOURCE", "json")
    rows.clear()
    writes.clear()
    ann = dict(pending["data"], annotation_id="new-caption", type="caption")
    snapshot = {"annotations": {"new-caption": ann, "unchanged": pending["data"]}}
    assert forms["_save_annotations"](snapshot, changed_id="new-caption") is True, "changed_id"
    assert len(rows) == 1 and rows[0]["data"] == ann, "changed_id"
    assert writes == [("annotations", "upsert", None, rows)], "changed_id"
    return db


class TestSecondaryTableSyncWired:
    """Secondary Supabase tables must have their sync functions called (DATA-015)."""

    def test_person_comments_synced_to_supabase(self):
        """Check actual pending and approved writes as well as future direct publication."""
        from pathlib import Path
        from tempfile import TemporaryDirectory

        # Keep this callable without pytest fixture injection for source-mutation checks.
        with TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patch:
            db = _check_story_writes(patch, Path(directory))
            assert not db.store.rows("person_comments")

        for path in (Path(__file__).resolve().parents[1] / "app").rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if "_save_person_comments" in source:
                _require_comment_sync(source)

    def test_a_mention_cannot_replace_comment_persistence(self):
        with pytest.raises(AssertionError, match="sync_person_comment"):
            _require_comment_sync(
                "def approve_pending_story():\n    _save_person_comments({})\n    # sync_person_comment()\n"
            )

    def test_birth_year_estimate_synced_to_supabase(self):
        """Birth year accept path must call sync_birth_year_estimate."""
        import app.admin_routes

        source = inspect.getsource(app.admin_routes)
        assert "sync_birth_year_estimate" in source, (
            "admin_routes must call sync_birth_year_estimate when accepting birth years — "
            "DATA-015: birth_year_estimates sync function was dead code"
        )


class TestCommunityTableWritesExist:
    """Community membership tables must be written during uploads and syncs."""

    def test_upload_writes_photo_communities(self):
        """Upload pipeline must call add_photo_to_community."""
        import app.upload_routes

        source = inspect.getsource(app.upload_routes)
        assert "add_photo_to_community" in source, (
            "upload_routes must call add_photo_to_community — uploaded photos must be assigned to their community"
        )

    def test_upload_writes_identity_communities(self):
        """Upload pipeline must call add_identity_to_community."""
        import app.upload_routes

        source = inspect.getsource(app.upload_routes)
        assert "add_identity_to_community" in source, (
            "upload_routes must call add_identity_to_community — "
            "new identities from uploads must be assigned to their community"
        )

    def test_sync_push_writes_photo_communities(self):
        """Sync push must call add_photo_to_community."""
        import app.sync_routes

        source = inspect.getsource(app.sync_routes)
        assert "add_photo_to_community" in source, (
            "sync_routes must call add_photo_to_community — pushed photos must be assigned to their community"
        )


class TestDateEstimationSyncsToSupabase:
    """Date estimation must sync results to Supabase."""

    def test_estimate_routes_syncs_date_labels(self):
        """Estimate routes must call sync_date_label or sync_date_labels_batch."""
        import app.estimate_routes

        source = inspect.getsource(app.estimate_routes)
        assert "sync_date_label" in source, "estimate_routes must sync date labels to Supabase"

    def test_estimate_routes_syncs_photo_locations(self):
        """Estimate routes must call sync_photo_location or sync_photo_locations_batch."""
        import app.estimate_routes

        source = inspect.getsource(app.estimate_routes)
        assert "sync_photo_location" in source, "estimate_routes must sync photo locations to Supabase"
