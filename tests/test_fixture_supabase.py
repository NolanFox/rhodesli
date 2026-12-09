"""Credential-free local fixture database (photo-intel phase 2)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.fixture_supabase import FixtureClient, FixtureConfigError, fixture_client_from_env


@pytest.fixture
def db(tmp_path):
    (tmp_path / "photos.json").write_text(json.dumps([
        {"photo_id": "a", "collection": "X", "width": 10},
        {"photo_id": "b", "collection": "Y", "width": 20},
        {"photo_id": "c", "collection": "X", "width": 30},
    ]))
    (tmp_path / "communities.json").write_text(json.dumps([{"id": "1", "slug": "rhodes"}, {"id": "2", "slug": "fox-family"}]))
    return FixtureClient(tmp_path)


def test_select_filters_projection_order_range_and_count(db):
    r = db.table("photos").select("photo_id", count="exact").eq("collection", "X").order("width", desc=True).execute()
    assert [x["photo_id"] for x in r.data] == ["c", "a"] and r.count == 2
    assert set(r.data[0]) == {"photo_id"}  # projection like PostgREST
    page = db.table("photos").select("*").range(1, 1).execute()
    assert [x["photo_id"] for x in page.data] == ["b"]
    assert db.table("photos").select("*").in_("photo_id", ["a", "b"]).neq("photo_id", "a").execute().data[0]["photo_id"] == "b"
    assert db.table("missing_table").select("*").execute().data == []


def test_writes_stay_in_memory(db, tmp_path):
    db.table("photos").upsert({"photo_id": "a", "width": 99}).execute()
    db.table("photos").insert({"photo_id": "d"}).execute()
    db.table("photos").delete().eq("photo_id", "b").execute()
    assert {x["photo_id"]: x.get("width") for x in db.table("photos").select("*").execute().data} == {"a": 99, "c": 30, "d": None}
    on_disk = json.loads((tmp_path / "photos.json").read_text())
    assert len(on_disk) == 3 and on_disk[0]["width"] == 10  # fixture files never change


def test_refuses_alongside_real_database(monkeypatch, tmp_path):
    monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path))
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    with pytest.raises(FixtureConfigError):
        fixture_client_from_env()
    monkeypatch.delenv("SUPABASE_URL")
    assert fixture_client_from_env() is not None
    monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path / "nope"))
    with pytest.raises(FixtureConfigError):
        fixture_client_from_env()


def test_builder_assigns_both_communities(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "photo_index.json").write_text(json.dumps({"schema_version": 1, "photos": {
        "p1": {"path": "a.jpg", "face_ids": ["f1"], "collection": "Fox Test Collection"},
        "p2": {"path": "b.jpg", "face_ids": ["f2"], "collection": "Vida Capeluto NYC Collection"},
    }, "face_to_photo": {}}))
    (data / "identities.json").write_text(json.dumps({"identities": {
        "i1": {"identity_id": "i1", "name": "A", "state": "CONFIRMED", "anchor_ids": ["f1"], "candidate_ids": [], "negative_ids": []},
        "i2": {"identity_id": "i2", "name": "B", "state": "CONFIRMED", "anchor_ids": ["f2"], "candidate_ids": [], "negative_ids": []},
    }}))
    out = tmp_path / "fixture"
    script = Path(__file__).resolve().parent.parent / "scripts" / "build_local_fixture.py"
    res = subprocess.run([sys.executable, str(script), "--data", str(data), "--out", str(out), "--fox-collections", "Fox Test Collection"], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    client = FixtureClient(out)
    fox = client.table("communities").select("id").eq("slug", "fox-family").execute().data[0]["id"]
    fox_photos = {r["photo_id"] for r in client.table("photo_communities").select("photo_id").eq("community_id", fox).execute().data}
    assert fox_photos == {"p1"}
    ids = client.table("identity_communities").select("identity_id").eq("community_id", fox).execute().data
    assert [r["identity_id"] for r in ids] == ["i1"]
    # refuses to write inside the snapshot
    bad = subprocess.run([sys.executable, str(script), "--data", str(data), "--out", str(data / "x"), "--fox-collections", "X"], capture_output=True, text=True)
    assert bad.returncode == 2


def test_refuses_on_railway(monkeypatch, tmp_path):
    monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    with pytest.raises(FixtureConfigError):
        fixture_client_from_env()


def test_neq_excludes_null_and_like_is_case_sensitive(tmp_path):
    (tmp_path / "t.json").write_text(json.dumps([{"id": 1, "s": "Abc"}, {"id": 2, "s": None}, {"id": 3, "s": "abc"}]))
    c = FixtureClient(tmp_path)
    assert [r["id"] for r in c.table("t").select("*").neq("s", "Abc").execute().data] == [3]
    assert [r["id"] for r in c.table("t").select("*").like("s", "%Ab%").execute().data] == [1]
    assert [r["id"] for r in c.table("t").select("*").ilike("s", "%ab%").execute().data] == [1, 3]


def test_builder_refuses_canonical_and_non_empty_outputs(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "photo_index.json").write_text(json.dumps({"schema_version": 1, "photos": {}, "face_to_photo": {}}))
    (data / "identities.json").write_text(json.dumps({"identities": {}}))
    script = Path(__file__).resolve().parent.parent / "scripts" / "build_local_fixture.py"
    canon = tmp_path / "other_snapshot"
    canon.mkdir()
    (canon / "identities.json").write_text("{}")
    r = subprocess.run([sys.executable, str(script), "--data", str(data), "--out", str(canon), "--fox-collections", "X"], capture_output=True, text=True)
    assert r.returncode == 2 and (canon / "identities.json").read_text() == "{}"
    used = tmp_path / "used"
    used.mkdir()
    (used / "photos.json").write_text("[]")
    assert subprocess.run([sys.executable, str(script), "--data", str(data), "--out", str(used), "--fox-collections", "X"], capture_output=True).returncode == 2
    assert subprocess.run([sys.executable, str(script), "--data", str(data), "--out", str(used), "--fox-collections", "X", "--overwrite"], capture_output=True).returncode == 0


def test_builder_can_rebuild_its_own_output_with_overwrite(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "photo_index.json").write_text(json.dumps({"schema_version": 1, "photos": {}, "face_to_photo": {}}))
    (data / "identities.json").write_text(json.dumps({"identities": {}}))
    script = Path(__file__).resolve().parent.parent / "scripts" / "build_local_fixture.py"
    out = tmp_path / "fx"
    args = [sys.executable, str(script), "--data", str(data), "--out", str(out), "--fox-collections", "X"]
    assert subprocess.run(args, capture_output=True).returncode == 0
    assert subprocess.run(args, capture_output=True).returncode == 2  # non-empty without --overwrite
    assert subprocess.run(args + ["--overwrite"], capture_output=True).returncode == 0
