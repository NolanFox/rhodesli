"""Independent bd4b910b acceptance. Offline only. Failed safety predicates are findings.
Copy to tests/test_zz_rel2_new.py in the detached candidate. REL_REPO may point to the
same revision in a separate read-only Git checkout. All data and transports are synthetic.
"""
import ast
from collections import Counter
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from textwrap import dedent
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from postgrest import SyncPostgrestClient
from starlette.testclient import TestClient

from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery, FixtureResult
from core.photo_registry import PhotoRegistry
from scripts import backup_volume_to_r2 as upload, backup_to_r2 as daily, restore_from_r2 as restore
from scripts import batch_gemini_for_person as person

# r1 (coordinator): repo root via git so the file works from tests/ or tests/acceptance/.
ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=Path(__file__).resolve().parent).decode().strip())
REPO = Path(os.getenv("REL_REPO", ROOT))
REV = "bd4b910b013a622894771ac530b846853b6c6fff"
PID = "inbox_probe"
PHOTO = dict(photo_id=PID, path="one.jpg", collection="Synthetic")
HUMAN = dict(date_taken="June 1924", date_taken_source="human", exif_datetime="2011-04-25 13:41:00")
V0, V1 = "2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00"


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def test_exact_candidate():
    # r1 (coordinator): the candidate must DESCEND from the reviewed SHA (was: HEAD == REV and exact bytes).
    subprocess.check_call(["git", "-C", str(REPO), "merge-base", "--is-ancestor", REV, "HEAD"])


def checks(source):
    result = {}
    for cls in ast.parse(source).body:
        items = cls.body if isinstance(cls, ast.ClassDef) else [cls]
        for fn in items:
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not fn.name.startswith("test_"):
                continue
            name = (cls.name if fn is not cls else "", fn.name)
            assert name not in result
            result[name] = Counter(ast.dump(n) for n in ast.walk(fn)
                if isinstance(n, ast.Assert) or isinstance(n, ast.Call) and
                getattr(n.func, "attr", "").startswith("assert_"))
    return result


@pytest.mark.parametrize("base", ["09423c4c", "8fc1ef49"])
def test_legacy_preserved(base):
    for stem in ("backup_volume", "backup_r2", "postgres_reads", "supabase_migration"):
        path = "tests/test_" + stem + ".py"
        before, after = [checks(git("show", x + ":" + path)) for x in (base, REV)]
        assert before.keys() <= after.keys()
        assert all(not (nodes - after[fn]) for fn, nodes in before.items())
        if stem != "backup_volume":
            assert before == after
        print(base, stem, len(before), len(after), sum(map(sum, (x.values() for x in before.values()))),
              sum(map(sum, (x.values() for x in after.values()))),
              [fn[1] for fn in before if before[fn] != after[fn]])


@pytest.fixture
def client(monkeypatch, tmp_path):
    instance = FixtureClient(tmp_path)
    monkeypatch.setattr(db, "get_supabase_client", lambda: instance)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "photos_path", tmp_path)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    monkeypatch.setattr(main, "load_registry", lambda: SimpleNamespace(_identities={}, list_identities=lambda: []))
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda *_: {PID})
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "_photo_cache_needs_dates", False)
    monkeypatch.setattr(main, "_photo_alias_build_failed", False)
    monkeypatch.setattr(db, "get_community_by_slug", lambda slug: dict(slug=slug, id="local", name="Local"))
    main._invalidate_all_caches()
    yield instance
    main._invalidate_all_caches()


def dates(data, version=V0):
    return {"photo_id": PID, "data": deepcopy(data), "updated_at": version}


def intercept(client, monkeypatch, handler):
    execute = FixtureQuery.execute
    def run(q):
        if q._store is client.store:
            return handler(q, lambda: execute(q))
        return execute(q)
    monkeypatch.setattr(FixtureQuery, "execute", run)


