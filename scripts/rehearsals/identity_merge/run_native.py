"""Regression for the merge RPC on a fresh loopback cluster. Run with python -m scripts.rehearsals.identity_merge.run_native --postgres /path/to/postgres/install."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import secrets
import subprocess
import tempfile
import threading
import time
from uuid import uuid4

import psycopg2
from psycopg2.extras import Json
from psycopg2.sql import Identifier, SQL

from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState
from scripts.rehearsals.archive_publication.run_native import HOST, database_ready, ports, ready, service


SQL_FILE = Path(__file__).resolve().parents[3] / "supabase/migrations/20261202141403_atomic_identity_merge_receipts.sql"
FIELDS = ("name", "state", "anchor_ids", "candidate_ids", "negative_ids", "version_id", "merged_into")
SCHEMA = """
CREATE ROLE anon;
CREATE ROLE authenticated;
CREATE ROLE service_role BYPASSRLS;
CREATE TABLE public.identities(identity_id uuid PRIMARY KEY, name text NOT NULL, state text NOT NULL,
    anchor_ids jsonb, candidate_ids jsonb, negative_ids jsonb, version_id integer, merged_into uuid,
    updated_at timestamptz, metadata jsonb DEFAULT '{"preserved":true}', display_name text DEFAULT 'catalog');
CREATE TABLE public.audit_log(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, action text, target_id text,
    target_type text, actor text, data jsonb, created_at timestamptz DEFAULT now());
GRANT SELECT, INSERT, UPDATE ON public.identities TO service_role;
GRANT SELECT, INSERT ON public.audit_log TO service_role;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO service_role;
"""
FAULTS = """
CREATE FUNCTION fail_fixture_write() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('fixture.skip',true) = TG_TABLE_NAME AND
     (TG_TABLE_NAME <> 'identities' OR to_jsonb(NEW)->>'identity_id' = current_setting('fixture.target',true))
  THEN RETURN NULL; END IF;
  IF current_setting('fixture.skip',true) = 'source_audit' AND TG_TABLE_NAME = 'audit_log'
     AND to_jsonb(NEW)->>'action' IN ('merge_source','undo_merge_source')
  THEN RETURN NULL; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER skip_write BEFORE UPDATE ON public.identities FOR EACH ROW EXECUTE FUNCTION fail_fixture_write();
CREATE TRIGGER skip_write BEFORE INSERT OR UPDATE ON rhodesli_private.identity_merge_receipts
    FOR EACH ROW EXECUTE FUNCTION fail_fixture_write();
