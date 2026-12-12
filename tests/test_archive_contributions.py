"""Synthetic cross-archive controls for pending visitor contributions."""

import pytest

from tests.test_archive_contract_people import A, ARCHIVES, B, SCOPES, synthetic_archive


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    from app import main, supabase_data

    monkeypatch.setattr("app.person_routes._comment_rate_limit", {})
    from app.fixture_supabase import FixtureClient, FixtureQuery

    db = FixtureClient(tmp_path)
    client = synthetic_archive(monkeypatch, tmp_path, db)
    # The synthetic registries deliberately model an alias collision. Seed
    # both source records, exactly as held by the two raw membership maps.
    db.store.rows("photos").extend(
        {"photo_id": pid, "path": f"fixture-{pid}.jpg"} for ids in SCOPES.values() for pid in ids
    )
    communities = {row["slug"]: dict(row, privacy="public") for row in (A, B)}
    monkeypatch.setattr(supabase_data, "get_community_by_slug", communities.get)
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    execute = FixtureQuery.execute

    def record(q):
        result = execute(q)
        if q._table == "annotations" and q._op != "select":
            assert q._op == "insert" and q._membership_guard
            for row in result.data:
                archive = row["data"]["community_id"]
                assert q._membership_guard == (archive, sorted(SCOPES[archive]))
                synced.append({row["annotation_id"]: row["data"]})
        return result

    monkeypatch.setattr(FixtureQuery, "execute", record)
    data = {"annotations": {}}
    synced = []

    async def login(*args):
        return {"id": "fixture", "email": "fixture@example.test"}, None

    monkeypatch.setattr(main, "login_with_supabase", login)
    monkeypatch.setattr(main, "get_user_from_token", login)
    monkeypatch.setattr(main, "get_oauth_url", lambda provider: "/fixture")
    monkeypatch.setattr(main, "_load_annotations", lambda: data)
    def record_other(delta):
        assert all(item["type"] != "story" for item in delta.values())
        synced.append(delta)

    monkeypatch.setattr(supabase_data, "sync_annotations", record_other)
    monkeypatch.setattr("app.engagement_routes._annotations_cache", None)
    return client, data["annotations"], synced


def story(target):
    return dict(target_type="photo", target_id=target, annotation_type="story", value="Fixture story")


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("endpoint", ["submit", "guest-submit"])
def test_pending_only(visitor, prefix, own, foreign, endpoint):
    client, rows, synced = visitor
    url = prefix + "/api/annotations/" + endpoint
    rows["other"] = dict(
        target_id="ident-joint",
        community_id=foreign + "-id",
        type="story",
        target_type="identity",
        status="pending",
        value="Fixture story",
    )
    for data in (
        story(foreign + "_only"),
        story("inbox_shared"),
        dict(story("ident-dup"), target_type="identity"),
        dict(story(own + "_only"), target_type="event"),
        dict(story(own + "_only"), status="approved"),
        dict(story(own + "_only"), target_id=[foreign + "_only", own + "_only"]),
        dict(story(own + "_only"), target_type=["identity", "photo"]),
        dict(story(own + "_only"), reason="face_tag:inbox_ambiguous"),
    ):
        assert client.post(url, data=data).status_code == 404
    assert client.post(url + "?target_id=" + foreign + "_only", data=story(own + "_only")).status_code == 404
    assert list(rows) == ["other"] and not synced
    for fields in [story(own + "_only"), dict(story("ident-joint"), target_type="identity")]:
        assert client.post(url, data=fields).status_code == 200
        assert len(synced[-1]) == 1 and "other" not in synced[-1]
        proposal = next(iter(synced[-1].values()))
        assert proposal["status"] == "pending_unverified" and proposal["community_id"] == own + "-id"
        assert proposal["target_id"] == fields["target_id"]
    assert len(rows) == 3 and "confirmations" not in rows["other"]


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_pending_rechecks_the_original_archive_on_login(visitor, prefix, own, foreign):
    client, rows, synced = visitor
    base = prefix + "/api/annotations/"
    assert client.post(base + "stash-and-login", data=story(foreign + "_only")).status_code == 404
    form = client.post(base + "stash-and-login", data=story(own + "_only"))
    assert form.status_code == 200 and not rows
    nav = prefix if own == "b" else ""
    assert f'hx-post="{nav}/api/annotations/login-and-submit"' in form.text
    creds = dict(email="fixture@example.test", password="synthetic")
    wrong = "/c/fox-family" if own == "a" else "/c/rhodes"
    assert client.post(wrong + "/api/annotations/login-and-submit", data=creds).status_code == 404
    assert not synced
    assert client.post(base + "login-and-submit", data=creds).status_code == 200
    assert len(rows) == 1 and next(iter(rows.values()))["status"] == "pending"
    assert client.post(base + "login-and-submit", data=creds).status_code == 404
    assert len(synced) == 1


def test_oauth_callback_rechecks_membership(visitor, monkeypatch):
    from app import main

    client, rows, synced = visitor
    lookup = main._get_community_registry_photo_ids
    for allowed in (True, False):
        assert client.post("/c/fox-family/api/annotations/stash-and-login", data=story("b_only")).status_code == 200
        if not allowed:
            monkeypatch.setattr(main, "_get_community_registry_photo_ids", lambda *args: set())
        result = client.post("/auth/session", data={"access_token": "fixture"})
        assert result.status_code == (303 if allowed else 404)
        assert len(rows) == 1 and len(synced) == 1
        assert next(iter(rows.values()))["community_id"] == "b-id"
    monkeypatch.setattr(main, "_get_community_registry_photo_ids", lookup)
    assert client.post("/auth/session", data={"access_token": "fixture"}).status_code == 303
    assert len(rows) == len(synced) == 2


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_activity_scopes_before_limit_and_renders_only_approved(visitor, prefix, own, foreign):
    client, rows, _ = visitor
    for n in range(60):
        rows[str(n)] = dict(
            target_type="photo",
            target_id=foreign + "_only",
            status="approved",
            value="Private story",
            type="story",
            reviewed_at="2020-01-01",
        )
    rows["owned"] = dict(
        target_type="photo",
        target_id=own + "_only",
        status="approved",
        value="Public caption",
        type="caption",
        reviewed_at="2018-12-31",
    )
    rows["mixed"] = dict(
        rows["owned"],
        target_type="identity",
        target_id="ident-joint",
        community_id=foreign + "-id",
        value="Other archive",
    )
    rows["unapproved"] = dict(rows["owned"], status="pending", value="Under review")
    result = client.get(prefix + "/activity")
    assert result.status_code == 200 and "Public caption" in result.text
    assert all(token not in result.text for token in ("Private story", "Other archive", "Under review"))
    assert 'href="/c/fox-family/"' in result.text if own == "b" else 'href="/"' in result.text


def test_disconnected_story_fails_without_shadow_or_cache_write(monkeypatch, tmp_path):
    from app import main, supabase_data
    from tests.test_archive_contract_people import _EmptyDB

    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr("app.person_routes._comment_rate_limit", {})
    backing = {"annotations": {}}
    monkeypatch.setattr(main, "_load_annotations", lambda: backing)
    monkeypatch.setattr(supabase_data, "sync_annotations", lambda *_: pytest.fail("unguarded story sync"))
    for target, kind in (("b_only", "photo"), ("ident-joint", "identity")):
        response = client.post(
            "/c/fox-family/api/annotations/submit", data=dict(story(target), target_type=kind)
        )
        assert response.status_code == 503 and "temporarily unavailable" in response.text
        assert not backing["annotations"] and not (tmp_path / "annotations.json").exists()
    client.close()