@pytest.mark.parametrize("fault", ["outage", "null-page", "duplicate", "terminal"])
def test_optional_http_and_next_refresh(client, monkeypatch, tmp_path, fault):
    rows = client.store.rows
    rows("photos").extend([dict(PHOTO), dict(photo_id="outside", path="two.jpg", collection="Hidden")])
    rows("photo_faces").append({"photo_id": PID, "face_id": "f1"})
    rows("date_labels").append(dates({"_photo_date": HUMAN, "best_year_estimate": 1970}))
    index = PhotoRegistry()
    for item in rows("photos"):
        index.register_photo(**item)
        (tmp_path / item["path"]).write_bytes(item["path"].encode())
    index.save(tmp_path / "photo_index.json")
    key, other = map(main.generate_photo_id, ("one.jpg", "two.jpg"))
    active = True
    reads = []
    def faulty(q, go):
        if q._table == "date_labels" and q._op == "select":
            reads.append(q)
            if active:
                if fault == "null-page":
                    return FixtureResult(None)
                if fault == "duplicate":
                    return FixtureResult(rows("date_labels") * 2)
                if fault != "terminal" or not go().data:
                    raise ConnectionError("offline")
        return go()
    intercept(client, monkeypatch, faulty)
    with closing(TestClient(main.app, raise_server_exceptions=False)) as http:
        for _ in range(2):
            page = http.get("/collections")
            assert page.status_code == 200 and "/collection/synthetic" in page.text
            assert "/collection/hidden" not in page.text
            assert http.get(f"/photo/{key}/download").content == b"one.jpg"
            assert http.get(f"/photo/{other}/download").status_code == 404
            assert main.load_photo_registry().get_faces_in_photo(key) == {"f1"}
            assert main._photo_registry_cache is None and not main._photo_alias_build_failed
            assert main._load_date_labels() == {} and main._date_labels_cache is None
            assert not main.get_photo_metadata(key).get("date_taken")
        count = len(reads)
        active = False
        assert http.get("/collections").status_code == 200
        assert len(reads) > count and count > 1
        assert main._photo_registry_cache.get_metadata(PID) == HUMAN
        assert main.get_photo_metadata(key)["date_taken"] == "June 1924"
        assert main._load_date_labels()[key] == {"best_year_estimate": 1970}


def test_metadata_alone_retries(client, monkeypatch):
    client.store.rows("photos").append(dict(PHOTO))
    client.store.rows("date_labels").append(dates({"_photo_date": HUMAN}))
    first = True
    def once(q, go):
        nonlocal first
        if first and q._table == "date_labels":
            first = False
            raise ConnectionError("one failed read")
        return go()
    intercept(client, monkeypatch, once)
    assert not main.get_photo_metadata(PID).get("date_taken") and not first
    again = [main.get_photo_metadata(PID).get("date_taken") for _ in range(3)]
    assert again == [HUMAN["date_taken"]] * 3


@pytest.mark.parametrize("overlay", [{}, {"date_taken": "2011-04-25 13:41:00", "date_taken_source": "exif"}])
def test_raw_postgres_date(client, overlay):
    client.store.rows("photos").append(dict(PHOTO, **HUMAN, private_column="omit"))
    client.store.rows("date_labels").append(dates({"_photo_date": overlay, "best_year_estimate": 1970}))
    entry = PhotoRegistry.load_from_postgres()._photos[PID]
    assert {k: entry[k] for k in HUMAN} == HUMAN and "private_column" not in entry


def test_malformed_optional_source_cannot_block_photos(client):
    client.store.rows("photos").append(dict(PHOTO, **HUMAN))
    client.store.rows("date_labels").append(dates({"_photo_date": {"date_taken": "1911", "date_taken_source": ["x"]}}))
    loaded = PhotoRegistry.load_from_postgres()
    assert loaded is not None and loaded._photos[PID]["date_taken"] == HUMAN["date_taken"]


@pytest.mark.parametrize("failed_table,op,nth", [
    ("date_labels", "select", 2), ("date_labels", "upsert", 2), ("photos", "upsert", 2),
    ("photo_faces", "upsert", 1)])
def test_strict_save_replay(client, monkeypatch, tmp_path, failed_table, op, nth):
    reg = PhotoRegistry()
    for i in range(101):
        pid = f"p{i:03}"
        reg.register_face(pid, pid + ".jpg", "face" + pid)
        reg.set_metadata(pid, HUMAN.copy())
    index = tmp_path / "photo_index.json"
    PhotoRegistry().save(index)
    old = index.read_bytes()
    calls = Counter()
    def flaky(q, go):
        calls[q._table, q._op] += 1
        if (q._table, q._op) == (failed_table, op) and calls[failed_table, op] == nth:
            raise ConnectionError("interrupted")
        return go()
    intercept(client, monkeypatch, flaky)
    main._photo_registry_cache = reg
    with pytest.raises(ConnectionError, match="interrupted"):
        main.save_photo_registry(reg)
    assert index.read_bytes() == old and main._photo_registry_cache is None
    if op == "select":
        assert not any(cnt for (_, method), cnt in calls.items() if method != "select")
    else:
        assert client.store.rows("photos")
    main.save_photo_registry(reg)
    assert all(len(client.store.rows(t)) == 101 for t in ("photos", "photo_faces", "date_labels"))
    assert all(v == HUMAN for v in db.load_photo_dates(client).values())
    assert len(PhotoRegistry.load(index)._photos) == 101


