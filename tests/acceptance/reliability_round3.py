"""Independent reliability checks. Synthetic transports, isolated temporary roots only.
Copy into tests/test_zz_rel3_probes.py. Failing predicates describe residual risks.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Barrier, BrokenBarrierError, Event, RLock, local
from unittest.mock import patch

import numpy as np
import pytest

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"],
                                  cwd=Path(__file__).resolve().parent, text=True).strip())
sys.path.insert(0, str(ROOT))
from scripts import backup_volume_to_r2 as backup, restore_from_r2 as restore
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, SCHEMA_VERSION

INDEX, IDS = "photo_index.json", "identities.json"
DAY = "2024-04-19"
GEN = DAY + "T140000000000Z-012345abcdef"
META = "volume-manifest-v1"
NOW = datetime(2024, 4, 19, 14, tzinfo=timezone.utc)


def pack(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sample(n, filename=None):
    tag = str(n)
    binary = BytesIO()
    np.save(binary, np.array([[n, 0.5]], dtype=np.float32), allow_pickle=False)
    record = {"path": filename or f"print-{tag}.jpg", "face_ids": [], "collection": "Test"}
    return {
        INDEX: pack(dict(schema_version=1, photos={tag: record}, face_to_photo={})),
        IDS: pack(dict(schema_version=SCHEMA_VERSION, identities={}, history=[], revision=tag)),
        "embeddings.npy": binary.getvalue(),
        "date_labels.json": pack(dict(labels=[dict(photo_id=tag, best_year_estimate=1930)])),
        "photo_locations.json": pack(dict(photos={tag: {}})),
    }


OLD, NEW = sample(1), sample(2)


def canonical(gen, files):
    checks = {k: dict(size=len(v), sha256=sha256(v).hexdigest()) for k, v in files.items()}
    return pack(dict(date=gen, files=checks))


def prefix(gen):
    return ("volume-backups/" if "T" in gen else "backups/") + gen + "/"


def fill(root, files):
    root.mkdir(parents=True, exist_ok=True)
    for k, v in files.items():
        (root / k).write_bytes(v)
    return root


def read(root):
    return {p.name: p.read_bytes() for p in root.iterdir()}


class Store:
    def __init__(self):
        self.objects = {}
        self.lock = RLock()
        self.events = []

    def seed(self, gen, files, *, manifest=True):
        meta = {META: canonical(gen, files).decode()} if manifest else {}
        for k, v in files.items():
            self.objects[prefix(gen) + k] = (v, dict(meta))

    def files(self, gen):
        return {k[len(prefix(gen)):]: v[0] for k, v in self.objects.items() if k.startswith(prefix(gen))}

    def put_object(self, *, Key, Body, Metadata, IfNoneMatch, **kw):
        with self.lock:
            assert IfNoneMatch == "*" and Key not in self.objects
            self.events.append(("put", Key))
            self.objects[Key] = (Body, dict(Metadata))
            return {}

    def get_object(self, *, Key, **kw):
        with self.lock:
            self.events.append(("get", Key))
            data, meta = self.objects[Key]
            return dict(ContentLength=len(data), Body=BytesIO(data), Metadata=dict(meta))

    def get_paginator(self, op):
        assert op == "list_objects_v2"
        return self

    def paginate(self, **kw):
        yield self.list_objects_v2(**kw)

    def list_objects_v2(self, *, Prefix, Delimiter=None, **kw):
        with self.lock:
            keys = sorted(k for k in self.objects if k.startswith(Prefix))
            if Delimiter:
                groups = {Prefix + k[len(Prefix):].split(Delimiter, 1)[0] + Delimiter for k in keys}
                return {"CommonPrefixes": [{"Prefix": g} for g in sorted(groups)]}
            return {"Contents": [{"Key": k, "Size": len(self.objects[k][0])} for k in keys]}

    def delete_objects(self, *, Delete, **kw):
        with self.lock:
            for item in Delete["Objects"]:
                self.events.append(("delete", item["Key"]))
                self.objects.pop(item["Key"], None)
            return {}


@pytest.fixture
def bucket(tmp_path, monkeypatch):
    store = Store()
    monkeypatch.setattr(backup, "can_write_r2", lambda: True)
    monkeypatch.setattr(backup, "_get_r2_client", lambda: store)
    monkeypatch.setattr(backup, "R2_BUCKET_NAME", "test")
    monkeypatch.setattr(backup, "DATA_DIR", fill(tmp_path / "source", NEW))
    monkeypatch.setattr(restore, "get_bucket_name", lambda: "test")
    monkeypatch.setattr(restore, "get_r2_client", lambda: store)
    return store


def cli(module, *args):
    with patch.object(sys, "argv", [module.__file__, *map(str, args)]):
        module.main()


def restore_cli(dest, gen, *args):
    cli(restore, "--date", gen, "--data-dir", dest, "--yes", *args)


def test_cli_receipt_is_exact_and_rejects_consistent_rewrite(bucket, tmp_path, capsys):
    cli(backup)
    assert not bucket.events and "manifest_sha256" not in capsys.readouterr().out
    cli(backup, "--execute")
    lines = capsys.readouterr().out.splitlines()
    receipt = json.loads(lines[-1])
    gen = receipt["generation"]
    trusted = sha256(canonical(gen, NEW)).hexdigest()
    assert receipt == {"generation": gen, "manifest_sha256": trusted}
    dest = tmp_path / "restore"
    restore_cli(dest, gen, "--manifest-sha256", trusted)
    assert read(dest) == NEW
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["restored_verified"] == 5
    bucket.seed(gen, sample(2, "other.jpg"))
    with pytest.raises(SystemExit) as err:
        restore_cli(dest, gen, "--manifest-sha256", trusted)
    assert err.value.code == 1 and read(dest) == NEW


@pytest.mark.parametrize("digest", ["0" * 64, "", None], ids=["wrong", "empty", "missing-argument"])
def test_cli_digest_fail_closed(bucket, tmp_path, capsys, digest):
    bucket.seed(GEN, NEW)
    dest = fill(tmp_path / "dest", OLD)
    with pytest.raises(SystemExit) as err:
        restore_cli(dest, GEN, "--manifest-sha256", *([] if digest is None else [digest]))
    assert read(dest) == OLD
    out = capsys.readouterr()
    if digest is None:
        assert err.value.code == 2 and not bucket.events and "expected one argument" in out.err
    else:
        assert err.value.code == 1 and json.loads(out.out.splitlines()[-1])["restored_verified"] == 0


def test_cli_pin_cannot_downgrade_to_daily_override(bucket, tmp_path):
    bucket.seed(DAY, NEW, manifest=False)
    dest = fill(tmp_path / "dest", OLD)
    with pytest.raises(SystemExit) as err:
        restore_cli(dest, DAY, "--manifest-sha256", sha256(canonical(DAY, NEW)).hexdigest(), "--allow-unverified")
    assert err.value.code == 2 and not bucket.events and read(dest) == OLD


def test_startup_surfaces_verified_manifest_digest(bucket, monkeypatch, capsys):
    from scripts import init_railway_volume as init
    from core import storage
    monkeypatch.setattr(storage, "can_write_r2", lambda: True)
    monkeypatch.setattr(init, "VOLUME_DATA_DIR", backup.DATA_DIR)
    init._run_r2_backup()
    gen, = backup.list_backup_dates(bucket, "test")
    out = capsys.readouterr().out
    assert bucket.files(gen) == NEW and "Backup complete" in out
    assert gen in out and sha256(canonical(gen, NEW)).hexdigest() in out


def test_receipt_survives_retention_only_failure(bucket, capsys):
    bucket.seed("2000-01-01", OLD)
    with patch.object(bucket, "delete_objects", side_effect=OSError("retention failed")):
        with pytest.raises(SystemExit) as err:
            cli(backup, "--execute")
    gen, = [g for g in backup.list_backup_dates(bucket, "test") if "T" in g]
    assert err.value.code == 1 and bucket.files(gen) == NEW
    assert [op for op, _ in bucket.events] == ["put"] * 5 + ["get"] * 5
    assert sha256(canonical(gen, NEW)).hexdigest() in capsys.readouterr().out


@pytest.mark.parametrize("filename", ["סָרִיקָה_Ρόδος_фото📷.jpg", "長" * 65536 + ".jpg"], ids=["unicode", "long"])
def test_photo_name_is_opaque_metadata(bucket, tmp_path, filename):
    files = sample(3, filename)
    src = fill(tmp_path / "π-source", files)
    saved = backup.run_backup(False, src)
    assert not saved["errors"]
    target = tmp_path / "φωτογραφίες"
    assert restore.restore_backup(bucket, "test", saved["generation"], target) == 5
    assert read(target) == files and PhotoRegistry.load(target / INDEX).get_photo_path("3") == filename


@pytest.mark.parametrize("name", ["identitiеs.json", "名" * 65536 + ".json"], ids=["confusable", "long"])
def test_unlisted_names_cannot_choose_destination_or_expire(bucket, tmp_path, name):
    # First input uses a Cyrillic letter. Neither is a local filesystem name.
    bucket.seed("2000-01-01", {**OLD, name: b"{}"})
    result = backup.run_backup(False)
    assert result["errors"] and result["pruned"] == 0 and not any(e == "delete" for e, _ in bucket.events)
    dest = fill(tmp_path / "target", NEW)
    assert restore.restore_backup(bucket, "test", "2000-01-01", dest) == 0 and read(dest) == NEW


def test_four_mib_manifest_is_refused(bucket, tmp_path):
    bucket.seed(GEN, NEW)
    huge = canonical(GEN, NEW).decode() + " " * (4 * 1024 * 1024)
    for _, meta in bucket.objects.values():
        meta[META] = huge
    dest = fill(tmp_path / "dest", OLD)
    assert restore.restore_backup(bucket, "test", GEN, dest) == 0 and read(dest) == OLD


def generation(dt):
    return dt.strftime("%Y-%m-%dT%H%M%S%fZ-") + "123456789abc"


def test_cutoff_and_order_across_roots_with_clock_jump(bucket):
    cutoff = NOW - timedelta(days=7)
    expired = ["2024-04-11", generation(cutoff - timedelta(microseconds=1))]
    keep = ["2024-04-12", generation(cutoff), generation(NOW + timedelta(days=1))]
    for g in reversed(expired + keep):
        bucket.seed(g, OLD)
    bucket.seed(GEN, NEW)
    hashes = json.loads(canonical(GEN, NEW))["files"]

    class Jump(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW + timedelta(days=90)

    with patch.object(backup, "datetime", Jump):
        count = backup.prune_old_backups(bucket, "test", dry_run=False, generation=GEN, entries=hashes)
    deleted = [k.split("/")[1] for op, k in bucket.events if op == "delete"]
    assert count == 2 and deleted == [g for g in expired for _ in OLD]
    assert all(bucket.files(g) == OLD for g in keep) and bucket.files(GEN) == NEW
    assert [op for op, _ in bucket.events] == ["get"] * 5 + ["delete"] * 10


def test_overlapping_identical_clocks_have_independent_snapshots(bucket, tmp_path, monkeypatch):
    both = Barrier(2, timeout=8)
    put = bucket.put_object

    def overlap(**kw):
        both.wait()
        return put(**kw)

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(backup, "datetime", Fixed)
    monkeypatch.setattr(bucket, "put_object", overlap)
    other = fill(tmp_path / "other", OLD)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda d: backup.run_backup(False, d), [other, backup.DATA_DIR]))
    assert len({r["generation"] for r in results}) == 2
    for result, files in zip(results, [OLD, NEW]):
        gen = result["generation"]
        assert not result["errors"] and bucket.files(gen) == files
        assert result["manifest_sha256"] == sha256(canonical(gen, files)).hexdigest()


def test_concurrent_skew_cannot_expire_inflight_success(bucket, tmp_path, monkeypatch):
    """Pause the first LIST response in flight. No actual time passes between writers."""
    state, listed, second_done = local(), Event(), Event()
    listing = bucket.list_objects_v2

    class Skew(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW + timedelta(days=state.days)

    def pause(**kw):
        result = listing(**kw)
        if state.days == 0 and kw.get("Delimiter") and kw["Prefix"] == "volume-backups/":
            listed.set()
            assert second_done.wait(8)
        return result

    def run(offset, src):
        state.days = offset
        return backup.run_backup(False, src)

    monkeypatch.setattr(backup, "datetime", Skew)
    monkeypatch.setattr(bucket, "list_objects_v2", pause)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(run, 0, fill(tmp_path / "first", OLD))
        try:
            assert listed.wait(8)
            second = pool.submit(run, 8, backup.DATA_DIR).result(timeout=8)
        finally:
            second_done.set()
        first = first.result(timeout=8)
    assert not second["errors"] and bucket.files(second["generation"]) == NEW
    assert first["errors"] or bucket.files(first["generation"]) == OLD, (first, second)


def _crash_child(mode, target):
    # Independent processes lose all Python state, bypassing even BaseException handlers.
    store = Store()
    store.seed(GEN, NEW)
    real = os.replace
    moved = 0

    def die(src, dst, *args, **kw):
        nonlocal moved
        result = real(src, dst, *args, **kw)
        if Path(dst).parent == target:
            moved += 1
            if moved == (4 if mode == "publish" else 1):
                os._exit(81 if mode == "publish" else 82)
        return result

    with patch.object(os, "replace", die):
        if mode == "publish":
            restore.restore_backup(store, "test", GEN, target)
        else:
            restore.recover_restore(target)
    raise AssertionError("fault not reached")


def test_two_hard_crashes_offline_rollback(tmp_path):
    original = {k: v for k, v in OLD.items() if k != "date_labels.json"}
    dest = fill(tmp_path / "dest", original)
    journal = dest / ".restore-from-r2" / "journal.json"
    for mode, rc, remaining in [("publish", 81, 4), ("undo", 82, 3)]:
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), mode, str(dest)],
                               cwd=ROOT, timeout=15)
        assert child.returncode == rc
        assert json.loads(journal.read_bytes())["status"] == "publishing"
        assert sum((dest/k).exists() and (dest/k).read_bytes() == v for k, v in NEW.items()) == remaining
    assert restore.recover_restore(dest).status == "rolled_back"
    assert read(dest) == original and restore.recover_restore(dest) is None


if __name__ == "__main__":
    _crash_child(sys.argv[1], Path(sys.argv[2]))


@pytest.mark.parametrize("operation", ["upload", "restore"])
@pytest.mark.parametrize("name,missing", [(INDEX, "path"), (INDEX, "face_ids"),
                                          (INDEX, "face_to_photo"), (IDS, "history")])
def test_current_schema_must_still_open(bucket, tmp_path, operation, name, missing):
    """Only current versioned envelopes here. Use real readers to establish old-good/new-bad."""
    loader = PhotoRegistry.load if name == INDEX else IdentityRegistry.load
    dest = fill(tmp_path / "live", OLD)
    loader(dest / name)
    broken = json.loads(NEW[name])
    del (broken["photos"]["2"] if missing in ("path", "face_ids") else broken)[missing]
    bad = {**NEW, name: pack(broken)}
    src = fill(tmp_path / "invalid", bad)
    with pytest.raises(ValueError, match=missing):
        loader(src / name)
    if operation == "upload":
        bucket.seed("2000-01-01", OLD)
        check = tmp_path / "prior"
        assert restore.restore_backup(bucket, "test", "2000-01-01", check) == 5 and read(check) == OLD
        loader(check / name)
        result = backup.run_backup(False, src)
        assert result["errors"] and result["pruned"] == 0 and bucket.files("2000-01-01") == OLD, result
    else:
        bucket.seed(GEN, bad)
        trusted = sha256(canonical(GEN, bad)).hexdigest()
        count = restore.restore_backup(bucket, "test", GEN, dest, manifest_sha256=trusted)
        if count:
            with pytest.raises(ValueError, match=missing):
                loader(dest / name)
        assert count == 0 and read(dest) == OLD


from app import main, supabase_data as db
from app.fixture_supabase import FixtureClient, FixtureQuery
from core.photo_dates import resolve_photo_date

PID = "inbox_synthetic"
PHOTO = dict(photo_id=PID, path="image.jpg", collection="Synthetic")
HUMAN = dict(date_taken="June 1924", date_taken_source="human")
CLOCK = dict(exif_datetime="2012-01-01 00:00:00", exif_datetime_tag="DateTimeOriginal")
V0 = "2020-01-01T00:00:00+00:00"


@pytest.fixture
def client(tmp_path, monkeypatch):
    c = FixtureClient(tmp_path / "transport")
    monkeypatch.setattr(db, "get_supabase_client", lambda: c)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "load_embeddings_for_photos", lambda: {})
    for flag in ("_photo_cache_needs_dates", "_photo_cache_building", "_photo_alias_build_failed"):
        monkeypatch.setattr(main, flag, False)
    main._invalidate_all_caches()
    yield c
    main._invalidate_all_caches()


def prepare(client, data):
    client.store.rows("photos").append(dict(PHOTO))
    client.store.rows("date_labels").append(dict(photo_id=PID, data=deepcopy(data), updated_at=V0))


def intercept(client, monkeypatch, handler):
    execute = FixtureQuery.execute

    def run(q):
        if q._store is client.store:
            return handler(q, lambda: execute(q))
        return execute(q)

    monkeypatch.setattr(FixtureQuery, "execute", run)


@pytest.mark.parametrize("table", ["photos", "photo_faces", "date_labels"])
def test_keyset_churn(table, client, monkeypatch):
    def row(k):
        if table == "photos":
            return dict(PHOTO, photo_id=k, path=k + ".jpg")
        if table == "photo_faces":
            return dict(photo_id=PID, face_id=k)
        return dict(photo_id=k, data={"key": k}, updated_at=V0)

    def scan():
        if table == "date_labels":
            return list(db.load_date_labels_from_supabase())
        registry = PhotoRegistry.load_from_postgres()
        return list(registry._photos if table == "photos" else registry._face_to_photo)

    if table == "photo_faces":
        client.store.rows("photos").append(dict(PHOTO))
    rows = client.store.rows(table)
    rows.extend(map(row, "bdfhj"))
    pages = []

    def change(q, execute):
        if q._table != table:
            return execute()
        if len(pages) == 1:
            # Both sides of d. Delete a returned and a pending item, insert behind and ahead.
            rows[:] = list(map(row, "cdefj"))
        q.limit(2)
        result = execute()
        pages.append(len(result.data))
        return result

    intercept(client, monkeypatch, change)
    if table != "date_labels":
        assert scan() == list("bdefj") and pages == [2, 2, 1, 0]
        assert scan() == list("cdefj") and pages[4:] == pages[:4]
        return
    # r1 (coordinator): date labels must not return a hybrid that never existed ("bdefj"). The result is exactly the
    # pre-state or the post-state, bounded at three traversals; a later scan of the stable post-state is exact.
    assert scan() in (list("bdfhj"), list("cdefj")) and len(pages) <= 12, pages
    before = len(pages)
    assert scan() == list("cdefj") and len(pages) - before <= 12, pages


def test_prewarm_scan_budget(client, monkeypatch):
    prepare(client, {"_photo_date": HUMAN, "best_year_estimate": 1925})
    client.store.rows("photo_faces")
    rendezvous = Barrier(2, timeout=5)
    seen = local()
    reads = []

    def simultaneous(q, execute):
        if q._table == "photos" and not getattr(seen, "ready", False):
            seen.ready = True
            try:
                rendezvous.wait()
            except BrokenBarrierError:
                pass  # a serialized implementation can also meet the read budget
        if q._table == "date_labels":
            reads.append(q._range)
        return execute()

    intercept(client, monkeypatch, simultaneous)
    with ThreadPoolExecutor(2) as pool:
        tasks = [pool.submit(fn) for fn in (main._build_caches, main._load_date_labels)]
        for task in tasks:
            task.result(timeout=10)
    assert main.get_photo_metadata(PID)["date_taken"] == HUMAN["date_taken"]
    assert main._load_date_labels()[PID]["best_year_estimate"] == 1925
    # One complete label pass and at most one complete capture pass, including terminal reads.
    assert len(reads) <= 4, reads


@pytest.mark.parametrize("field", [*HUMAN, *CLOCK, "date_estimate"])
@pytest.mark.parametrize("value", [None, False, True, 1925, 1925.5, "1925", " ", [], {}, ["1925"], {"year": 1925}],
                         ids=["null", "false", "true", "integer", "float", "string", "blank",
                              "empty-array", "empty-object", "array", "object"])
def test_optional_field_types(client, field, value):
    from core.photo_dates import validated_photo_dates
    incoming = {**HUMAN, **CLOCK, "date_estimate": "1920s", field: value}
    expected = dict(incoming)
    invalid = False
    if value is None and field in ("date_estimate", "date_taken_source", "exif_datetime_tag"):
        expected.pop(field)
    elif not ((isinstance(value, str) and value.strip()) or
              (field in ("date_taken", "date_estimate") and type(value) is int and value == 1925)):
        invalid = True
        group = HUMAN if field in HUMAN else CLOCK if field in CLOCK else {"date_estimate": None}
        for key in group:
            expected.pop(key)
    assert validated_photo_dates(incoming) == (expected, invalid)
    prepare(client, {"_photo_date": incoming})
    current = PhotoRegistry.load_from_postgres()
    assert current.get_metadata(PID) == expected and current.photo_dates_unavailable == invalid


@pytest.mark.parametrize("container", ["data", "_photo_date"])
def test_malformed_optional_container_retries_after_repair(client, container):
    prepare(client, [] if container == "data" else {"_photo_date": []})
    assert main.get_photo_metadata(PID)["collection"] == "Synthetic"
    client.store.rows("date_labels")[0]["data"] = {"_photo_date": HUMAN}
    assert main.get_photo_metadata(PID).get("date_taken") == "June 1924"


@pytest.mark.parametrize("new", [
    {"date_taken": "2001-02-03", "date_taken_source": "human"},
    {"date_taken": "2001-02-03 12:34:56", "date_taken_source": "human"},
    {"exif_datetime": "2012-02-02 12:00:00", "exif_datetime_tag": "DateTimeOriginal"},
], ids=["human-date", "human-datetime", "clock"])
def test_edited_pair_retains_explicit_provenance(client, new):
    prepare(client, {"_photo_date": {**HUMAN, **CLOCK}})
    editing = main.load_photo_registry()
    assert editing.set_metadata(PID, new)
    main.save_photo_registry(editing)
    saved = db.load_photo_dates(client)[PID]
    refreshed = PhotoRegistry.load_from_postgres().get_metadata(PID)
    assert (saved, refreshed, resolve_photo_date(refreshed, None).kind) == (
        {**HUMAN, **CLOCK, **new}, {**HUMAN, **CLOCK, **new}, "documented")


def test_second_metadata_save_of_reused_registry_keeps_newer_capture(client):
    prepare(client, {"_photo_date": {"date_taken": "1910"}})
    reg = main.load_photo_registry()
    assert reg.set_metadata(PID, HUMAN)
    main.save_photo_registry(reg)
    assert db.load_photo_dates(client)[PID] == HUMAN
    later = dict(HUMAN, date_taken="June 1926")
    db.shadow_write_photo({**PHOTO, **later}, strict=True)
    assert db.load_photo_dates(client)[PID] == later
    reg._photos[PID]["collection"] = "Renamed"
    main.save_photo_registry(reg)
    assert db.load_photo_dates(client)[PID] == later


CAPTURE_WRITERS = ("photo", "photos", "registry")
LABEL_WRITERS = ("single", "batch", "person", "estimate")


def write(client, kind):
    from app.estimate_routes import _save_anchor_comparison
    from scripts.batch_event_context import _save_event_context
    from scripts.batch_gemini_for_person import _save_date_estimate

    label = {"photo_id": PID, "best_year_estimate": 1932, "model": "synthetic"}
    item = {**PHOTO, **HUMAN}
    if kind == "single":
        db.sync_date_label(PID, label)
    elif kind == "batch":
        assert db.sync_date_labels_batch([label]) == 1
    elif kind == "person":
        return _save_date_estimate(client, PID, label)
    elif kind == "estimate":
        assert db.merge_date_estimate(client, PID, label)
    elif kind == "anchor":
        assert _save_anchor_comparison(client, PID, {"anchor_photo_id": "other"})
    elif kind == "event":
        _save_event_context(client, PID, {"event_context": {"kind": "outdoor"}})
    elif kind == "photo":
        db.shadow_write_photo(item, strict=True)
    elif kind == "photos":
        assert db.shadow_write_photos_batch([item], strict=True) == 1
    elif kind == "registry":
        registry = main.load_photo_registry()
        assert registry.set_metadata(PID, HUMAN)
        main.save_photo_registry(registry)
    else:
        raise AssertionError(kind)


def race(client, monkeypatch, outer, competitors):
    """Commit a different real writer before each of the outer writer's first two PATCHes."""
    pending, attempts, committed = list(competitors), [], []
    inner = False

    def schedule(q, go):
        nonlocal inner
        if q._table != "date_labels" or q._op == "select":
            return go()
        if not inner and pending:
            inner = True
            try:
                write(client, pending.pop(0))
            finally:
                inner = False
        response = go()
        if not inner:
            attempts.append(len(response.data))
        if response.data:
            committed.append(datetime.fromisoformat(response.data[0]["updated_at"]))
        return response

    intercept(client, monkeypatch, schedule)
    cached = write(client, outer)
    assert not pending and attempts == [0, 0, 1]
    assert len(committed) == 3 and committed[0] < committed[1] < committed[2]
    row, = client.store.rows("date_labels")
    return row["data"], cached


