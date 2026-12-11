"""Only a locally configured JSON runtime can serve without community data."""

import pytest


@pytest.mark.parametrize(
    "runtime,environment,required",
    [
        ("postgres", None, True),
        ("json", None, False),
        ("json", "json", False),
        ("json", "postgres", True),
        ("postgres", "json", True),
        ("json", "", True),
        ("unknown", None, True),
    ],
)
def test_scope_follows_runtime_but_never_overrides_database_hints(monkeypatch, runtime, environment, required):
    from app import archive_scope, browse_routes, main

    keys = ("SUPABASE_URL", "RHODESLI_FIXTURE_DIR", "DATABASE_URL")
    for key in (*keys, "DATA_SOURCE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(main, "DATA_SOURCE", runtime)
    if environment is not None:
        monkeypatch.setenv("DATA_SOURCE", environment)
    assert browse_routes._scope_is_configured is archive_scope.database_required
    assert archive_scope.database_required() is required
    for key in keys:
        with monkeypatch.context() as local:
            local.setenv(key, "synthetic")
            assert archive_scope.database_required() is True
