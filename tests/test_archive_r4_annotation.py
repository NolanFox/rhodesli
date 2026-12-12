"""Synthetic HTTP and adapter regressions. Uses the offline access fixture as test_zz_r3_access."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from app import main, supabase_data
from app.fixture_supabase import FixtureQuery
from tests.test_archive_contributions import story
from tests.test_zz_r3_access import GOOD, PREFIX, w  # noqa: F401


def submit(w, endpoint="submit", fields=None):
    return w.c.post(PREFIX + "/api/annotations/" + endpoint, data=fields or story("b_only"), headers=GOOD)


def rejected(response):
    assert response.status_code in (404, 503)
    assert "pending" not in response.text.lower() and "hx-refresh" not in response.headers


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("kind", ["photo", "identity"])
def test_verified_proposal_keeps_current_backup_and_scoped_history(w, tmp_path, kind, signed):
    w.user = w.viewer if signed else None
    fields = story("b_only")
    if kind == "identity":
        fields.update(target_type="identity", target_id="ident-joint", annotation_type="bio")
    path = tmp_path / "annotations.json"
    earlier = {"schema_version": 1, "annotations": {"other": {"value": "old"}}}
    path.write_text(json.dumps(earlier))
    latest = {"schema_version": 1, "extra": "keep", "annotations": {"other": {"value": "latest"}}}

    def concurrent_backup(query):
        assert query._table == "annotations"
        path.write_text(json.dumps(latest))

    w.hook = concurrent_backup
    r = submit(w, fields=fields)
    assert r.status_code == 200 and "pending review" in r.text
    (row,) = w.a
    data = row["data"]
    key = row["annotation_id"]
    assert data["annotation_id"] == key
    assert row["status"] == data["status"] == ("pending" if signed else "pending_unverified")
    assert row["type"] == data["type"] == fields["annotation_type"]
    assert row[kind + "_id"] == data["target_id"] == fields["target_id"]
    assert row["identity_id" if kind == "photo" else "photo_id"] is None
    assert data["target_type"] == kind and (data["community_id"], data["community_slug"]) == ("b-id", "fox-family")
    latest["annotations"][key] = data
    assert json.loads(path.read_text()) == latest
    assert main._load_annotations()["annotations"] == {key: data}
    main._invalidate_annotations_cache()
    assert main._load_annotations()["annotations"] == {key: data}
    assert data["value"] not in w.c.get(PREFIX + "/activity").text
    if signed:
        assert data["value"] in w.c.get(PREFIX + "/my-contributions").text
        assert data["value"] not in w.c.get("/c/rhodes/my-contributions").text


@pytest.mark.parametrize("kind,operation", [("story", "insert"), ("caption", "upsert")])
@pytest.mark.parametrize("endpoint", ["submit", "guest-submit", "login-and-submit"])
@pytest.mark.parametrize("failure", ["transport", "empty", "multiple", "key", "target", "status", "community", "data"])
def test_unconfirmed_write_keeps_file_and_borrowed_cache_unchanged(w, tmp_path, monkeypatch, endpoint, failure, kind, operation):
    path = tmp_path / "annotations.json"
    path.write_text('{"schema_version": 1, "annotations": {"other": {"value": "stay"}}}')
    before = path.read_bytes()
    snapshot = main._load_annotations()
    initial = deepcopy(snapshot)
    execute = FixtureQuery.execute
    attempts = []

    def fault(q):
        if q._table != "annotations" or q._op != operation:
            return execute(q)
        attempts.append(q._op)
        if failure == "transport":
            raise ConnectionError("synthetic")
        if operation == "insert":
            assert q._membership_guard
            row = deepcopy(q._payload)
        else:
            (row,) = deepcopy(q._payload)
        rows = [row]
        if failure == "empty":
            rows = []
        elif failure == "multiple":
            rows.append(deepcopy(row))
        elif failure == "key":
            row["annotation_id"] = "unrelated"
        elif failure == "target":
            row["identity_id"] = "ident-a"
        elif failure == "status":
            row["status"] = "approved"
        elif failure == "community":
            row["community_id"] = "a-id"
        else:
            row["data"]["value"] = "changed"
        return SimpleNamespace(data=rows)

    monkeypatch.setattr(FixtureQuery, "execute", fault)
    fields = dict(story("b_only"), annotation_type=kind)
    if endpoint == "login-and-submit":
        async def login(*args):
            return {"email": w.viewer.email, "id": w.viewer.id}, None

        monkeypatch.setattr(main, "get_oauth_url", lambda provider: "/fixture")
        monkeypatch.setattr(main, "login_with_supabase", login)
        assert submit(w, "stash-and-login", fields).status_code == 200
        fields = {"email": w.viewer.email, "password": "synthetic"}
    rejected(submit(w, endpoint, fields))
    assert attempts == [operation] and not w.a
    assert snapshot == initial and main._load_annotations() == initial and path.read_bytes() == before


def test_read_failure_cannot_authorize_new_row(w, tmp_path, monkeypatch):
    monkeypatch.setattr(supabase_data, "load_annotations_from_supabase", lambda: None)
    rejected(submit(w))
    assert not w.a and not w.writes and not (tmp_path / "annotations.json").exists()


@pytest.mark.parametrize(
    "field,bad",
    [
        ("photo_id", "a_only"), ("identity_id", "ident-a"), ("photo_id", None),
        ("status", "pending"), ("type", "caption"), ("target_type", "identity"),
        ("community_id", "a-id"), ("community_id", None), ("community_slug", "rhodes"),
        ("data.target_id", "a_only"), ("data.target_type", "identity"), ("data.status", "pending"),
        ("data.community_id", "a-id"), ("data.community_slug", "rhodes"), ("data.annotation_id", "wrong"),
    ],
)
def test_disagreement_is_excluded_without_hiding_valid_neighbor(w, field, bad):
    assert submit(w).status_code == 200
    (good,) = w.a
    good.update(community_id="b-id", community_slug="fox-family", status="approved")
    good["data"].update(status="approved", value="visible-control")
    other = deepcopy(good)
    other["annotation_id"] = "other"
    other["data"].update(annotation_id="other", value="conflicting-marker")
    if field.startswith("data."):
        other["data"][field[5:]] = bad
    else:
        other[field] = bad
    w.a.append(other)
    main._invalidate_annotations_cache()
    assert main._load_annotations()["annotations"] == {good["annotation_id"]: good["data"]}
    page = w.c.get(PREFIX + "/activity")
    assert page.status_code == 200 and "visible-control" in page.text and "conflicting-marker" not in page.text


@pytest.mark.parametrize("change", ["success", "reviewed", "no_receipt", "retargeted"])
def test_confirmation_requires_current_pending_target_and_verified_update(w, tmp_path, monkeypatch, change):
    fields = dict(story("b_only"), annotation_type="caption")
    assert submit(w, fields=fields).status_code == 200
    (row,) = w.a
    snapshot = main._load_annotations()
    initial = deepcopy(snapshot)
    path = tmp_path / "annotations.json"
    before = path.read_bytes()
    w.user = w.viewer
    execute = FixtureQuery.execute

    def interleave(q):
        if q._table == "annotations" and q._op == "update":
            if change == "reviewed":
                row["status"] = row["data"]["status"] = "approved"
            elif change == "retargeted":
                row["photo_id"] = row["data"]["target_id"] = "a_only"
            elif change == "no_receipt":
                return SimpleNamespace(data=[])
        return execute(q)

    monkeypatch.setattr(FixtureQuery, "execute", interleave)
    r = submit(w, fields=fields)
    assert snapshot == initial and len(w.a) == 1
    if change == "success":
        assert r.status_code == 200 and submit(w, fields=fields).status_code == 200
        assert [c["by"] for c in row["data"]["confirmations"]] == [w.viewer.email]
        assert row["status"] == row["data"]["status"] == "pending_unverified"
        assert json.loads(path.read_text())["annotations"] == {row["annotation_id"]: row["data"]}
    else:
        rejected(r)
        assert path.read_bytes() == before and row["data"]["confirmations"] == []
        if change == "reviewed":
            assert row["status"] == row["data"]["status"] == "approved"
        if change == "retargeted":
            assert row["photo_id"] == row["data"]["target_id"] == "a_only"


@pytest.mark.parametrize("field", ["photo_id", "status", "data.status", "data.target_id", "data.community_id"])
def test_missing_evidence_in_scoped_row_is_not_approval(w, field):
    assert submit(w).status_code == 200
    (row,) = w.a
    row.update(community_id="b-id", status="approved")
    row["data"]["status"] = "approved"
    if field.startswith("data."):
        del row["data"][field[5:]]
    else:
        del row[field]
    main._invalidate_annotations_cache()
    assert main._load_annotations()["annotations"] == {}


def test_bad_backup_is_not_replaced_or_reported_as_success(w, tmp_path):
    path = tmp_path / "annotations.json"
    path.write_text('{"annotations":')
    rejected(submit(w))
    assert path.read_text() == '{"annotations":'