@pytest.mark.parametrize("outer", [*CAPTURE_WRITERS, *LABEL_WRITERS, "anchor", "event"])
def test_three_writers_disjoint_updates(client, monkeypatch, outer):
    prepare(client, {"original": True})
    competitors = (["event", "anchor"] if outer in CAPTURE_WRITERS else
                   ["photo", "event" if outer == "anchor" else "anchor"])
    row, _ = race(client, monkeypatch, outer, competitors)
    assert row["original"] and row["_photo_date"] == HUMAN
    assert row["anchor_comparisons"] == [{"anchor_photo_id": "other"}]
    if outer in LABEL_WRITERS:
        assert row["best_year_estimate"] == 1932
    else:
        assert row["event_context"] == {"kind": "outdoor"}


def test_person_cache_includes_latest_commit(client, monkeypatch):
    prepare(client, {"original": True})
    row, cached = race(client, monkeypatch, "person", ["event", "anchor"])
    assert row["event_context"] and row["anchor_comparisons"]
    assert cached == row


@pytest.mark.parametrize("outer", ["single", "batch"])
def test_new_model_estimate_never_inherits_human_review(client, monkeypatch, outer):
    """Use a model payload like the reanalysis route, with no source supplied."""
    prepare(client, {"best_year_estimate": 1927, "source": "human"})
    row, _ = race(client, monkeypatch, outer, ["photo", "anchor"])
    assert row["_photo_date"] == HUMAN and row["anchor_comparisons"]
    assert row["best_year_estimate"] == 1927 or row.get("source") != "human", row