CREATE TRIGGER skip_write BEFORE INSERT ON public.audit_log FOR EACH ROW EXECUTE FUNCTION fail_fixture_write();
"""


def scalar(conn, query, args=None):
    with conn.cursor() as cursor:
        cursor.execute(query, args)
        return cursor.fetchone()[0] if cursor.description else None


def invoke(conn, request):
    args = tuple(Json(v) if isinstance(v, dict) else v for v in request)
    return scalar(conn, "SELECT public.apply_identity_merge(%s,%s,%s,%s,%s,%s,%s,%s)", args)


def expect_error(code, fn, *args):
    try:
        fn(*args)
    except psycopg2.Error as exc:
        assert exc.pgcode == code, (exc.pgcode, exc.pgerror)
    else:
        raise AssertionError(f"Expected SQLSTATE {code}")


def active(conn, target):
    return scalar(conn, "SELECT public.active_identity_merge_receipts(%s)", (target,))


def snapshot(registry, source, target, after):
    def row(key):
        record = registry.get_identity(key)
        result = {field: deepcopy(record.get(field)) for field in FIELDS}
        if after:
            result["updated_at"] = record["updated_at"]
        return result

    return {"source": row(source), "target": row(target)}


def operation(registry, source, target, action):
    before = snapshot(registry, source, target, False)
    if action == "merge":
        result = registry.merge_identities(source, target, "fixture", PhotoRegistry(), auto_correct_direction=False)
        receipt = registry.get_identity(target)["merge_history"][-1]
    else:
        receipt = registry.get_identity(target)["merge_history"][-1]
        before["review_event_ids"] = sorted(e["event_id"] for e in registry._reviews_after_merge(target, receipt))
        result = registry.undo_merge(target, "fixture", receipt["merge_event_id"])
    assert result["success"], result
    return [
        action,
        receipt["merge_event_id"],
        source,
        target,
        before,
        snapshot(registry, source, target, True),
        deepcopy(receipt),
        deepcopy(registry._history[-1]),
    ]


def row_state(conn):
    return scalar(
        conn,
        """SELECT jsonb_build_array(
        (SELECT jsonb_agg(to_jsonb(i) ORDER BY identity_id) FROM public.identities i),
        (SELECT jsonb_agg(to_jsonb(r) ORDER BY ordinal) FROM rhodesli_private.identity_merge_receipts r),
        (SELECT jsonb_agg(to_jsonb(a) ORDER BY id) FROM public.audit_log a))""",
    )


def fixture(conn):
    registry = IdentityRegistry(sync_history=False)
    source = registry.create_identity(
        [{"face_id": "printed-a", "pinned": True}], "fixture", name="Source", state=IdentityState.CONFIRMED
    )
    target = registry.create_identity(
        ["printed-b"],
        "fixture",
        name="Target",
        candidate_ids=[{"face_id": "printed-a", "note": "prior candidate"}, "printed-c"],
    )
    extra = registry.create_identity(["printed-d"], "fixture", name="Other")
    registry._identities[source]["negative_ids"] = ["identity:excluded"]
    for key in (source, target, extra):
        record = registry.get_identity(key)
        scalar(
            conn,
            """INSERT INTO identities(identity_id,name,state,anchor_ids,candidate_ids,negative_ids,
            version_id,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                key,
                record["name"],
                record["state"],
                Json(record["anchor_ids"]),
                Json(record["candidate_ids"]),
                Json(record["negative_ids"]),
                record["version_id"],
                record["updated_at"],
            ),
        )
    scalar(conn, "UPDATE identities SET anchor_ids=to_jsonb(anchor_ids::text) WHERE identity_id=%s", (source,))
    scalar(conn, "UPDATE identities SET candidate_ids=to_jsonb(candidate_ids::text) WHERE identity_id=%s", (target,))
    return registry, source, target, extra