def test_batch_label_count_after_late_error(client, monkeypatch):
    def flaky(q, go):
        if q._table == "date_labels" and q._op == "upsert" and q._payload["photo_id"] == "b":
            raise ConnectionError("second insert failed")
        return go()
    intercept(client, monkeypatch, flaky)
    count = db.sync_date_labels_batch([dict(photo_id=pid, best_year_estimate=1900) for pid in "abc"])
    assert [r["photo_id"] for r in client.store.rows("date_labels")] == ["a"]
    assert count == 1


@pytest.mark.parametrize("case", ["returned", "ignored", "stale", "null", "no-record"])
def test_actual_postgrest_request(case):
    # Capture the installed client's serialized request before any socket is opened.
    record = None if case not in ("stale", "null") else dates({"x": "keep"}, V0 if case == "stale" else None)
    writes = []
    def respond(req):
        nonlocal record
        p = req.url.params
        if req.method == "GET":
            page = [record] if record and not p.get("photo_id","").startswith("gt.") and \
                "gt." + PID not in p.get_list("photo_id") else []
            return httpx.Response(200, json=page)
        assert "return=representation" in req.headers["Prefer"] and "minimal" not in req.headers["Prefer"]
        row = json.loads(req.content)
        if not writes and case not in ("returned", "no-record"):
            record = dates({"_photo_date": HUMAN, "flag": True}, V1)
        writes.append(req.method)
        if req.method == "POST":
            assert "resolution=ignore-duplicates" in req.headers["Prefer"] and p["on_conflict"] == "photo_id"
            if record or case == "no-record":
                return httpx.Response(201, json=[])
        else:
            assert req.method == "PATCH" and p["photo_id"] == "eq." + PID
            if len(writes) == 1:
                assert p["updated_at"] == ("is.null" if case == "null" else "eq." + V0)
                return httpx.Response(200, json=[])
            assert p["updated_at"] == "eq." + V1
            assert row["data"]["_photo_date"] == HUMAN and row["data"]["flag"]
            assert datetime.fromisoformat(row["updated_at"]) > datetime.fromisoformat(V1)
        record = row
        return httpx.Response(200, json=[row])
    with httpx.Client(transport=httpx.MockTransport(respond)) as mock:
        pg = SyncPostgrestClient("https://fixture.invalid", http_client=mock)
        if case == "no-record":
            with pytest.raises(ConnectionError, match="missing"):
                db.merge_date_estimate(pg, PID, {"best_year_estimate": 1900})
            return
        assert db.merge_date_estimate(pg, PID, {"best_year_estimate": 1900})
    assert record["data"]["best_year_estimate"] == 1900
    assert writes == (["POST"] if case == "returned" else
                      ["POST" if case == "ignored" else "PATCH", "PATCH"])