def test_explicit_date_update_during_three_way_edit_is_not_silently_lost(client, monkeypatch):
    prepare(client, {"_photo_date": dict(HUMAN, date_taken="1900")})
    reg = PhotoRegistry.load_from_postgres()
    assert reg.set_metadata(PID, dict(HUMAN, date_taken="1910"))
    write(client, "photo")
    write(client, "anchor")
    assert db.load_photo_dates(client)[PID] == HUMAN
    try:
        main.save_photo_registry(reg)
    except ConnectionError:
        pass
    row, = client.store.rows("date_labels")
    assert row["data"]["anchor_comparisons"] and row["data"]["_photo_date"] == HUMAN



@pytest.mark.parametrize("value", ["2001-02-03", "2001-02-03 12:34:56"])
def test_admin_http_edit_survives_reload(client, admin_user, auth_enabled, value):
    from contextlib import closing
    from starlette.testclient import TestClient
    prepare(client, {"_photo_date": {**HUMAN, **CLOCK}})
    with closing(TestClient(main.app)) as http:
        result = http.post(f"/api/photo/{PID}/metadata", data={"date_taken": value},
                           headers={"HX-Request": "true"})
    assert result.status_code == 200 and "Photo metadata updated" in result.text
    current = PhotoRegistry.load_from_postgres().get_metadata(PID)
    assert current == {**HUMAN, **CLOCK, "date_taken": value}, current