def exercise(connect):
    with closing(connect()) as admin, closing(connect()) as writer:
        scalar(admin, SCHEMA)
        scalar(admin, SQL_FILE.read_text())
        scalar(admin, FAULTS)
        reg, source, target, extra = fixture(admin)
        first = operation(reg, source, target, "merge")
        assert len(first[6]["promoted_candidates"]) == 1
        for role in ("anon", "authenticated"):
            with closing(connect()) as denied:
                scalar(denied, SQL("SET ROLE {}").format(Identifier(role)))
                expect_error("42501", active, denied, target)
                expect_error("42501", invoke, denied, first)
                expect_error("42501", scalar, denied, "SELECT receipt FROM rhodesli_private.identity_merge_receipts")
        scalar(writer, "SET ROLE service_role")
        initial = row_state(admin)
        scalar(writer, "SELECT set_config('fixture.target', %s, false)", (target,))
        for table in ("identities", "identity_merge_receipts", "audit_log", "source_audit"):
            scalar(writer, "SELECT set_config('fixture.skip', %s, false)", (table,))
            expect_error("PT409", invoke, writer, first)
            assert row_state(admin) == initial
        scalar(writer, "RESET fixture.skip")
        scalar(admin, "UPDATE identities SET anchor_ids=to_jsonb(%s::text) WHERE identity_id=%s", ("damaged", source))
        expect_error("22P02", invoke, writer, first)
        scalar(
            admin,
            "UPDATE identities SET anchor_ids=%s WHERE identity_id=%s",
            (Json(next(r["anchor_ids"] for r in initial[0] if r["identity_id"] == source)), source),
        )
        stale = deepcopy(first)
        stale[4]["target"]["candidate_ids"].reverse()
        expect_error("PT409", invoke, writer, stale)
        missing = deepcopy(first)
        missing[3] = missing[7]["identity_id"] = str(uuid4())
        expect_error("PT409", invoke, writer, missing)
        bad_receipt = deepcopy(first)
        bad_receipt[6]["source_snapshot"]["anchor_ids"] = []
        expect_error("22023", invoke, writer, bad_receipt)
        for path in ("faces_added", "promoted_candidates"):
            bad_delta = deepcopy(first)
            if path == "faces_added":
                bad_delta[6][path]["anchors"] = []
            else:
                bad_delta[6][path][0]["index"] = 99
            expect_error("22023", invoke, writer, bad_delta)
        scalar(admin, "ALTER TABLE audit_log RENAME COLUMN target_type TO legacy_entity_type")
        expect_error("42703", invoke, writer, first)
        scalar(admin, "ALTER TABLE audit_log RENAME COLUMN legacy_entity_type TO target_type")
        assert row_state(admin) == initial

        workers_ready = threading.Barrier(2)

        def concurrent_request():
            with closing(connect()) as db:
                scalar(db, "SET ROLE service_role")
                workers_ready.wait(timeout=8)
                return invoke(db, first)["status"]

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(lambda _: concurrent_request(), range(2))) == ["already_applied", "applied"]
        assert active(writer, target) == [first[6]]
        assert scalar(writer, "SELECT data FROM audit_log WHERE action='merge'") == first[7]
        first_source_event = scalar(writer, "SELECT data FROM audit_log WHERE action='merge_source'")
        assert first_source_event["identity_id"] == source and first_source_event["event_id"] != first[7]["event_id"]

        second = operation(reg, extra, target, "merge")
        assert invoke(writer, second)["status"] == "applied"
        assert active(writer, target) == [first[6], second[6]]
        expect_error("PT409", invoke, writer, first)
        undo_second = operation(reg, extra, target, "undo")
        old = deepcopy(undo_second)
        old[1], old[2], old[6] = first[1], source, first[6]
        old[4]["source"], old[5]["source"] = deepcopy(first[5]["source"]), deepcopy(first[5]["source"])
        old[5]["source"].update(version_id=old[4]["source"]["version_id"] + 1, merged_into=None)
        old[7]["metadata"].update(merge_event_id=first[1], restored_source_id=source)
        expect_error("PT409", invoke, writer, old)
        assert invoke(writer, undo_second)["status"] == "applied"
        undo_first = operation(reg, source, target, "undo")
        assert len(undo_first[4]["review_event_ids"]) == 2

        before_undo = row_state(admin)
        # A valid later source edit makes a source-version or face backup unsafe to restore.
        with closing(connect()) as edited:
            edited.autocommit = False
            scalar(edited, "SET LOCAL ROLE service_role")
            prior = undo_first[4]["source"]["version_id"]
            send_bases(edited, {source: prior})
            scalar(edited, "UPDATE identities SET version_id=version_id+1, name='new' WHERE identity_id=%s", (source,))
            changed_source = deepcopy(undo_first)
            for state in (changed_source[4], changed_source[5]):
                state["source"].update(version_id=state["source"]["version_id"] + 1, name="new")
            expect_error("PT409", invoke, edited, changed_source)
            edited.rollback()
        unseen = deepcopy(undo_first)
        unseen[4]["review_event_ids"] = []
        expect_error("PT409", invoke, writer, unseen)
        # Versions advanced but the merge was recorded by the legacy writer without a protected receipt.
        scalar(
            admin,
            """UPDATE audit_log SET data=jsonb_set(data,'{metadata,merge_event_id}',to_jsonb(%s::text))
            WHERE data->>'event_id'=%s""",
            (str(uuid4()), second[7]["event_id"]),
        )
        expect_error("PT409", invoke, writer, undo_first)
        scalar(
            admin, "UPDATE audit_log SET data=%s WHERE data->>'event_id'=%s", (Json(second[7]), second[7]["event_id"])
        )
        scalar(admin, "UPDATE audit_log SET target_type='other' WHERE data->>'event_id'=%s", (second[7]["event_id"],))
        expect_error("PT409", invoke, writer, undo_first)
        scalar(
            admin,
            "UPDATE audit_log SET target_type='identity_event' WHERE data->>'event_id'=%s",
            (second[7]["event_id"],),
        )

        for table in ("identities", "identity_merge_receipts", "audit_log", "source_audit"):
            scalar(writer, "SELECT set_config('fixture.skip', %s, false)", (table,))
            expect_error("PT409", invoke, writer, undo_first)
            assert row_state(admin) == before_undo
        scalar(writer, "RESET fixture.skip")
        with closing(connect()) as fresh:
            scalar(fresh, "SET ROLE service_role")
            assert active(fresh, target) == [first[6]]
            assert invoke(fresh, undo_first)["status"] == "applied"
            assert invoke(fresh, undo_first)["status"] == "already_applied"
            expect_error("PT409", invoke, fresh, first)
            assert not active(fresh, target)
            assert scalar(fresh, "SELECT count(*) FROM audit_log") == 8

        final = row_state(admin)
        for original, restored in zip(initial[0], final[0]):
            mutable = {"version_id", "updated_at"}
            assert {k: v for k, v in original.items() if k not in mutable} == {
                k: v for k, v in restored.items() if k not in mutable
            }
        assert all(r["receipt"] is None and r["undo_digest"] for r in final[1])
        # A real serialization failure is database-generated and remains retryable.
        with closing(connect()) as serial:
            serial.set_session(isolation_level="SERIALIZABLE", autocommit=False)
            scalar(serial, "SET LOCAL ROLE service_role")
            scalar(serial, "SELECT display_name FROM identities WHERE identity_id=%s", (target,))
            scalar(writer, "UPDATE identities SET display_name='later title' WHERE identity_id=%s", (target,))
            expect_error(
                "40001",
                scalar,
                serial,
                "UPDATE identities SET display_name='serial title' WHERE identity_id=%s",
                (target,),
            )
            serial.rollback()
        nested_survivor(connect, admin, writer)
        ordinary_rename_races(connect, admin)
        print(scalar(admin, "SELECT version()").split(" on ")[0])
        print(
            "PASS role restrictions, structured promotions, stale pair/content, legacy schema/history, ordered undo, "
            "concurrent retry, restart, atomic write faults, nested survivor restoration and competing ordinary upserts"
        )