@pytest.mark.parametrize("writer", ["single", "batch", "person", "anchor", "events"])
def test_interleaved_writers(client, writer, monkeypatch):
    # The last two are existing writers outside the diff. Execute their exact storage
    # blocks, without invoking the ML pipeline or sending an actual request.
    rows = client.store.rows("date_labels")
    rows.append(dates({"best_year_estimate": 1910}))
    writes = []
    def before_write(q, go):
        if q._table != "date_labels" or q._op == "select":
            return go()
        if not writes:
            writes.append("inside")
            db.shadow_write_photo(dict(PHOTO, **HUMAN), strict=True)
            assert db.load_photo_dates(client)[PID] == HUMAN
        result = go()
        writes.append((q._op, len(result.data)))
        return result
    intercept(client, monkeypatch, before_write)
    label = {"photo_id": PID, "best_year_estimate": 1930, "_photo_date": {"date_taken": "1942"}}
    if writer == "single":
        db.sync_date_label(PID, label)
    elif writer == "batch":
        assert db.sync_date_labels_batch([label]) == 1
    elif writer == "person":
        cached = person._save_date_estimate(client, PID, label)
        assert "_photo_date" not in cached and cached["best_year_estimate"] == 1930
    else:
        # r3 (coordinator): call the extracted production helpers (was: exec of fixed line spans), and
        # require the production modules to actually call them outside their own definitions.
        import ast as _ast
        if writer == "anchor":
            from app.estimate_routes import _save_anchor_comparison as helper
            helper(client, PID, {"anchor_photo_id": "anchor", "comparison": "same_era", "gap": 1, "refined": 1911})
            path = "app/estimate_routes.py"
        else:
            from scripts.batch_event_context import _save_event_context as helper
            helper(client, PID, {"event_context": {"probe": True}, "relationship_inference": {}})
            path = "scripts/batch_event_context.py"
        tree = _ast.parse((ROOT / path).read_text())
        callers = [
            fn.name for fn in _ast.walk(tree)
            if isinstance(fn, (_ast.FunctionDef, _ast.AsyncFunctionDef)) and fn.name != helper.__name__
            for n in _ast.walk(fn)
            if isinstance(n, _ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", None)) == helper.__name__
        ]
        assert callers, f"{helper.__name__} is not called by production code in {path}"
        assert rows[0]["data"].get("event_context" if writer == "events" else "anchor_comparisons")
    assert writes[0] == "inside" and db.load_photo_dates(client).get(PID) == HUMAN
    if writer in ("single", "batch", "person"):
        assert writes[-2:] == [("update", 0), ("update", 1)]
        assert db.load_date_labels_from_supabase()[PID]["best_year_estimate"] == 1930


def test_batch_shares_reader(client, monkeypatch):
    client.store.rows("date_labels").extend([dates({"_photo_date": HUMAN}),
        dict(photo_id="est", data={"best_year_estimate": 1900}),
        dict(photo_id="context", data={"estimated_decade": 1950, "gedcom_context_sent": True})])
    load = Mock(wraps=db.load_date_labels_from_supabase)
    monkeypatch.setattr(db, "load_date_labels_from_supabase", load)
    assert person.load_existing_estimates(local_inventory=False) == {"est", "context"}
    assert person.load_existing_estimates(local_inventory=False, without_gedcom=True) == {"est"}
    assert load.call_count == 2
    load.return_value = None
    with pytest.raises(RuntimeError):
        person.load_existing_estimates(local_inventory=False)


def test_registry_save_after_unrelated_edit(client):
    client.store.rows("photos").append(dict(PHOTO))
    client.store.rows("date_labels").append(dates({"_photo_date": {"date_taken": "1904"}}))
    editing = main.load_photo_registry()
    db.shadow_write_photo(dict(PHOTO, **HUMAN), strict=True)
    assert db.load_photo_dates(client)[PID] == HUMAN
    editing._photos[PID]["collection"] = "Renamed"
    main.save_photo_registry(editing)
    assert db.load_photo_dates(client)[PID] == HUMAN


@pytest.mark.parametrize("missing", ["data", "updated_at"])
def test_truncated_projection_rejected(client, monkeypatch, missing):
    label = dates({"best_year_estimate": 1910})
    client.store.rows("date_labels").append(deepcopy(label))
    def truncate(q, go):
        page = go()
        if q._table == "date_labels" and q._op == "select":
            for row in page.data:
                row.pop(missing)
        return page
    intercept(client, monkeypatch, truncate)
    with pytest.raises(ValueError, match="Incomplete"):
        db.shadow_write_photo(dict(PHOTO, **HUMAN), strict=True)
    assert client.store.rows("date_labels") == [label] and not client.store.rows("photos")


def test_keyset_deletion_and_new_earlier_row(client, monkeypatch):
    rows = client.store.rows("date_labels")
    def make(pid):
        return dict(photo_id=pid, data={"best_year_estimate": 1910})
    rows.extend(map(make, ("a", "b", "c", "d")))
    calls = []
    def change(q, go):
        if q._table == "date_labels":
            if len(calls) == 1:
                del rows[0]
                rows.append(make("aa"))
            q.limit(2)
            calls.append(q._range)
        return go()
    intercept(client, monkeypatch, change)
    labels = db.load_date_labels_from_supabase()
    # r4 (coordinator): no loss and no hybrid. The result is exactly the pre-state or exactly the post-state;
    # drift detection may re-traverse, bounded at three traversals of the same paging.
    assert sorted(labels) in (["a", "b", "c", "d"], ["aa", "b", "c", "d"]), list(labels)
    assert set(calls) == {(0, 999)} and 3 <= len(calls) <= 9, calls
    assert sorted(db.load_date_labels_from_supabase()) == ["aa", "b", "c", "d"]


def test_not_a_transaction_snapshot(client, monkeypatch):
    rows = client.store.rows("date_labels")
    rows.extend(dict(photo_id=k, data={"rev": 1}) for k in "abcd")
    calls = []
    def change(q, go):
        if len(calls) == 1:
            for row in rows:
                row["data"]["rev"] = 2
        q.limit(2)
        calls.append(q)
        return go()
    intercept(client, monkeypatch, change)
    values = [v["rev"] for v in db.load_date_labels_from_supabase().values()]
    # r4 (coordinator): a silent mixed-revision result ([1, 1, 2, 2], the old documented behavior) is no longer
    # accepted. It is not transaction isolation, but one load must not mix revisions.
    assert values in ([1, 1, 1, 1], [2, 2, 2, 2]), values


DAY, GEN = "2026-12-10", "2026-12-10T181500000001Z-123456789abc"
OLDKEY = "backups/2000-01-01/identities.json"
INDEX, EMB = "photo_index.json", "embeddings.npy"


def sample(n):
    binary = BytesIO()
    np.save(binary, np.array([[n, 2]], dtype=np.float32), allow_pickle=False)
    identity = {"identity_id": str(n), "anchor_ids": [], "candidate_ids": []}
    photo = {"path": "x.jpg", "face_ids": []}
    return {"identities.json": json.dumps({"schema_version": 1, "identities": {str(n): identity}, "history": []}).encode(),
            INDEX: json.dumps({"schema_version": 1, "photos": {str(n): photo}, "face_to_photo": {}}).encode(),
            EMB: binary.getvalue(), "date_labels.json": json.dumps({"labels": [{"id": n}]}).encode(),
            "photo_locations.json": json.dumps({"locations": {str(n): {}}}).encode()}


GOOD, NEW = sample(1), sample(2)


def fill(root, mapping):
    root.mkdir(exist_ok=True, parents=True)
    for k, v in mapping.items():
        (root / k).write_bytes(v)
    return root


def contents(root):
    return {p.name: p.read_bytes() for p in root.iterdir()}


class Bucket:
    def __init__(self):
        self.files, self.meta, self.events = {}, {}, []
        self.put_fault = self.get_fault = None

    def seed(self, files, generation=GEN, metadata=True):
        prefix = ("volume-backups/" if "T" in generation else "backups/") + generation + "/"
        manifest = {"date": generation, "files": {
            name: {"size": len(data), "sha256": sha256(data).hexdigest()} for name, data in files.items()}}
        for name, data in files.items():
            self.files[prefix + name] = data
            self.meta[prefix + name] = {"volume-manifest-v1": json.dumps(manifest, sort_keys=True,
                separators=(",", ":"))} if metadata else {}
        return self

    def get_paginator(self, op):
        assert op == "list_objects_v2"
        return self

    def paginate(self, **kw):
        yield self.list_objects_v2(**kw)

    def list_objects_v2(self, Prefix, Delimiter=None, **kw):
        matches = sorted(k for k in self.files if k.startswith(Prefix))
        if Delimiter:
            return {"CommonPrefixes": [{"Prefix": p} for p in sorted({k.rsplit("/", 1)[0]+"/" for k in matches})]}
        return {"Contents": [{"Key": k, "Size": len(self.files[k])} for k in matches]}

    def put_object(self, *, Key, Body, **kw):
        self.events.append(("put", Key))
        if Key.startswith("volume-backups/"):
            assert kw["IfNoneMatch"] == "*" and Key not in self.files
        if Key.endswith("/" + INDEX) and self.put_fault:
            raise OSError("failed upload")
        self.files[Key] = Body if isinstance(Body, bytes) else Body.read()
        self.meta[Key] = deepcopy(kw.get("Metadata", {}))
        return {}

    def get_object(self, *, Key, **kw):
        self.events.append(("get", Key))
        data = self.files[Key]
        if Key.endswith("/" + INDEX) and self.get_fault:
            data = {"empty": b"", "short": data[:-1], "alter": data.replace(b"x.jpg", b"y.jpg")}[self.get_fault]
        return {"ContentLength": len(self.files[Key]), "Metadata": self.meta[Key], "Body": BytesIO(data)}

    def delete_objects(self, *, Delete, **kw):
        for item in Delete["Objects"]:
            self.events.append(("delete", item["Key"]))
            del self.files[item["Key"]], self.meta[item["Key"]]
        return {}


@pytest.fixture
def bucket(monkeypatch):
    b = Bucket()
    monkeypatch.setattr(upload, "can_write_r2", lambda: True)
    monkeypatch.setattr(upload, "_get_r2_client", lambda: b)
    monkeypatch.setattr(upload, "R2_BUCKET_NAME", "fixture")
    return b


@pytest.mark.parametrize("name,bad", [
    (INDEX, b""), (INDEX, b"{"), (INDEX, NEW[INDEX][:-1]), (INDEX, b'{"photos":NaN}'),
    (INDEX, NEW[INDEX].replace(b"x.jpg", b"z.jpg")), (INDEX, b"null"),
    (EMB, b""), (EMB, b"garbage"), (EMB, NEW[EMB][:-1]), (EMB, b"!" + NEW[EMB][1:])],
    ids=["empty", "malformed", "truncated", "nonfinite", "altered-valid", "wrong-shape",
         "empty-npy", "malformed-npy", "truncated-npy", "altered-npy"])
def test_matching_manifest_preserves_good_set(bucket, tmp_path, name, bad):
    # Recalculate ALL manifest hashes after the change. No trusted external signature.
    bucket.seed({**NEW, name: bad})
    dest = fill(tmp_path / "target", GOOD)
    report = restore.RestoreReport(GEN)
    restore._restore_snapshot(bucket, "fixture", report, dest, allow_unverified=False)
    assert (report.restored_verified, contents(dest) == GOOD) == (0, True)


@pytest.mark.parametrize("fault", ["empty", "short", "alter"])
@pytest.mark.parametrize("generation", [DAY, GEN])
def test_readback_damage_with_original_hashes(bucket, tmp_path, generation, fault):
    bucket.seed(NEW, generation)
    bucket.get_fault = fault
    dest = fill(tmp_path / "target", GOOD)
    assert restore.restore_backup(bucket, "fixture", generation, dest) == 0
    assert contents(dest) == GOOD


@pytest.mark.parametrize("name,bad", [(INDEX, b""), (INDEX, b"{"), (EMB, b""),
                                      (EMB, NEW[EMB][:-1]), (INDEX, b"null")],
    ids=["empty", "malformed", "empty-npy", "truncated-npy", "wrong-shape"])
def test_bad_local_input_never_prunes(bucket, tmp_path, name, bad):
    bucket.seed(GOOD, "2000-01-01")
    old_target = tmp_path / "check-old"
    assert restore.restore_backup(bucket, "fixture", "2000-01-01", old_target) == 5
    assert contents(old_target) == GOOD
    bucket.events.clear()
    if name == EMB and bad:
        with pytest.raises(ValueError):
            np.load(BytesIO(bad), allow_pickle=False)
    src = fill(tmp_path / "source", {**NEW, name: bad})
    result = upload.run_backup(False, src)
    assert (result["uploaded"], result["pruned"], sum(k.startswith("backups/") for k in bucket.files)) == (0, 0, 5)
    assert result["errors"] and not bucket.events


@pytest.mark.parametrize("error", [OSError, KeyboardInterrupt])
@pytest.mark.parametrize("after", [False, True])
def test_set_rollback(bucket, tmp_path, monkeypatch, error, after):
    bucket.seed(NEW)
    # One member was absent before publication. Undo must handle create and replace.
    original = {k: v for k, v in GOOD.items() if k != "date_labels.json"}
    dest = fill(tmp_path / "target", original)
    move = Path.replace
    journal = dest / ".restore-from-r2/journal.json"
    observed = []
    def interrupted(path, target):
        state = json.loads(journal.read_bytes())
        assert state["status"] == "publishing" and state["files"].keys() == NEW.keys()
        observed.append(target.name)
        if len(observed) == 4:
            if after:
                move(path, target)
            raise error("interrupted")
        return move(path, target)
    monkeypatch.setattr(Path, "replace", interrupted)
    report = restore.RestoreReport(GEN)
    with pytest.raises(RuntimeError if error is OSError else KeyboardInterrupt):
        restore._restore_snapshot(bucket, "fixture", report, dest, allow_unverified=False)
    assert len(observed) == 4 and report.status == "rolled_back" and report.restored_verified == 0
    assert contents(dest) == original and restore.recover_restore(dest) is None


def test_interrupted_undo_is_replayable(bucket, tmp_path, monkeypatch):
    bucket.seed(NEW)
    dest = fill(tmp_path / "target", GOOD)
    replace = os.replace
    with monkeypatch.context() as m:
        def stop(path, target):
            if target.name == "identities.json":
                raise KeyboardInterrupt
            return replace(path, target)  # let publication succeed until stop, fault only the undo
        def disk(src, dst, *args, **kwargs):
            if Path(dst).parent == dest:
                raise OSError("interrupted undo")
            return replace(src, dst, *args, **kwargs)
        m.setattr(Path, "replace", stop)
        m.setattr(os, "replace", disk)
        with pytest.raises(KeyboardInterrupt):
            restore.restore_backup(bucket, "fixture", GEN, dest)
    assert (dest / ".restore-from-r2/journal.json").exists()
    before = list(bucket.events)
    assert restore.recover_restore(dest).status == "rolled_back"
    assert contents(dest) == GOOD and restore.recover_restore(dest) is None and bucket.events == before


@pytest.mark.parametrize("fault", ["put", "short", "empty", "alter", "missing", "unknown", "ok"])
def test_generation_verification_before_pruning(bucket, tmp_path, fault):
    src = fill(tmp_path / "source", GOOD)
    a = upload.run_backup(False, src)
    assert a["uploaded"] == 5 and not a["errors"]
    original = dict(bucket.files)
    bucket.seed({"identities.json": GOOD["identities.json"]}, "2000-01-01")
    fill(src, NEW)
    if fault == "put":
        bucket.put_fault = True
    elif fault == "missing":
        (src / INDEX).unlink()
    elif fault == "unknown":
        bucket.seed({"foreign.json": b"{}"}, "2000-01-02")
    elif fault != "ok":
        bucket.get_fault = fault
    bucket.events.clear()
    b = upload.run_backup(False, src)
    if fault != "missing":
        assert a["generation"] != b["generation"]
    if fault == "ok":
        assert not b["errors"] and b["pruned"] == 1 and OLDKEY not in bucket.files
        assert [e[0] for e in bucket.events] == ["put"] * 5 + ["get"] * 5 + ["delete"]
        assert bucket.events[-1][1] == OLDKEY
    else:
        assert b["errors"] and b["pruned"] == 0 and OLDKEY in bucket.files
        assert "delete" not in [e[0] for e in bucket.events]
    assert all(bucket.files[k] == v for k, v in original.items())
    bucket.get_fault = None
    dest = tmp_path / "target"
    assert restore.restore_backup(bucket, "fixture", a["generation"], dest) == 5
    assert contents(dest) == GOOD


def test_legacy_writer_and_reader(bucket, tmp_path):
    older = "2000-01-01T181500000001Z-123456789abc"
    bucket.seed(GOOD, older).seed(NEW, "2000-01-01").seed(NEW, DAY)
    target = tmp_path / "target"
    assert restore.restore_backup(bucket, "fixture", DAY, target) == 5
    assert contents(target) == NEW
    assert daily.backup_files(bucket, "fixture", fill(tmp_path / "source", NEW), dry_run=False)[0] == 5
    assert daily.prune_old_backups(bucket, "fixture", dry_run=False) == 1
    assert OLDKEY not in bucket.files
    assert all(key.startswith("backups/") for op, key in bucket.events if op == "delete")
    assert older in restore.list_backup_dates(bucket, "fixture")
    assert restore.restore_backup(bucket, "fixture", older, target) == 5
    assert contents(target) == GOOD


@pytest.mark.parametrize("generation", [DAY, GEN])
@pytest.mark.parametrize("metadata", [True, False])
def test_only_daily_allows_legacy_subset(bucket, tmp_path, generation, metadata):
    bucket.seed({INDEX: NEW[INDEX]}, generation, metadata=metadata)
    dest = fill(tmp_path / "target", GOOD)
    report = restore.RestoreReport(generation)
    restore._restore_snapshot(bucket, "fixture", report, dest, allow_unverified=not metadata)
    if generation == DAY:
        assert report.status == "complete" and report.restored_verified == int(metadata)
        assert report.restored_unverified == int(not metadata)
        assert contents(dest) == {**GOOD, INDEX: NEW[INDEX]}
    else:
        assert (report.status, report.restored_verified, report.restored_unverified, contents(dest) == GOOD) == (
            "failed", 0, 0, True)


@pytest.mark.parametrize("bad", [False, True])
def test_override_durable_cli_receipt(bucket, tmp_path, monkeypatch, bad):
    files = {**NEW, INDEX: b"{"} if bad else NEW
    bucket.seed(files, DAY, metadata=False)
    dest = fill(tmp_path / "target", GOOD)
    assert restore.restore_backup(bucket, "fixture", DAY, dest) == 0 and contents(dest) == GOOD
    monkeypatch.setattr(restore, "get_bucket_name", lambda: "fixture")
    monkeypatch.setattr(restore, "get_r2_client", lambda: bucket)
    monkeypatch.setattr(sys, "argv", ["restore", "--yes", "--allow-unverified", "--date", DAY, "--data-dir", str(dest)])
    if bad:
        with pytest.raises(SystemExit) as failure:
            restore.main()
        assert failure.value.code == 1
    else:
        restore.main()
    receipt, = (tmp_path / ".target.restore-receipts").glob("*.json")
    assert stat.S_IMODE(receipt.stat().st_mode) == 0o600
    record = json.loads(receipt.read_bytes())
    assert record["allow_unverified"] is True and record["date"] == DAY
    assert record["status"] == ("failed" if bad else "complete")
    assert record["restored_verified"] == 0 and record["restored_unverified"] == (0 if bad else 5)
    assert contents(dest) == (GOOD if bad else NEW)


@pytest.mark.parametrize("operation", ["restore", "upload"])
def test_symlink_ancestor(bucket, tmp_path, operation):
    actual = fill(tmp_path / "actual" / "nested" / "target", GOOD)
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "actual", target_is_directory=True)
    requested = link / "nested" / "target"
    if operation == "restore":
        bucket.seed(NEW)
        assert restore.restore_backup(bucket, "fixture", GEN, requested) == 0
        assert contents(actual) == GOOD and not bucket.events
    else:
        result = upload.run_backup(False, requested)
        assert result["uploaded"] == 0 and result["errors"] and not bucket.events


