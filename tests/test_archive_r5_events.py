"""Offline event attribution and write acknowledgement checks."""

from contextlib import contextmanager

import pytest

from app import archive_scope, supabase_data
from app.fixture_supabase import FixtureQuery, FixtureResult
from tests.test_archive_r4_event import A, API, B, DETAIL, GOOD, HX, TITLE, event_lab, w


EVENT = DETAIL.rsplit("/", 1)[1]


def _event(lab, *, person=None, photo=None, created_by="legacy@example.test", **origin):
    rows = lab.db.store.rows
    row = dict(id=EVENT, event_type="other", title=TITLE, event_year=1908, created_by=created_by, **origin)
    rows("life_events").append(row)
    if person:
        rows("event_participants").append(dict(event_id=EVENT, identity_id=person))
    if photo:
        rows("event_photos").append(dict(event_id=EVENT, photo_id=photo))
    return row


@pytest.mark.parametrize("creator", [None, "legacy@example.test"])
def test_shared_participant_is_insufficient_for_scoped_admin(event_lab, creator):
    lab = event_lab
    lab.communities["fox-family"]["privacy"] = "private"
    _event(lab, person="ident-joint", created_by=creator)
    listing = lab.c.get(B + "/events")
    detail = lab.c.get(B + DETAIL)
    assert listing.status_code == 200 and TITLE not in listing.text
    assert detail.status_code == 404 and TITLE not in detail.text
    assert "0 events in the archive" in listing.text
    assert "add-participant-form" not in detail.text and API + "/participants/" not in detail.text
    picker = lab.c.get(B + "/photo/b_only")
    assert picker.status_code == 200 and TITLE not in picker.text
    before = list(lab.writes)
    assert lab.c.post(B + API + "/photos", data={"photo_id": "b_only"}, headers=GOOD).status_code == 404
    assert lab.c.delete(B + API + "/participants/ident-joint", headers=GOOD).status_code == 404
    assert lab.writes == before

    for user in (lab.viewer, None):
        lab.user = user
        assert lab.c.get(B + DETAIL).status_code == 404
        assert lab.c.get(A + DETAIL).status_code == 404
        for path in (
            "/events",
            "/events?identity_id=ident-joint",
            "/person/ident-joint",
            "/timeline?context=off",
            "/api/timeline/more?offset=0&context=off",
        ):
            response = lab.c.get(A + path, headers=HX if path.startswith("/api/") else {})
            assert response.status_code == 200 and TITLE not in response.text


@pytest.mark.parametrize(
    "evidence",
    [
        dict(person="ident-b"),
        dict(photo="b_only"),
        dict(person="ident-joint", photo="b_only"),
        dict(person="ident-joint", community_id="b-id", community_slug="fox-family"),
        dict(person="ident-joint", created_by="archive:v1:b-id:editor@example.test"),
    ],
)
def test_archive_proof_keeps_legacy_and_qualified_records(event_lab, evidence):
    lab = event_lab
    _event(lab, **evidence)
    lab.user = None
    for path in ("/events", DETAIL):
        own, other = lab.c.get(B + path), lab.c.get(A + path)
        assert own.status_code == 200 and TITLE in own.text
        assert other.status_code == (200 if path == "/events" else 404) and TITLE not in other.text


@pytest.mark.parametrize("evidence", [dict(person="ident-b"), dict(photo="b_only")])
def test_coowned_photo_is_not_exclusive_evidence(event_lab, evidence):
    lab = event_lab
    lab.owners["a-id"].add("b_only")
    _event(lab, **evidence)
    lab.user = None
    for prefix in (A, B):
        assert lab.c.get(prefix + DETAIL).status_code == 404
        assert TITLE not in lab.c.get(prefix + "/events").text


@pytest.mark.parametrize(
    "origin",
    [
        dict(community_id=None),
        dict(community_id="b-id", community_slug="rhodes"),
        dict(community_id="a-id", created_by="archive:v1:b-id:editor@example.test"),
    ],
)
def test_invalid_origin_cannot_be_rescued_by_shared_links(event_lab, origin):
    lab = event_lab
    lab.owners["a-id"].add("b_only")
    _event(lab, person="ident-joint", photo="b_only", **origin)
    for prefix in (A, B):
        assert lab.c.get(prefix + DETAIL).status_code == 404
        assert TITLE not in lab.c.get(prefix + "/events").text
        assert lab.c.delete(prefix + API + "/photos/b_only", headers=GOOD).status_code == 404
    assert not lab.writes