def send_bases(conn, versions):
    # PostgREST exposes lower-cased request headers as a JSON object of strings.
    scalar(
        conn,
        "SELECT set_config('request.headers',%s,false)",
        (json.dumps({"x-rhodesli-expected-versions": json.dumps(versions)}),),
    )


def nested_survivor(connect, admin, writer):
    reg, first, middle, last = fixture(admin)
    for source, target, action in (
        (first, middle, "merge"),
        (middle, last, "merge"),
        (middle, last, "undo"),
        (first, middle, "undo"),
    ):
        # As in a fresh application instance, recover all audit events before each mutation.
        with closing(connect()) as fresh:
            scalar(fresh, "SET ROLE service_role")
            reg._history = scalar(fresh, "SELECT jsonb_agg(data ORDER BY id) FROM audit_log") or []
            if action == "undo":
                reg._identities[target]["merge_history"] = active(fresh, target)
            req = operation(reg, source, target, action)
        if target == middle and action == "undo":
            assert len(req[4]["review_event_ids"]) == 2
        outcome = invoke(writer, req)
        source_event = outcome["source_history_event"]
        assert source_event["action"] == ("merge_source" if action == "merge" else "undo_merge_source")
        assert source_event["previous_version_id"] == req[4]["source"]["version_id"]
        assert source_event["face_ids"] == [] and source_event["metadata"]["target_identity_id"] == target
        assert invoke(writer, req) == {**outcome, "status": "already_applied"}
    assert not active(writer, middle) and not active(writer, last)


