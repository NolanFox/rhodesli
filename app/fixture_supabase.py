"""Credential-free, in-memory stand-in for the Supabase client (local testing only).

Activated by ``RHODESLI_FIXTURE_DIR`` (a directory of ``<table>.json`` files, each a
list of row dicts, built by ``scripts/build_local_fixture.py``). It implements the
subset of the supabase-py / PostgREST query builder the app uses, so a local run
exercises the same ``DATA_SOURCE=postgres`` code paths as production without any
network, credentials or real database.

Safety:
- Refuses to activate when ``SUPABASE_URL`` is also set (never shadows a real DB) or on Railway.
- Point ``DATA_DIR`` at a COPY of the snapshot: app save paths still write JSON backups there.

Semantics: a subset of PostgREST (projection, loose eq, neq that excludes NULLs as SQL does, in_,
comparisons, like/ilike as substring matches with % stripped, order, range, limit, exact count). Unknown tables and RPCs return no rows, unknown
projected columns come back as None, and rows keep fixture-file order unless ordered, so a test
that passes here can still depend on behavior the real database does not guarantee.
- Writes (insert/upsert/update/delete) change only this process's memory; nothing is
  written back to the fixture files or anywhere else.
"""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Primary keys used for upsert matching; tables not listed fall back to "id".
_PRIMARY_KEYS = {
    "photos": ("photo_id",),
    "identities": ("identity_id",),
    "photo_faces": ("face_id",),
    "date_labels": ("photo_id",),
    "photo_locations": ("photo_id",),
    "photo_communities": ("photo_id", "community_id"),
    "identity_communities": ("identity_id", "community_id"),
    "face_gemini_alignments": ("photo_id",),
    "birth_year_estimates": ("identity_id",),
    "gedcom_matches": ("identity_id",),
}


class FixtureConfigError(RuntimeError):
    pass


class FixtureResult:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