def test_missing_peer_membership_cannot_prove_exclusivity(event_lab, monkeypatch):
    lab = event_lab
    _event(lab, person="ident-b")
    lab.user = None
    membership = supabase_data.load_photos_for_community
    monkeypatch.setattr(
        supabase_data, "load_photos_for_community", lambda cid: None if cid == "a-id" else membership(cid)
    )
    assert lab.c.get(B + DETAIL).status_code == 404


def test_catalog_first_page_cannot_hide_a_coowner(event_lab, monkeypatch):
    lab = event_lab
    lab.user = None
    lab.owners["a-id"].add("b_only")
    lab.db.store.rows("communities").extend(lab.communities.values())
    monkeypatch.setattr(supabase_data, "load_communities", lambda: [lab.communities["fox-family"]])
    _event(lab, person="ident-b")
    assert lab.c.get(B + DETAIL).status_code == 404


def test_event_write_rechecks_peer_membership(event_lab, monkeypatch):
    lab = event_lab
    _event(lab, person="ident-b")
    mutation = archive_scope.mutation_scope

    @contextmanager
    def change(*args, **kwargs):
        lab.owners["a-id"].add("b_only")
        with mutation(*args, **kwargs) as ok:
            yield ok

    monkeypatch.setattr(archive_scope, "mutation_scope", change)
    r = lab.c.post(B + API + "/photos", data={"photo_id": "b_only"}, headers=GOOD)
    assert "b_only" in lab.owners["a-id"]
    assert r.status_code == 404 and not lab.writes


@pytest.mark.parametrize(
    "method,kind,key,value,message",
    [
        ("POST", "photos", "photo_id", "b_only", "Photo linked"),
        ("DELETE", "photos", "photo_id", "b_only", "Photo unlinked"),
        ("POST", "participants", "identity_id", "ident-b", "Participant added"),
        ("DELETE", "participants", "identity_id", "ident-b", "Participant removed"),
    ],
)
@pytest.mark.parametrize("reply", ["confirmed", "empty", "wrong-event", "wrong-target", "multiple", "wrong-count"])
def test_link_receipt(event_lab, monkeypatch, method, kind, key, value, message, reply):
    lab = event_lab
    _event(lab, created_by="archive:v1:b-id:editor@example.test")
    table = "event_" + kind
    links = lab.db.store.rows(table)
    row = {"event_id": EVENT, key: value}
    if kind == "participants":
        row["role"] = "attendee"
    if method == "DELETE":
        links.append(row.copy())
    before = list(links)
    run = FixtureQuery.execute
    attempts = []

    def execute(query):
        if query._table != table or query._op == "select":
            return run(query)
        attempts.append(query._op)
        if reply == "confirmed":
            return run(query)
        if reply == "empty":
            return FixtureResult([])
        if reply == "multiple":
            return FixtureResult([row, row])
        if reply == "wrong-count":
            return FixtureResult([row], count=0)
        return FixtureResult([{**row, "event_id" if reply == "wrong-event" else key: "different"}])

    monkeypatch.setattr(FixtureQuery, "execute", execute)
    path = B + API + "/" + kind
    if method == "POST":
        response = lab.c.post(path, data={key: value}, headers=GOOD)
    else:
        response = lab.c.delete(path + "/" + value, headers=GOOD)
    assert attempts == ["insert" if method == "POST" else "delete"]
    if reply == "confirmed":
        assert response.status_code == 200 and message in response.text
        assert links == ([row] if method == "POST" else [])
    else:
        assert response.status_code >= 400 and message not in response.text and links == before


def test_participant_receipt_requires_requested_role(event_lab, monkeypatch):
    lab = event_lab
    _event(lab, created_by="archive:v1:b-id:editor@example.test")
    run = FixtureQuery.execute

    def execute(query):
        if query._table == "event_participants" and query._op == "insert":
            return FixtureResult([{**query._payload, "role": "attendee"}])
        return run(query)

    monkeypatch.setattr(FixtureQuery, "execute", execute)
    response = lab.c.post(B + API + "/participants", data={"identity_id": "ident-b", "role": "organizer"}, headers=GOOD)
    assert response.status_code == 503 and "Participant added" not in response.text