def ordinary_rename_races(connect, admin):
    def rename(db, identity, previous, advance=1):
        version = previous["version_id"]
        scalar(
            db,
            """INSERT INTO identities(name,state,anchor_ids,candidate_ids,negative_ids,merged_into,version_id,identity_id)
            VALUES ('normal rename',%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (identity_id) DO UPDATE SET name=excluded.name,state=excluded.state,
                anchor_ids=excluded.anchor_ids,candidate_ids=excluded.candidate_ids,negative_ids=excluded.negative_ids,
                merged_into=excluded.merged_into,version_id=excluded.version_id""",
            (
                previous["state"],
                Json(previous["anchor_ids"]),
                Json(previous["candidate_ids"]),
                Json(previous["negative_ids"]),
                previous["merged_into"],
                version + advance,
                identity,
            ),
        )

    for merge_first in (False, True):
        reg, source, target, _ = fixture(admin)
        req = operation(reg, source, target, "merge")
        with closing(connect()) as winner, closing(connect()) as waiter, ThreadPoolExecutor(1) as pool:
            scalar(winner, "SET ROLE service_role")
            scalar(waiter, "SET ROLE service_role")
            pid = scalar(waiter, "SELECT pg_backend_pid()")
            winner.autocommit = False
            bases = {target: req[4]["target"]["version_id"], source: req[4]["source"]["version_id"]}
            for conn in (winner, waiter):
                send_bases(conn, bases)
            if merge_first:
                assert invoke(winner, req)["status"] == "applied"
                result = pool.submit(rename, waiter, target, req[4]["target"], 2)
            else:
                rename(winner, target, req[4]["target"])
                result = pool.submit(invoke, waiter, req)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    if scalar(admin, "SELECT wait_event_type='Lock' FROM pg_stat_activity WHERE pid=%s", (pid,)):
                        break
                    time.sleep(0.02)
                else:
                    raise AssertionError("Second writer did not reach the row lock")
            finally:
                # Always release the lock before the worker pool waits for completion.
                winner.commit()
            expect_error("PT409", result.result)
            if merge_first:
                expect_error("PT409", rename, waiter, source, req[4]["source"])
                assert active(waiter, target) == [req[6]]
                after = req[5]["target"]
                send_bases(waiter, {target: after["version_id"]})
                rename(waiter, target, after, 2)
                assert (
                    scalar(waiter, "SELECT version_id FROM identities WHERE identity_id=%s", (target,))
                    == after["version_id"] + 2
                )
                scalar(waiter, "RESET request.headers")
                expect_error(
                    "PT409", scalar, waiter, "UPDATE identities SET name='unversioned' WHERE identity_id=%s", (target,)
                )
                scalar(waiter, "UPDATE identities SET display_name='descriptive field' WHERE identity_id=%s", (target,))
            else:
                assert not active(waiter, target)
                assert scalar(waiter, "SELECT name FROM identities WHERE identity_id=%s", (target,)) == "normal rename"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--postgres", type=Path, required=True, help="PostgreSQL installation with bin/initdb and bin/postgres"
    )
    binary = parser.parse_args().postgres.resolve() / "bin"
    with tempfile.TemporaryDirectory(prefix="rhodesli-identity-merge-") as temporary:
        root = Path(temporary)
        password = secrets.token_hex(24)
        pwfile = root / "init-password"
        pwfile.write_text(password + "\n")
        pwfile.chmod(0o600)
        env = {"HOME": temporary, "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
        subprocess.run(
            [
                binary / "initdb",
                "-D",
                root / "db",
                "-U",
                "postgres",
                "--locale=C",
                "-E",
                "UTF8",
                "--auth=scram-sha-256",
                f"--pwfile={pwfile}",
            ],
            cwd=root,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        pwfile.unlink()
        (port,) = ports(1)
        with service(
            [binary / "postgres", "-D", root / "db", "-h", HOST, "-p", str(port), "-k", ""], root, env, "postgres"
        ) as pg:
            ready(lambda: database_ready(port, password), pg, psycopg2.OperationalError, "PostgreSQL")

            def connect():
                conn = psycopg2.connect(
                    host=HOST,
                    port=port,
                    dbname="postgres",
                    user="postgres",
                    password=password,
                    sslmode="disable",
                    connect_timeout=3,
                )
                conn.autocommit = True
                return conn

            exercise(connect)


if __name__ == "__main__":
    main()
