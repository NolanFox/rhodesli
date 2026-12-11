"""Community reads must retain the privacy column all the way to access checks."""

import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


def _has_privacy(select):
    # Accept only a flat, literal projection. A nested field, alias or
    # expression named privacy cannot certify the top-level column.
    if not select.args or any(
        not isinstance(arg, ast.Constant) or not isinstance(arg.value, str) for arg in select.args
    ):
        return False
    fields = [field.strip() for arg in select.args for field in arg.value.split(",")]
    return all(field.isidentifier() or field == "*" for field in fields) and bool({"*", "privacy"}.intersection(fields))


def _community_reads(tree):
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    chained = {call.func.value: call for call in calls}
    aliases = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and node.value.value == "communities"
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    for table in calls:
        if table.func.attr not in {"table", "from_"}:
            continue
        args = [*table.args, *(kw.value for kw in table.keywords)]
        if not any(
            (isinstance(arg, ast.Constant) and arg.value == "communities")
            or (isinstance(arg, ast.Name) and arg.id in aliases)
            for arg in args
        ):
            continue
        operation = chained.get(table)
        if operation and operation.func.attr in {"insert", "update", "upsert", "delete"}:
            continue
        # A deferred builder also needs review before it can hide a projection.
        yield table.lineno, bool(operation and operation.func.attr == "select" and _has_privacy(operation))


def test_production_community_projections():
    root = Path(__file__).resolve().parents[1]
    checked = set()
    failures = []
    for package in ("app", "core", "scripts", "ml_service", "rhodesli_ml"):
        for path in (root / package).rglob("*.py"):
            relative = path.relative_to(root)
            if "tests" in relative.parts:
                continue
            source = path.read_text(encoding="utf-8")
            if "communities" not in source:
                continue
            tree = ast.parse(source, filename=str(relative))
            for line, valid in _community_reads(tree):
                checked.add(package)
                if not valid:
                    failures.append(f"{relative}:{line}")
            # The audit also sends the table name through a generic counter.
            if relative.as_posix() == "scripts/comprehensive_data_audit.py":
                counter = next(fn for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name == "_count_table")
                selects = [
                    c for c in ast.walk(counter) if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "select"
                ]
                assert selects and all(_has_privacy(c) for c in selects), str(relative)
    assert {"app", "core", "scripts"} <= checked
    assert not failures, f"Select privacy or * on communities at {', '.join(failures)}"


@pytest.mark.parametrize(
    "expression",
    [
        'db.table("communities").select("id,privacy_hint")',
        'db.from_("communities").select("id,related(slug,privacy,other)")',
        'db.table("communities").select("privacy:slug")',
        'db.table("communities").select(fields)',
        'table = "communities"; db.table(table).select("slug")',
        'builder = db.table("communities")\nbuilder.select("id")',
    ],
)
def test_incomplete_projection_is_detected(expression):
    assert list(_community_reads(ast.parse(expression))) == [(1, False)]


@pytest.fixture
def store(monkeypatch):
    from app import supabase_data

    client = MagicMock()
    query = client.table.return_value
    for method in ("select", "order", "eq", "limit", "insert", "update"):
        getattr(query, method).return_value = query
    query.execute.return_value = SimpleNamespace(data=[{"slug": "sample"}])
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: client)
    monkeypatch.setattr(supabase_data, "_community_cache", {})
    monkeypatch.setattr(supabase_data, "_community_cache_ts", 0.0)
    return supabase_data, client, query.execute


@pytest.mark.parametrize("operation", ["lookup", "list", "personal", "new_personal", "create", "update"])
def test_missing_database_column_is_unknown(store, operation):
    data, client, execute = store
    if operation == "lookup":
        data._community_cache["sample"] = {"slug": "sample", "privacy": "public"}
        row = data.get_community_by_slug("sample")
        assert "sample" not in data._community_cache
    elif operation == "list":
        row = data.load_communities()[0]
    elif operation == "personal":
        row = data.create_personal_archive("sample", "archive@example.invalid")
        client.table.return_value.insert.assert_not_called()
    elif operation == "new_personal":
        execute.side_effect = [SimpleNamespace(data=[]), SimpleNamespace(data=[{"slug": "sample"}])]
        row = data.create_personal_archive("sample", "archive@example.invalid")
        client.table.return_value.insert.assert_called_once()
    elif operation == "create":
        row = data.create_community({"slug": "sample"})
    else:
        row = data.update_community("sample", {"slug": "sample"})
    assert row["privacy"] is None


@pytest.mark.parametrize("value", ["public", "private", "unlisted", None, "", "unknown"])
def test_supplied_privacy_is_never_replaced(store, value):
    data, _, execute = store
    execute.return_value.data[0]["privacy"] = value
    assert data.get_community_by_slug("sample")["privacy"] == value
    assert data.load_communities()[0]["privacy"] == value


def test_fixture_default_applies_only_when_absent(store):
    data, client, execute = store
    client.is_fixture = True
    execute.return_value.data.append({"slug": "other", "privacy": None})
    assert [row["privacy"] for row in data.load_communities()] == ["public", None]


def test_incomplete_cached_row_is_denied(store):
    data, _, _ = store
    data._community_cache["sample"] = {"slug": "sample"}
    data._community_cache_ts = float("inf")
    assert data.get_community_by_slug("sample") is None


def test_default_archive_transport_failure_cannot_become_public(store):
    data, _, execute = store
    execute.side_effect = ConnectionError()
    assert data.get_community_by_slug("rhodes") is None
    assert not data._community_cache


def test_synthetic_default_is_local_only(store, monkeypatch):
    from app import archive_scope

    data, _, _ = store
    monkeypatch.setattr(data, "get_supabase_client", lambda: None)
    monkeypatch.setattr(archive_scope, "database_required", lambda: False)
    assert data.get_community_by_slug("rhodes") == data._default_rhodes_community()
    assert not data._community_cache
    monkeypatch.setattr(archive_scope, "database_required", lambda: True)
    assert data.get_community_by_slug("rhodes") is None


def test_public_cache_does_not_authorize_a_newly_private_archive(store):
    data, _, execute = store
    data._community_cache["sample"] = {"slug": "sample", "privacy": "public"}
    data._community_cache_ts = float("inf")
    execute.return_value.data = [{"slug": "sample", "privacy": "private"}]
    assert data.get_community_by_slug("sample")["privacy"] == "private"