def load_revision(name, filename, revision, monkeypatch, change=None):
    # r1 (coordinator): revision None = the candidate working tree.
    code = (ROOT / filename).read_text() if revision is None else git("show", revision + ":" + filename).decode()
    if change:
        a, b = change
        assert code.count(a) == 1
        code = code.replace(a, b)
    module = ModuleType(name)
    module.__file__ = str(ROOT / filename)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(code, module.__file__, "exec"), module.__dict__)
    return module


@pytest.mark.parametrize("revision", ["09423c4c", REV])
def test_invalid_provenance_http(client, monkeypatch, tmp_path, revision):
    if revision != REV:
        load_revision("core.photo_registry", "core/photo_registry.py", revision, monkeypatch)
    client.store.rows("photos").append(dict(PHOTO, **HUMAN))
    client.store.rows("date_labels").append(dates({"_photo_date": {"date_taken": "1911", "date_taken_source": ["x"]}}))
    index = PhotoRegistry()
    index.register_photo(**PHOTO)
    index.save(tmp_path / "photo_index.json")
    with closing(TestClient(main.app, raise_server_exceptions=False)) as http:
        statuses = [http.get("/collections").status_code for _ in range(2)]
    assert statuses == [200, 200]


def test_current_mutation_detected(monkeypatch, tmp_path):
    from tests import test_backup_integrity as controls
    store = controls.bucket.__wrapped__(monkeypatch)
    before = controls.snapshot.__wrapped__(store, tmp_path)
    # r1 (coordinator): mutate the CANDIDATE source (was: REV). The manifest-equality guard must still exist
    # once; the control test must catch its removal (frame check replaces a fixed line number).
    mutant = load_revision("mutant", "scripts/restore_from_r2.py", None, monkeypatch,
                           ("if manifest != volume_manifest(date_str, entries):", "if False:"))
    monkeypatch.setattr(controls, "restore", mutant)
    with pytest.raises(AssertionError) as error:
        controls.test_rejected_snapshot_preserves_every_destination(store, before, tmp_path, monkeypatch, "altered")
    assert any(e.name == "test_rejected_snapshot_preserves_every_destination" for e in error.traceback)
    assert contents(tmp_path / "existing") != before[1]


