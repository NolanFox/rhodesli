"""Synthetic storage checks for photo stories. No routes, live database or media."""

from pathlib import Path
from uuid import uuid4

import pytest

from app import supabase_data
from app.fixture_supabase import FixtureClient


@pytest.fixture
def archive(tmp_path, monkeypatch):
    db = FixtureClient(tmp_path)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: db)
    monkeypatch.setattr(supabase_data, "_community_cache", {})
    monkeypatch.setattr(supabase_data, "_community_cache_ts", 0)
    db.store.rows("communities").append(dict(id="local", slug="samples", privacy="public"))
    db.store.rows("photos").extend(dict(photo_id=pid) for pid in ("first", "second", "outside"))
    db.store.rows("photo_communities").extend(
        dict(community_id="local", photo_id=pid) for pid in ("second", "first")
    )
    return db


def story(signed=False, target="first"):
    data = dict(
        community_id="local", community_slug="samples", annotation_id=str(uuid4()),
        target_type="photo", target_id=target, type="story", author="Anonymous", value="A memory",
        submitted_at="2026-01-01T00:00:00+00:00", status="pending_unverified", submitted_by="anonymous",
        reviewed_by=None, reviewed_at=None,
    )
    if signed:
        data.update(status="pending", user_id="writer", submitted_by="writer@example.test")
    row = dict(
        annotation_id=data["annotation_id"], identity_id=None, photo_id=target,
        type="story", status=data["status"], data=data, updated_at=data["submitted_at"],
    )
    return dict(p_archive="local", p_members=["first", "second"], p_row=row)


@pytest.mark.parametrize("privacy,signed", [("public", False), ("unlisted", True), ("private", True)])
def test_exact_photo_story_insert_once(archive, privacy, signed):
    archive.store.rows("communities")[0].update(privacy=privacy, owner_id="writer")
    params = story(signed)
    expected = [params["p_row"]]
    assert archive.rpc("archive_insert_story", params).execute().data == expected
    assert archive.rpc("archive_insert_story", params).execute().data == []
    assert archive.store.rows("annotations") == expected


@pytest.mark.parametrize("outer,inner", [
    ({"identity_id": "second"}, {}), ({"photo_id": None}, {}), ({"photo_id": "second"}, {}),
    ({"type": "caption"}, {}), ({"status": "pending"}, {}), ({"extra": None}, {}),
    ({"updated_at": None}, {}), ({}, {"annotation_id": "changed"}), ({}, {"target_id": "second"}),
    ({}, {"target_type": "identity"}), ({}, {"target_type": "event"}), ({}, {"type": "caption"}),
    ({}, {"community_id": "other"}), ({}, {"community_slug": "other"}), ({}, {"status": "approved"}),
    ({}, {"reviewed_by": "writer"}), ({}, {"user_id": "writer"}), ({}, {"confirmations": []}),
    ({}, {"value": ["structured"]}), ({}, {"submitted_by": "writer@example.test"}),
])
def test_reject_mixed_or_non_pending_rows(archive, outer, inner):
    params = story()
    params["p_row"].update(outer)
    params["p_row"]["data"].update(inner)
    assert archive.rpc("archive_insert_story", params).execute().data == []
    assert archive.store.rows("annotations") == []


def test_explicit_null_identity_and_raw_member_required(archive):
    omitted = story()
    del omitted["p_row"]["identity_id"]
    for params in (omitted, story(target="outside"), story(target="missing")):
        assert archive.rpc("archive_insert_story", params).execute().data == []
    assert archive.store.rows("annotations") == []


@pytest.mark.parametrize("members", [["first"], ["second", "first"], ["first", "first", "second"]])
def test_require_complete_ordered_membership(archive, members):
    params = dict(story(), p_members=members)
    assert archive.rpc("archive_insert_story", params).execute().data == []
    assert archive.store.rows("annotations") == []


def test_private_archive_denies_guest_without_owner(archive):
    archive.store.rows("communities")[0].update(privacy="private", owner_id=None)
    assert archive.rpc("archive_insert_story", story()).execute().data == []
    assert archive.store.rows("annotations") == []


@pytest.mark.parametrize("change", [
    "transfer", "addition", "missing_target", "dangling_peer", "renamed", "reassigned", "private", "unknown",
])
def test_recheck_storage_at_execute(archive, change):
    params = story(signed=True)
    query = archive.rpc("archive_insert_story", params)
    links = archive.store.rows("photo_communities")
    community = archive.store.rows("communities")[0]
    if change == "transfer":
        links[1]["community_id"] = "other"
    elif change == "addition":
        links.append(dict(community_id="local", photo_id="outside"))
    elif change in ("missing_target", "dangling_peer"):
        archive.store.rows("photos").pop(0 if change == "missing_target" else 1)
    elif change == "renamed":
        community["slug"] = "other"
    elif change == "reassigned":
        community["id"] = "other"
    elif change == "private":
        community.update(privacy="private", owner_id="other")
    else:
        community["privacy"] = None
    assert query.execute().data == []
    assert archive.store.rows("annotations") == []


def test_sql_proposal_keeps_one_service_only_insert():
    path = Path(__file__).parents[1] / "docs/experiments/photo-intel-2026-12-08/phase4/architecture/archive_writes.sql"
    proposal = path.read_text().split("CREATE FUNCTION public.archive_mark_read")[0]
    signature = "public.archive_insert_story(text, text[], jsonb)"
    assert proposal.count("INSERT INTO public.annotations") == 1
    assert "SECURITY INVOKER" in proposal and "current_user = 'service_role'" in proposal
    assert f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC, anon, authenticated;" in proposal
    assert f"GRANT EXECUTE ON FUNCTION {signature} TO service_role;" in proposal
    assert "->> 'target_type' = 'photo'" in proposal
    assert 'p.photo_id COLLATE "C" = ANY(p_members)' in proposal
    assert "FOR SHARE OF p" in (line.strip() for line in proposal.splitlines())


@pytest.mark.parametrize("name", ["SUPABASE_URL", "RAILWAY_ENVIRONMENT"])
def test_delegated_lab_refuses_production_config(tmp_path, monkeypatch, name):
    from app.fixture_supabase import FixtureConfigError
    from core.photo_registry import PhotoRegistry
    from tests.test_zz_r3_access import _store_registered_photos

    fixture = FixtureClient(tmp_path)
    monkeypatch.setenv(name, "production")
    with pytest.raises(FixtureConfigError):
        _store_registered_photos(fixture, PhotoRegistry())
    assert not fixture.store.rows("photos")


def test_delegated_lab_does_not_create_unregistered_member(archive):
    from core.photo_registry import PhotoRegistry
    from tests.test_zz_r3_access import _store_registered_photos

    registry = PhotoRegistry()
    params = story()
    peer = next(key for key in params["p_members"] if key != params["p_row"]["photo_id"])
    registry.register_face(peer, "fixture.jpg", "local-face")
    archive.store.rows("photos").clear()
    _store_registered_photos(archive, registry)
    assert [row["photo_id"] for row in archive.store.rows("photos")] == [peer]
    assert archive.rpc("archive_insert_story", params).execute().data == []
    assert not archive.store.rows("annotations")
