import hashlib
import json
import os
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import pytest
import requests

from scripts import quarantine_staging as custody
from scripts.staging_source_snapshot import _checksums, read_local_copy


@contextmanager
def staging_server(root, listing, calls, change=None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers.get("Authorization") == "Bearer synthetic-only"
            calls.append(self.path)
            if self.path == "/api/sync/staged":
                content = json.dumps(listing).encode()
            else:
                key = unquote(self.path.removeprefix("/api/sync/staged/download/"))
                content = (root / key).read_bytes()
                if change and key == change:
                    content = b"x" * len(content)
            self.send_response(200)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1",0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def source(tmp):
    root = tmp / "stage"
    for job in ("abcdef01","abcdef02"):
        batch = root / job
        batch.mkdir(parents=True)
        (batch / "original scan.jpg").write_bytes(b"synthetic same bytes" * 4000)
        sidecar = {"job_id":job, "uploaded_at":"2026-01-01", "files":["original scan.jpg"]}
        (batch / "_metadata.json").write_text(json.dumps(sidecar))
    snapshot = _checksums(read_local_copy(root))
    rows = [{k:v for k,v in row.items() if k!="sha256"} for row in snapshot["files"]]
    for row in rows:
        row["filename"] = Path(row["path"]).name
    listing = {"files":rows,"total_files":len(rows),"total_size_bytes":sum(r["size_bytes"] for r in rows)}
    pin = hashlib.sha256(json.dumps(snapshot,sort_keys=True).encode()).hexdigest()
    return root, snapshot, listing, pin


def test_source_stream_resume_restore_and_withheld_duplicates(tmp_path):
    tmp = tmp_path.resolve()
    root, snapshot, listing, pin = source(tmp)
    with pytest.raises(ValueError,match="ceiling"):
        read_local_copy(root,max_bytes=10)
    calls = []
    with staging_server(root,listing,calls) as base, requests.Session() as http:
        http.headers.update(Authorization="Bearer synthetic-only")
        dst = tmp/"custody"
        cap = listing["total_size_bytes"]
        done = custody.capture(dst,listing,snapshot,pin,cap,base=base,session=http)
        assert done["summary"]["duplicates"]["duplicate_complete_batch_media_multisets"] == 1
        assert done["publication"] == "withheld"
        assert len([c for c in calls if "/download/" in c])==4
        assert custody.capture(dst,listing,snapshot,pin,cap,base=base,session=http) == done
        assert len([c for c in calls if "/download/" in c])==4
        assert json.loads((dst/"custody-review.json").read_text())["jobs"]["abcdef01"]["publication"]=="withheld"
        receipt = custody.restore(dst,tmp/"restored",snapshot,pin)
        assert receipt["matches_operator_supplied_snapshot"]
        assert _checksums(read_local_copy(tmp/"restored"/"originals"))==snapshot
        assert not (dst/"originals"/"abcdef01"/"original scan.jpg").stat().st_mode & 0o077
    assert _checksums(read_local_copy(root)) == snapshot


def test_changed_bytes_bounded_retry_drift_and_origin(tmp_path):
    tmp = tmp_path.resolve()
    root, snapshot, listing, pin = source(tmp)
    calls=[]
    with staging_server(root,listing,calls,change="abcdef01/original scan.jpg") as base, requests.Session() as http:
        http.headers.update(Authorization="Bearer synthetic-only")
        dst=tmp/"copy"
        cap=listing["total_size_bytes"]
        with pytest.raises(ValueError,match="checksum"):
            custody.capture(dst,listing,snapshot,pin,cap,base=base,session=http)
        record=json.loads((dst/"transfer.json").read_text())
        assert record["reserved_bytes"]>=80000 and not (dst/"verified.json").exists()
        assert not (dst/"originals"/"abcdef01"/"original scan.jpg").exists()
        with pytest.raises(ValueError,match="authorization"):
            changed=dict(listing,files=[dict(r,uploaded_at="changed") for r in listing["files"]])
            custody.capture(dst,changed,snapshot,pin,cap,base=base,session=http)
        with pytest.raises(ValueError,match="canonical"):
            custody.capture(tmp/"elsewhere",listing,snapshot,pin,cap,base="https://example.invalid",session=http)


def test_source_reference_pin_and_plan_have_no_network(tmp_path):
    tmp=tmp_path.resolve()
    _,snapshot,listing,_=source(tmp)
    ref=tmp/"reference.json"
    ref.write_text(json.dumps(snapshot))
    assert custody.source_reference(ref,hashlib.sha256(ref.read_bytes()).hexdigest())==snapshot
    with pytest.raises(ValueError,match="digest"):
        custody.source_reference(ref,"0"*64)
    assert custody.plan(listing)["backup_and_separate_restore_bytes"]==2*listing["total_size_bytes"]


def test_hosted_legacy_queue_stays_held(client, auth_enabled, admin_user, monkeypatch, tmp_path):
    from app import main, sync_routes
    from app.archive_access import LEGACY_CUSTODY_MESSAGE
    from unittest.mock import Mock

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.setenv("R2_PUBLIC_URL", "https://fixture-storage.example")
    monkeypatch.setattr(main, "data_path", tmp_path)
    job = "abcdef01"
    row = {"job_id":job, "source":"Compare Upload", "compare_mode":True,
           "status":"pending", "files":["withheld.jpg"], "file_count":1, "submitted_at":"2026-12-01"}
    monkeypatch.setattr(main, "_load_pending_uploads", lambda **kw: {"uploads":{job:row.copy()}})
    save = Mock(side_effect=AssertionError("a held job was modified"))
    monkeypatch.setattr(main, "_save_pending_uploads", save)
    for action in ["approve","reject","mark-processed"]:
        assert client.post(f"/admin/pending/{job}/{action}").status_code==409
    assert "0 uploads" in client.post("/admin/pending/batch-approve",data={"job_ids":job}).text
    monkeypatch.setattr(sync_routes, "_check_sync_token", lambda request: None)
    assert client.post("/api/sync/staged/mark-processed",json={"all":True}).status_code==409
    result=client.get("/admin/pending")
    assert result.status_code==200 and LEGACY_CUSTODY_MESSAGE in result.text
    assert f"batch-checkbox-{job}" not in result.text
    assert f"uploads/pending/{job}" not in result.text
    assert "/raw_photos/withheld.jpg" not in result.text
    save.assert_not_called()


@pytest.mark.parametrize("damage", ["same_size_mutation", "missing_file"])
def test_restore_refuses_damaged_copy_and_preserves_source(tmp_path, damage):
    tmp = tmp_path.resolve()
    root, snapshot, listing, pin = source(tmp)
    copy = tmp / "custody"
    with staging_server(root, listing, []) as base, requests.Session() as http:
        http.headers.update(Authorization="Bearer synthetic-only")
        custody.capture(copy, listing, snapshot, pin, listing["total_size_bytes"], base=base, session=http)
    victim = copy / "originals" / "abcdef01" / "original scan.jpg"
    if damage == "same_size_mutation":
        victim.write_bytes(b"X" * victim.stat().st_size)
    else:
        victim.unlink()
    with pytest.raises(ValueError, match="Custody changed before restore"):
        custody.restore(copy, tmp / "restore", snapshot, pin)
    assert not (tmp / "restore").exists()
    assert _checksums(read_local_copy(root)) == snapshot
