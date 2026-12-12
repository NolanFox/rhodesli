"""Offline event provenance checks using the same synthetic access fixture as archive_round4."""

import pytest

from tests.test_zz_r3_access import GOOD, HX, w as w


A, B = "/c/rhodes", "/c/fox-family"
DETAIL = "/events/scoped"
API = "/api/events/scoped"
TITLE = "Scoped gathering"
SHARED = {"identity_id": "ident-joint"}


@pytest.fixture
def event_lab(w, monkeypatch):
    from app import auth, event_routes, main

    w.admin = auth.User(id="test-admin", email="admin@example.test", is_admin=True)
    w.user = w.admin
    monkeypatch.setattr(event_routes, "get_current_user", lambda sess: w.user)
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {})
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": []})

    def generated_id(query):
        # The fixture has no database-generated defaults.
        if query._table == "life_events" and query._op == "insert":
            query._payload.setdefault("id", "scoped")

    w.hook = generated_id
    return w


@pytest.mark.parametrize("privacy", ["private", "public"])
def test_linking_shared_participant_keeps_archive(event_lab, privacy):
    lab = event_lab
    lab.communities["fox-family"]["privacy"] = privacy
    c = lab.c
    data = {"title": TITLE, "event_type": "other", "event_year": "1908"}
    created = c.post(B + "/api/events", data=data, headers=GOOD)
    assert created.status_code == 200 and "event-created" in created.text
    (row,) = lab.db.store.rows("life_events")
    assert row["created_by"] == f"archive:v1:b-id:{lab.admin.email}"
    assert c.get(A + DETAIL).status_code == 404
    link = c.post(B + API + "/participants", data=SHARED, headers=GOOD)
    assert link.status_code == 200 and "Participant added" in link.text

    for user in (lab.admin, None):
        lab.user = user
        own = c.get(B + DETAIL)
        if privacy == "private" and user is None:
            assert own.status_code == 404 and TITLE not in own.text
        else:
            assert own.status_code == 200 and TITLE in own.text
        denied = c.get(A + DETAIL)
        assert denied.status_code == 404 and denied.content == c.get(A + "/events/missing").content
        for path in (
            "/events",
            "/events?identity_id=ident-joint",
            "/person/ident-joint",
            "/timeline?context=off",
            "/api/timeline/more?offset=0&context=off",
        ):
            headers = HX if path.startswith("/api/") else {}
            response = c.get(A + path, headers=headers)
            assert response.status_code == 200 and TITLE not in response.text, path
            if own.status_code == 200:
                local = c.get(B + path, headers=headers)
                assert local.status_code == 200 and TITLE in local.text, path

    lab.user = lab.admin
    before = list(lab.writes)
    assert c.post(A + API + "/photos", data={"photo_id": "a_only"}, headers=GOOD).status_code == 404
    assert c.post(A + API + "/participants", data={"identity_id": "ident-a"}, headers=GOOD).status_code == 404
    assert c.delete(A + API + "/participants/ident-joint", headers=GOOD).status_code == 404
    assert lab.writes == before
    removed = c.delete(B + API + "/participants/ident-joint", headers=GOOD)
    assert removed.status_code == 200 and "Participant removed" in removed.text
    assert TITLE in c.get(B + DETAIL).text
    lab.user = None
    assert c.get(B + DETAIL).status_code == 404


def test_shared_links_require_proven_origin(event_lab):
    lab = event_lab
    for key, creator in (
        ("legacy", None),
        ("plain", "author@example.test"),
        ("qualified", "archive:v1:b-id:author@example.test"),
        ("broken", "archive:v1:b-id:"),
        ("future", "archive:v2:b-id:author@example.test"),
    ):
        row = dict(id=key, title="Marker-" + key, event_type="other", event_year=1908, created_by=creator)
        lab.db.store.rows("life_events").append(row)
        lab.db.store.rows("event_participants").append(dict(event_id=key, **SHARED))
    for user in (lab.admin, None):
        lab.user = user
        for prefix in (A, B):
            listing = lab.c.get(prefix + "/events")
            assert listing.status_code == 200
            for row in lab.db.store.rows("life_events"):
                allowed = row["id"] == "qualified" and prefix == B
                detail = lab.c.get(prefix + "/events/" + row["id"])
                assert detail.status_code == (200 if allowed else 404)
                assert (row["title"] in listing.text) == allowed
                assert (row["title"] in detail.text) == allowed


@pytest.mark.parametrize(
    "privacy,shared,allowed",
    [("public", False, True), ("public", True, False), ("private", False, False), ("unlisted", False, False)],
)
def test_admin_photo_transfer_requires_public_origin_and_distinct_ownership(event_lab, privacy, shared, allowed):
    lab = event_lab
    lab.communities["fox-family"]["privacy"] = privacy
    if shared:
        lab.owners["b-id"].add("a_only")
    lab.db.store.rows("life_events").append(
        dict(
            id="scoped", title=TITLE, event_type="other", event_year=1908,
            created_by=f"archive:v1:b-id:{lab.admin.email}",
        )
    )
    lab.db.store.rows("event_photos").append(dict(event_id="scoped", photo_id="a_only"))
    detail = lab.c.get(A + DETAIL)
    assert detail.status_code == (200 if allowed else 404)
    assert (TITLE in detail.text) == allowed
    if shared:
        assert TITLE in lab.c.get(B + DETAIL).text
    lab.user = None
    assert lab.c.get(A + DETAIL).status_code == 404
