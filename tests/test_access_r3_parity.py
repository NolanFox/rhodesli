"""Offline negative controls for the DATA-015 story invariant."""

import ast
import inspect
import re
from importlib import import_module

import pytest

from tests import test_data_parity_invariants as parity


@pytest.mark.parametrize("decoy", [
    "return\n    sync_person_comment()",
    "raise RuntimeError\n    db.sync_person_comment()",
    "if False:\n        sync_person_comment()",
    "def unused():\n        sync_person_comment()",
    "False and db.sync_person_comment()",
])
def test_unexecuted_comment_sync_is_insufficient(decoy):
    with pytest.raises(AssertionError, match="sync_person_comment"):
        parity._require_comment_sync(f"def publish():\n    store._save_person_comments({{}})\n    {decoy}")


DIRECT = "/api/person/{person_id}/comment"
GUEST = "/api/annotations/guest-submit"
SUBMIT = "/api/annotations/submit"
LOGIN = "/api/annotations/login-and-submit"
OAUTH = "/auth/session"
SINGLE = "/admin/approvals/{ann_id}/approve"
BATCH = "/admin/approvals/batch-approve"


@pytest.mark.parametrize("module_name,writer,called,failed_path", [
    ("person_routes", DIRECT, "_save_pending_story", DIRECT),
    ("person_routes", "_save_pending_story", "execute", DIRECT),
    ("engagement_routes", GUEST, "_save_proposal", GUEST),
    ("engagement_routes", SUBMIT, "_save_proposal", SUBMIT),
    ("engagement_routes", "_save_proposal", "_save_pending_story", GUEST),
    ("engagement_routes", "_submit_pending_annotation", "_save_proposal", LOGIN),
    ("engagement_routes", LOGIN, "_submit_pending_annotation", LOGIN),
    ("auth_routes", OAUTH, "_submit_pending_annotation", OAUTH),
    ("admin_routes", SINGLE, "_save_annotations", SINGLE),
    ("admin_routes", BATCH, "_save_annotations", BATCH),
    ("engagement_routes", "_save_annotations", "sync_annotations", SINGLE),
    ("supabase_data", "sync_annotations", "execute", SINGLE),
    ("engagement_routes", "_save_annotations", "sync_annotations", "changed_id"),
])
@pytest.mark.parametrize("dead", [False, True], ids=["removed", "unreachable"])
def test_each_story_write_is_required(monkeypatch, module_name, writer, called, failed_path, dead):
    """Change just one call. Leave sibling handlers and merge-error saves intact."""
    module = import_module("app." + module_name)
    getsource = inspect.getsource
    source = getsource(module)
    fn, = (
        node for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and (parity._route(node) if node.name == "post" else node.name) == writer
    )
    # Breadth first selects the unconditional single-approval save before its nested error handlers.
    call = next(
        n for n in ast.walk(fn) if parity._call_name(n) == called
        and (failed_path != "changed_id" or "changed_id" in ast.unparse(n))
    )
    original = ast.get_source_segment(source, call)
    replacement = f"({original} if False else True)" if dead else "True"
    lines = source.splitlines(keepends=True)
    start = call.lineno - 1
    changed = "".join(lines[:start]) + "".join(lines[start:]).replace(original, replacement, 1)
    assert changed != source
    ast.parse(changed)

    check = parity.TestSecondaryTableSyncWired().test_person_comments_synced_to_supabase
    check()
    monkeypatch.setattr(inspect, "getsource", lambda obj: changed if obj is module else getsource(obj))
    with pytest.raises(AssertionError, match=re.escape(failed_path)):
        check()