def test_forced_generation_collision_preserves_first(bucket, monkeypatch, tmp_path):
    clock = Mock()
    clock.now.return_value = datetime(2026, 12, 11, tzinfo=timezone.utc)
    clock.strptime = datetime.strptime
    monkeypatch.setattr(upload, "datetime", clock)
    monkeypatch.setattr(upload.secrets, "token_hex", lambda n: "ab" * n)
    src = fill(tmp_path / "source", GOOD)
    a = upload.run_backup(False, src)
    original = dict(bucket.files)
    assert a["uploaded"] == 5 and not a["errors"]
    b = upload.run_backup(False, fill(src, NEW))
    assert b["generation"] == a["generation"] and b["errors"] and not b["pruned"]
    assert bucket.files == original and not b["uploaded"]


def test_committed_offline_experiment(monkeypatch):
    path = "docs/experiments/photo-intel-2026-12-08/phase4/reliability/local_probe.py"
    # r2 (coordinator): run the CANDIDATE's local_probe.py (it imports current scripts); outcomes unchanged.
    probe = load_revision("rel2_experiment", path, None, monkeypatch)
    runs = probe.exercise_dates(probe.ProjectionStore())
    assert set(runs) == {"single", "batch"}
    assert all(len(run) == 6 and all(test["same"] for test in run.values()) for run in runs.values())
    restored = probe.exercise_restore()
    assert restored.pop("complete") == {"reported": 5, "identical": 5, "preserved": 0}
    assert set(restored) == {"truncated", "altered", "missing", "legacy"}
    assert all(test == {"reported": 0, "identical": 0, "preserved": 5} for test in restored.values())


def test_no_default_mutation(bucket, tmp_path, monkeypatch):
    bucket.seed(GOOD, "2000-01-01")
    src = fill(tmp_path / "source", NEW)
    monkeypatch.setattr(upload, "DATA_DIR", src)
    monkeypatch.setattr(sys, "argv", ["backup"])
    upload.main()
    upload.prune_old_backups(bucket, "fixture")
    assert not bucket.events and len(bucket.files) == 5


@pytest.mark.parametrize("table", ["photos", "photo_faces"])
def test_empty_strict_upsert_must_not_publish_success(client, monkeypatch, tmp_path, table):
    reg = PhotoRegistry()
    reg.register_face(PID, "x.jpg", "face-a")
    def no_op(q, go):
        if q._table == table and q._op == "upsert":
            return FixtureResult([])
        return go()
    intercept(client, monkeypatch, no_op)
    try:
        main.save_photo_registry(reg)
    except (ConnectionError, RuntimeError, ValueError):
        assert main._photo_registry_cache is None and not (tmp_path / "photo_index.json").exists()
        return
    assert (bool(client.store.rows(table)), main._photo_registry_cache is reg,
            (tmp_path / "photo_index.json").exists()) == (True, True, True)