@pytest.mark.parametrize("name", [INDEX, "embeddings.npy"])
def test_bad_payload_cannot_destroy_history(bucket, tmp_path, name):
    bad = {**NEW, name: b"null" if name == INDEX else NEW[name][:-1]}
    bucket.seed("2000-01-01", OLD)
    dest = tmp_path / "dest"
    assert restore.restore_backup(bucket, "test", "2000-01-01", dest) == 5 and read(dest) == OLD
    result = backup.run_backup(False, fill(tmp_path / "bad", bad))
    bucket.seed(GEN, bad)
    n = restore.restore_backup(bucket, "test", GEN, dest)
    assert (result["pruned"], bucket.files("2000-01-01") == OLD, n, read(dest) == OLD) == (0, True, 0, True)


def test_only_historical_empty_map_accepted_now_rejected(bucket, tmp_path):
    historical = {INDEX: b"{}"}
    bucket.seed(DAY, historical)
    bucket.seed(GEN, {**NEW, **historical})
    dest = fill(tmp_path / "dest", OLD)
    for generation in (DAY, GEN):
        report = restore.RestoreReport(generation)
        restore._restore_snapshot(bucket, "test", report, dest, allow_unverified=False)
        assert report.status == "failed" and report.verification == "none"
        assert report.restored_verified == report.restored_unverified == 0
        assert read(dest) == OLD

