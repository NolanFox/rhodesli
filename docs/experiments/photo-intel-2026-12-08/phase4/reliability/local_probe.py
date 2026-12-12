"""Synthetic durability experiment. No external services, production credentials or archive writes.

Run with PYTHONPATH=. PYTHON_DOTENV_DISABLED=1 python <path>/local_probe.py.
Optional --port uses a disposable loopback Postgres with a synthetic password on stdin.
The adapter persists only the exact app projections in a temporary JSONB table.
"""

import argparse
from contextlib import ExitStack, redirect_stdout
from dataclasses import asdict
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from app import supabase_data as db
from core.photo_dates import device_timestamp, resolve_photo_date
from core.photo_registry import PhotoRegistry
from scripts import backup_volume_to_r2 as backup, restore_from_r2 as restore


class Objects:
    """Local object transport. Never construct a provider client."""

    def __init__(self):
        self.data = {}
        self.metadata = {}

    def put_object(self, Key, Body, **kwargs):
        self.data[Key] = Body
        self.metadata[Key] = kwargs.get("Metadata", {}).copy()

    def get_object(self, Key, **kwargs):
        data = self.data[Key]
        return {"Body": BytesIO(data), "ContentLength": len(data), "Metadata": self.metadata.get(Key, {})}

    def list_objects_v2(self, Prefix, Delimiter=None, **kwargs):
        keys = [k for k in self.data if k.startswith(Prefix)]
        if Delimiter:
            prefixes = sorted({key.rsplit("/", 1)[0] + "/" for key in keys})
            return {"CommonPrefixes": [{"Prefix": prefix} for prefix in prefixes]}
        return {"Contents": [{"Key": k, "Size": len(self.data[k])} for k in keys]}

    def get_paginator(self, method):
        assert method == "list_objects_v2"
        return self

    def paginate(self, Prefix, **kwargs):
        for k, value in self.data.items():
            if k.startswith(Prefix):
                yield {"Contents": [{"Key": k, "Size": len(value)}]}


def exercise_restore():
    store = Objects()
    with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
        root = Path(tmp).resolve()
        import numpy as np

        binary = BytesIO()
        np.save(binary, np.array([[1, 2]], dtype=np.float32), allow_pickle=False)
        files = {
            "identities.json": b'{"schema_version":1,"history":[],"identities":{"fixture":{"identity_id":"fixture","anchor_ids":[],"candidate_ids":[]}}}',
            "photo_index.json": b'{"schema_version":1,"face_to_photo":{},"photos":{"fixture":{"path":"print.jpg","face_ids":[]}}}',
            "embeddings.npy": binary.getvalue(),
            "date_labels.json": b'{"labels":[{"id":"fixture"}]}',
            "photo_locations.json": b'{"locations":{"fixture":{}}}',
        }
        for name in [*backup.BACKUP_FILES, "annotations.json", "proposals.json"]:
            (root / name).write_bytes(files.get(name, b"[]"))
        with (
            patch.object(backup, "can_write_r2", return_value=True),
            patch.object(backup, "_get_r2_client", return_value=store),
        ):
            status = backup.run_backup(False, root)
        assert status["uploaded"] == len(backup.BACKUP_FILES) and not status["errors"]
        key = next(reversed(store.data))
        date = key.split("/")[1]
        outcomes = {}
        for case in ["complete", "truncated", "altered", "missing", "legacy"]:
            sample = Objects()
            sample.data = store.data.copy()
            sample.metadata = store.metadata.copy()
            if case == "truncated":
                sample.data[key] = b"{"
            elif case == "altered":
                sample.data[key] = store.data[key].replace(b"fixture", b"Fixture")
                assert sample.data[key] != store.data[key] and len(sample.data[key]) == len(store.data[key])
            elif case == "missing":
                del sample.data[key]
            elif case == "legacy":
                sample.metadata.clear()
            dest = root / case
            dest.mkdir()
            previous = {name: f"previous {name}".encode() for name in backup.BACKUP_FILES}
            for name, data in previous.items():
                (dest / name).write_bytes(data)
            n = restore.restore_backup(sample, "synthetic", date, dest)
            current = {name: (dest / name).read_bytes() for name in previous}
            outcomes[case] = {
                "reported": n,
                "identical": sum(current[name] == (root / name).read_bytes() for name in previous),
                "preserved": sum(current[name] == previous[name] for name in previous),
            }
            if case == "complete":
                assert n == len(previous) == outcomes[case]["identical"]
            else:
                assert n == 0 and outcomes[case]["preserved"] == len(previous)
            assert not (dest / "annotations.json").exists() and not (dest / "proposals.json").exists()
        return outcomes