def _coerce(a, b):
    """Compare loosely the way PostgREST string filters do (``eq.true`` vs True)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return str(a).lower() == str(b).lower()
    return a == b or str(a) == str(b)


class FixtureQuery:
    def __init__(self, store: "FixtureStore", table: str):
        self._store = store
        self._table = table
        self._op = "select"
        self._columns = "*"
        self._count = None
        self._filters = []
        self._order = []
        self._range = None
        self._limit = None
        self._payload = None
        self._on_conflict = None
        self._membership_guard = None

    # --- query construction -------------------------------------------------
    def select(self, columns="*", count=None, **_kwargs):
        self._op = "select"
        self._columns = columns
        self._count = count
        return self

    def _add(self, fn):
        self._filters.append(fn)
        return self

    def eq(self, col, val):
        return self._add(lambda r: _coerce(r.get(col), val))

    def neq(self, col, val):
        # SQL/PostgREST: NULL <> x is not true, so NULL rows never match neq
        return self._add(lambda r: r.get(col) is not None and not _coerce(r.get(col), val))

    def in_(self, col, values):
        values = list(values)
        return self._add(lambda r: any(_coerce(r.get(col), v) for v in values))

    def is_(self, col, val):
        if val in (None, "null"):
            return self._add(lambda r: r.get(col) is None)
        return self.eq(col, val)

    def _cmp(self, col, val, op):
        def fn(r):
            x = r.get(col)
            if x is None:
                return False
            try:
                return op(x, val)
            except TypeError:
                return op(str(x), str(val))

        return self._add(fn)

    def gt(self, col, val):
        return self._cmp(col, val, lambda a, b: a > b)

    def gte(self, col, val):
        return self._cmp(col, val, lambda a, b: a >= b)

    def lt(self, col, val):
        return self._cmp(col, val, lambda a, b: a < b)

    def lte(self, col, val):
        return self._cmp(col, val, lambda a, b: a <= b)

    def ilike(self, col, pattern):
        needle = str(pattern).replace("%", "").lower()
        return self._add(lambda r: needle in str(r.get(col) or "").lower())

    def like(self, col, pattern):
        needle = str(pattern).replace("%", "")
        return self._add(lambda r: needle in str(r.get(col) or ""))

    def filter(self, col, op, val):
        ops = {"eq": self.eq, "neq": self.neq, "gt": self.gt, "gte": self.gte, "lt": self.lt, "lte": self.lte}
        if op in ops:
            return ops[op](col, val)
        if op == "is":
            return self.is_(col, val)
        if op == "in":
            items = str(val).strip("()").split(",")
            return self.in_(col, [i.strip().strip('"') for i in items if i.strip()])
        logger.warning("fixture_supabase: unsupported filter op %s on %s; ignoring", op, self._table)
        return self

    def order(self, col, desc=False, **_kwargs):
        self._order.append((col, desc))
        return self

    def limit(self, n, **_kwargs):
        self._limit = n
        return self

    def range(self, start, end, **_kwargs):
        self._range = (start, end)
        return self

    def single(self):
        self._limit = 1
        return self

    maybe_single = single

    def insert(self, rows, **_kwargs):
        self._op, self._payload = "insert", rows
        return self

    def upsert(self, rows, on_conflict=None, **_kwargs):
        self._op, self._payload = "upsert", rows
        self._on_conflict = on_conflict
        return self

    def update(self, values, **_kwargs):
        self._op, self._payload = "update", values
        return self

    def delete(self, **_kwargs):
        self._op = "delete"
        return self

    # --- execution ----------------------------------------------------------
    def _matching(self, rows):
        return [r for r in rows if all(f(r) for f in self._filters)]

    def _project(self, row):
        cols = (self._columns or "*").strip()
        if cols == "*":
            return copy.deepcopy(row)
        wanted = [c.strip() for c in cols.split(",") if c.strip()]
        return {c: copy.deepcopy(row.get(c)) for c in wanted}

    def execute(self):
        # Model the RPC at the storage boundary. Tests can interleave another
        # owner change immediately before this operation, as a DB client could.
        if self._membership_guard is not None:
            from app.supabase_data import load_photos_for_community

            archive, expected = self._membership_guard
            actual = load_photos_for_community(archive)
            if actual is None or sorted(actual) != expected:
                return FixtureResult([])
        rows = self._store.rows(self._table)
        if self._membership_guard and self._table == "annotations" and self._op == "insert":
            if any(row.get("annotation_id") == self._payload.get("annotation_id") for row in rows):
                return FixtureResult([])  # ON CONFLICT DO NOTHING
        if self._op == "select":
            matched = self._matching(rows)
            for col, desc in reversed(self._order):
                matched.sort(key=lambda r: (r.get(col) is None, r.get(col) if r.get(col) is not None else ""), reverse=desc)
            total = len(matched)
            if self._range is not None:
                matched = matched[self._range[0] : self._range[1] + 1]
            if self._limit is not None:
                matched = matched[: self._limit]
            return FixtureResult([self._project(r) for r in matched], count=total if self._count else None)
        if self._op in ("insert", "upsert"):
            payload = self._payload if isinstance(self._payload, list) else [self._payload]
            keys = tuple(self._on_conflict.split(",")) if self._on_conflict else _PRIMARY_KEYS.get(self._table, ("id",))
            written = []
            for new in payload:
                new = copy.deepcopy(new)
                existing = None
                if self._op == "upsert":
                    existing = next((r for r in rows if all(_coerce(r.get(k), new.get(k)) for k in keys)), None)
                if existing is not None:
                    existing.update(new)
                    written.append(copy.deepcopy(existing))
                else:
                    rows.append(new)
                    written.append(copy.deepcopy(new))
            return FixtureResult(written)
        if self._op == "update":
            matched = self._matching(rows)
            for r in matched:
                r.update(copy.deepcopy(self._payload))
            return FixtureResult([copy.deepcopy(r) for r in matched])
        if self._op == "delete":
            matched = self._matching(rows)
            ids = {id(r) for r in matched}
            rows[:] = [r for r in rows if id(r) not in ids]
            return FixtureResult([copy.deepcopy(r) for r in matched])
        raise FixtureConfigError(f"unsupported operation {self._op}")


class FixtureStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self._tables: dict[str, list[dict]] = {}

    def rows(self, table: str) -> list[dict]:
        if table not in self._tables:
            path = self.directory / f"{table}.json"
            self._tables[table] = json.loads(path.read_text()) if path.exists() else []
        return self._tables[table]


class FixtureClient:
    """Minimal supabase-py lookalike backed by FixtureStore."""

    is_fixture = True

    def __init__(self, directory):
        self.store = FixtureStore(directory)

    def table(self, name: str) -> FixtureQuery:
        return FixtureQuery(self.store, name)

    def rpc(self, name, params=None):
        if name in {"archive_insert_story", "archive_mark_read"}:
            archive, members = params["p_archive"], params["p_members"]
            if not archive or not members:
                return _NoopRpc()
            if name == "archive_insert_story":
                row = params["p_row"]
                if row["data"]["community_id"] != archive or row["status"] not in {"pending", "pending_unverified"}:
                    return _NoopRpc()
                query = self.table("annotations").insert(row)
            else:
                expected = params["p_expected"]
                if not expected.get("id") or not expected.get("user_id"):
                    return _NoopRpc()
                query = self.table("notifications").update({"is_read": True}).eq("is_read", False)
                for key, value in expected.items():
                    query = query.is_(key, "null") if value is None else query.eq(key, value)
            query._membership_guard = archive, members
            return query
        logger.info("fixture_supabase: rpc %s ignored (no SQL in fixture mode)", name)
        return _NoopRpc()


class _NoopRpc:
    def execute(self):
        return FixtureResult([])


def fixture_client_from_env() -> FixtureClient | None:
    """Return a FixtureClient when RHODESLI_FIXTURE_DIR is set; refuse alongside a real DB."""
    directory = os.environ.get("RHODESLI_FIXTURE_DIR")
    if not directory:
        return None
    if os.environ.get("SUPABASE_URL"):
        raise FixtureConfigError("RHODESLI_FIXTURE_DIR and SUPABASE_URL are both set; refusing to shadow a real database")
    if any(k.startswith("RAILWAY_") for k in os.environ):
        raise FixtureConfigError("RHODESLI_FIXTURE_DIR is set on Railway; the fixture is for local testing only")
    path = Path(directory)
    if not path.is_dir():
        raise FixtureConfigError(f"RHODESLI_FIXTURE_DIR {path} is not a directory")
    logger.warning("Using in-memory fixture database from %s (local testing only; writes are not persisted)", path)
    return FixtureClient(path)