class ProjectionStore:
    def __init__(self, pg=None):
        self.pg = pg
        self.rows = {}
        if pg is not None:
            pg.execute("create temp table probe_rows (kind text, id text, doc jsonb, primary key(kind,id))")

    def table(self, table):
        self.name, self.write = table, None
        self.filters = []
        self.ignore = self.amend = False
        return self

    def select(self, fields):
        self.fields = [field.strip() for field in fields.split(",")]
        return self

    def range(self, start, end):
        self.bounds = slice(start, end + 1)
        return self

    def in_(self, column, values):
        self.filters.append(lambda r: r.get(column) in values)
        return self

    def order(self, column):
        assert column == ("face_id" if self.name == "photo_faces" else "photo_id")
        return self

    def gt(self, column, value):
        self.filters.append(lambda r: r[column] > value)
        return self

    def eq(self, column, value):
        return self.in_(column, [value])

    def is_(self, column, value):
        assert value == "null"
        return self.eq(column, None)

    def update(self, row):
        self.amend = True
        return self.upsert(row)

    def upsert(self, row, **kwargs):
        self.ignore = kwargs.get("ignore_duplicates", False)
        self.write = row if isinstance(row, list) else [row]
        return self

    def execute(self):
        if self.pg is not None:
            self.pg.execute("select doc from probe_rows where kind=%s order by id", (self.name,))
            rows = [r[0] for r in self.pg.fetchall()]
        else:
            rows = [json.loads(doc) for (table, _), doc in self.rows.items() if table == self.name]
        matches = [r for r in rows if all(f(r) for f in self.filters)]
        matches.sort(key=lambda row: row["face_id" if self.name == "photo_faces" else "photo_id"])
        if self.write is None:
            return SimpleNamespace(data=[
                r if self.fields == ["*"] else {f: r.get(f) for f in self.fields}
                for r in matches[self.bounds]
            ])
        prior = {r["photo_id"]: r for r in matches}
        if self.amend and not matches:
            return SimpleNamespace(data=[])
        if self.ignore and any(r["photo_id"] in prior for r in self.write):
            return SimpleNamespace(data=[])
        if self.amend:
            self.write = [{**prior[r["photo_id"]], **r} for r in self.write]
        if self.write is not None:
            for row in self.write:
                key = self.name, row["photo_id"]
                if self.pg is not None:
                    self.pg.execute(
                        "insert into probe_rows values (%s,%s,%s::jsonb) "
                        "on conflict (kind,id) do update set doc=excluded.doc",
                        (*key, json.dumps(row)),
                    )
                else:
                    self.rows[key] = json.dumps(row)
            return SimpleNamespace(data=self.write)



SCAN = "2013-11-16 16:40:11"
EST = {"best_year_estimate": 1935, "probable_range": [1930, 1940], "source": "human"}
CASES = {
    "known": ({"date_taken": "2003", "date_taken_source": "human", "exif_datetime": SCAN}, {}),
    "unknown": ({}, {}),
    "estimated": ({}, EST),
    "range": ({"date_taken": "1920-1927", "date_taken_source": "human"}, {}),
    "device": ({"date_taken": SCAN, "date_taken_source": "exif"}, {}),
    "conflict": ({"date_taken": "1952", "date_taken_source": "human"}, EST),
}


def outcome(row, label):
    return dict(asdict(resolve_photo_date(row, label)), timestamp=device_timestamp(row))


def exercise_dates(store):
    rows = [dict(photo_id=k, path=k + ".jpg", **meta) for k, (meta, _) in CASES.items()]
    labels = [dict(photo_id=k, **label) for k, (_, label) in CASES.items() if label]
    with patch.object(db, "get_supabase_client", return_value=store):
        for row in rows:
            db.shadow_write_photo(row, strict=True)
        for label in labels:
            db.sync_date_label(label["photo_id"], label)
        reports = {}
        for mode in ["single", "batch"]:
            if mode == "batch":
                # Start from an independent empty synthetic transport. The single
                # writer must never supply a missing field on behalf of the batch.
                if store.pg is None:
                    store.rows.clear()
                else:
                    store.pg.execute("truncate table pg_temp.probe_rows")
                assert db.shadow_write_photos_batch(rows, strict=True) == len(rows)
                assert db.sync_date_labels_batch(labels) == len(labels)
            photos = PhotoRegistry.load_from_postgres()._photos
            saved = db.load_date_labels_from_supabase()
            reports[mode] = {}
            for k, (meta, label) in CASES.items():
                before = outcome(meta, label)
                after = outcome(photos[k], saved.get(k))
                assert photos[k]["path"] == k + ".jpg"
                reports[mode][k] = {
                    "same": before == after and all(photos[k].get(f) == v for f, v in meta.items()),
                    "before": before,
                    "after": after,
                }
        return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    with ExitStack() as stack:
        pg = None
        if args.port:
            import psycopg2
            from contextlib import closing

            conn = stack.enter_context(
                closing(
                    psycopg2.connect(
                        host="127.0.0.1",
                        hostaddr="127.0.0.1",
                        port=args.port,
                        dbname="postgres",
                        user="postgres",
                        password=sys.stdin.readline().strip(),
                        connect_timeout=4,
                        sslmode="disable",
                    )
                )
            )
            pg = stack.enter_context(conn.cursor())
        print(
            json.dumps(
                {
                    "transport": "temporary postgres jsonb" if pg else "json",
                    "restore": exercise_restore(),
                    "dates": exercise_dates(ProjectionStore(pg)),
                },
                indent=2,
            )
        )
