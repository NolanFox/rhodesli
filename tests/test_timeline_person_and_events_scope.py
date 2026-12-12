"""Timeline person filter and life events are community-scoped (photo-intel audit item 6/7).

Archive A shows photo ``a_only``; archive B shows ``b_only`` and an inbox photo ``inbox_b`` whose
displayed (cache) ID is ``hash_b``. Identity ``person-b`` has faces only in B's photos; identity
``person-a`` only in A. Life event ``ev-b`` has a B participant; ``ev-a`` an A participant.
"""

from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

A = {"id": "a-id", "slug": "rhodes", "name": "Archive A"}
B = {"id": "b-id", "slug": "fox-family", "name": "Archive B"}
SCOPES = {"a-id": {"a_only"}, "b-id": {"b_only", "inbox_b"}}
IDENTS = {
    "person-a": {"identity_id": "person-a", "name": "Alpha Person", "anchor_ids": ["f-a"], "candidate_ids": [],
                 "state": "CONFIRMED"},
    "person-b": {"identity_id": "person-b", "name": "Bravo Secretname", "anchor_ids": ["f-b", "f-inbox"],
                 "candidate_ids": [], "state": "CONFIRMED", "birth_year": 1901},
}
EVENTS = [
    {"id": "ev-a", "event_year": 1935, "event_type": "wedding", "title": "Alpha wedding"},
    {"id": "ev-b", "event_year": 1915, "event_type": "wedding", "title": "Bravo private wedding"},
]
PARTICIPANTS = [{"event_id": "ev-a", "identity_id": "person-a"}, {"event_id": "ev-b", "identity_id": "person-b"}]


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def select(self, *_a, **_k):
        return self

    def range(self, *_a, **_k):
        return self

    def order(self, *_a, **_k):
        return self

    def execute(self):
        return type("R", (), {"data": list(self.rows), "count": len(self.rows)})()


EVENT_PHOTOS = [{"event_id": "ev-photo", "photo_id": "a_only"}, {"event_id": "ev-foreign-photo", "photo_id": "b_only"}]


class _Client:
    def __init__(self, participants, photos=None):
        self.participants = participants
        self.photos = EVENT_PHOTOS if photos is None else photos

    def table(self, name):
        if name == "event_photos":
            return _Query(self.photos)
        assert name == "event_participants"
        if self.participants is None:
            raise RuntimeError("participants unavailable")
        return _Query(self.participants)


@pytest.fixture
def world(monkeypatch):
    from app import event_routes, main

    cache = {
        pid: {"photo_id": pid, "filename": f"{pid}.jpg", "collection": "C", "faces": [], "width": 800, "height": 600}
        for pid in ("a_only", "b_only", "hash_b")
    }
    docs = [
        {"photo_id": "a_only", "best_year_estimate": 1935},
        {"photo_id": "b_only", "best_year_estimate": 1925},
        {"photo_id": "inbox_b", "cache_photo_id": "hash_b", "best_year_estimate": 1926},
    ]
    face_to_photo = {"f-a": "a_only", "f-b": "b_only", "f-inbox": "inbox_b"}

    class FakeRegistry:
        def list_identities(self, *a, **k):
            return list(IDENTS.values())

        def get_identity(self, iid):
            if iid not in IDENTS:
                raise KeyError(iid)
            return IDENTS[iid]

    class FakePhotoReg:
        _photos = {"a_only": {}, "b_only": {}, "inbox_b": {}}

        def get_photos_for_faces(self, face_ids):
            return {face_to_photo[f] for f in face_ids if f in face_to_photo}

    state = {"participants": PARTICIPANTS}
    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox_b": "hash_b"})
    monkeypatch.setattr(main, "_face_to_photo_cache", face_to_photo)
    monkeypatch.setattr(main, "load_registry", lambda: FakeRegistry())
    monkeypatch.setattr(main, "load_photo_registry", lambda: FakePhotoReg())
    monkeypatch.setattr(main, "get_crop_files", lambda: set())
    monkeypatch.setattr(main, "get_identity_for_face", lambda *a, **k: None)
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "_load_context_events", lambda: [])
    monkeypatch.setattr(main, "_get_date_badge", lambda _p: ("c. 1930", "high", "Estimated"))
    monkeypatch.setattr(main, "_get_community_identity_ids",
                        lambda c: None if c is None else ({"person-a"} if c["id"] == "a-id" else {"person-b"}))
    monkeypatch.setattr(event_routes, "list_events", lambda *a, **k: list(EVENTS))
    # Tests override this client with monkeypatch too. Use one teardown stack so
    # an inner override cannot restore the fixture client after world exits.
    monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: _Client(state["participants"]))
    with (
        patch("app.supabase_data.get_community_by_slug", side_effect=lambda s: {"rhodes": A, "fox-family": B}.get(s)),
        patch("app.main._get_community_photo_ids", side_effect=lambda c: set(SCOPES[c["id"]]) if c else None),
    ):
        yield TestClient(main.app), state


def _page(client, slug, query=""):
    return client.get(f"/c/{slug}/timeline?context=off{query}").text


def _fragment(client, slug, query=""):
    return client.get(f"/c/{slug}/api/timeline/more?offset=0&context=off{query}", headers={"HX-Request": "true"}).text


@pytest.mark.parametrize("render", [_page, _fragment])
def test_other_archives_person_is_not_revealed(world, render):
    client, _ = world
    html = render(client, "rhodes", "&person=person-b")
    assert "Bravo Secretname" not in html
    assert "b_only" not in html and "hash_b" not in html


@pytest.mark.parametrize("render", [_page, _fragment])
def test_life_events_only_from_this_archive(world, render):
    client, _ = world
    a = render(client, "rhodes")
    b = render(client, "fox-family")
    assert "Bravo private wedding" not in a
    assert "Bravo private wedding" in b and "Alpha wedding" not in b
    if render is _page:
        assert "Alpha wedding" in a


def test_life_events_fail_closed_when_participants_unavailable(world):
    client, state = world
    state["participants"] = None
    html = _page(client, "rhodes")
    assert "Alpha wedding" not in html and "Bravo private wedding" not in html
    assert "a_only" in html  # photos still render


def test_person_filter_matches_inbox_photos_through_alias(world):
    """Face lookups return the registry ID (inbox_b); timeline entries use the cache ID (hash_b)."""
    client, _ = world
    html = _page(client, "fox-family", "&person=person-b")
    assert "hash_b" in html and "b_only" in html


@pytest.fixture
def events(world, monkeypatch):
    from app import event_routes

    client, state = world
    # The detail fixture also supplies the same links to the ownership query.
    state["participants"] = PARTICIPANTS + [
        {"event_id": "ev-mixed", "identity_id": "person-a"},
        {"event_id": "ev-mixed", "identity_id": "person-b"},
    ]
    parts = {"ev-a": [{"identity_id": "person-a"}], "ev-b": [{"identity_id": "person-b"}],
             "ev-mixed": [{"identity_id": "person-a"}, {"identity_id": "person-b"}]}
    photos = {"ev-a": [{"photo_id": "a_only"}], "ev-b": [{"photo_id": "b_only"}],
              "ev-mixed": [{"photo_id": "a_only"}, {"photo_id": "b_only"}]}
    monkeypatch.setattr(event_routes, "get_event", lambda eid: {"id": eid, "title": f"Title {eid}", "event_type": "other",
                                                               "event_year": 1930} if eid in parts else None)
    monkeypatch.setattr(event_routes, "get_event_participants", lambda eid: list(parts.get(eid, [])))
    monkeypatch.setattr(event_routes, "get_event_photos", lambda eid: list(photos.get(eid, [])))
    return client


def test_event_detail_hides_other_archives_event(events):
    assert events.get("/c/rhodes/events/ev-b").status_code == 404
    r = events.get("/c/fox-family/events/ev-b")
    assert r.status_code == 200 and "Title ev-b" in r.text and "Bravo Secretname" in r.text


def test_event_detail_shows_only_this_archives_participants_and_photos(events):
    r = events.get("/c/rhodes/events/ev-mixed")
    assert r.status_code == 200
    assert "Alpha Person" in r.text and "Bravo Secretname" not in r.text
    assert "a_only" in r.text and "b_only" not in r.text


def test_admin_can_open_a_new_event_without_participants(events, monkeypatch, auth_enabled, admin_user):
    from app import event_routes

    monkeypatch.setattr(event_routes, "get_event", lambda eid: {"id": eid, "title": "Fresh event", "event_type": "other"})
    monkeypatch.setattr(event_routes, "get_event_participants", lambda eid: [])
    monkeypatch.setattr(event_routes, "get_event_photos", lambda eid: [])
    r = events.get("/c/rhodes/events/ev-new")  # auth disabled in tests = admin
    assert r.status_code == 200 and "Fresh event" in r.text


def test_events_list_is_archive_scoped(world):
    client, _ = world
    a = client.get("/c/rhodes/events").text
    b = client.get("/c/fox-family/events").text
    assert "Alpha wedding" in a and "Bravo private wedding" not in a
    assert "Bravo private wedding" in b and "Alpha wedding" not in b


def test_participant_reader_pages_past_the_row_cap(monkeypatch):
    from app import event_routes

    rows = [{"event_id": f"e{i}", "identity_id": "p"} for i in range(1005)]

    class Q:
        def __init__(self):
            self.lo, self.hi = 0, None

        def select(self, *_a, **_k):
            return self

        def range(self, lo, hi):
            self.lo, self.hi = lo, hi
            return self

        def order(self, *_a, **_k):
            return self

        def execute(self):
            return type("R", (), {"data": rows[self.lo : self.hi + 1]})()

    class C:
        def table(self, _name):
            return Q()

    monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: C())
    assert len(event_routes._event_participant_map(page_size=1000)) == 1005



def test_photo_only_event_belongs_to_the_photos_archive(world, monkeypatch):
    from app import event_routes

    monkeypatch.setattr(event_routes, "list_events", lambda *a, **k: [{"id": "ev-photo", "event_year": 1950,
                                                                   "event_type": "other", "title": "Photo-only gathering"}])
    assert "Photo-only gathering" in world[0].get("/c/rhodes/events").text
    assert "Photo-only gathering" not in world[0].get("/c/fox-family/events").text


def test_admin_setup_path_is_not_a_bypass(events, monkeypatch):
    from app import event_routes

    # Another archive's photo-linked event with no participants: not "fresh", so 404.
    monkeypatch.setattr(event_routes, "get_event", lambda eid: {"id": eid, "title": "Foreign photo event"})
    monkeypatch.setattr(event_routes, "get_event_participants", lambda eid: [])
    monkeypatch.setattr(event_routes, "get_event_photos", lambda eid: [])  # e.g. a failed lookup returning []
    assert events.get("/c/rhodes/events/ev-foreign-photo").status_code == 404


def test_admin_setup_path_denied_when_links_cannot_be_read(events, world, monkeypatch):
    from app import event_routes

    _, state = world
    state["participants"] = None  # participant read fails
    monkeypatch.setattr(event_routes, "get_event", lambda eid: {"id": eid, "title": "Fresh event"})
    monkeypatch.setattr(event_routes, "get_event_participants", lambda eid: [])
    monkeypatch.setattr(event_routes, "get_event_photos", lambda eid: [])
    assert events.get("/c/rhodes/events/ev-new").status_code == 404


def test_events_filter_form_keeps_the_archive(world):
    html = world[0].get("/c/fox-family/events").text
    assert 'action="/c/fox-family/events"' in html


def test_admin_setup_path_needs_a_count_confirmed_read(events, monkeypatch):
    """A short page without a server count cannot prove the event has no links: no setup access."""
    from app import event_routes

    class NoCountQuery(_Query):
        def execute(self):
            return type("R", (), {"data": []})()

    class NoCountClient:
        def table(self, _name):
            return NoCountQuery([])

    monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: NoCountClient())
    monkeypatch.setattr(event_routes, "get_event", lambda eid: {"id": eid, "title": "Fresh event"})
    monkeypatch.setattr(event_routes, "get_event_participants", lambda eid: [])
    monkeypatch.setattr(event_routes, "get_event_photos", lambda eid: [])
    assert events.get("/c/rhodes/events/ev-new").status_code == 404


def test_photo_link_failure_keeps_participant_owned_events(world, monkeypatch):
    client, state = world

    class Failing(_Client):
        def table(self, name):
            if name == "event_photos":
                raise RuntimeError("photo links unavailable")
            return super().table(name)

    monkeypatch.setattr("app.supabase_data.get_supabase_client", lambda: Failing(state["participants"]))
    html = client.get("/c/rhodes/events").text
    assert "Alpha wedding" in html and "Bravo private wedding" not in html


def test_event_form_posts_within_the_archive(world, auth_enabled, admin_user):
    html = world[0].get("/c/fox-family/events").text
    assert 'hx-post="/c/fox-family/api/events"' in html
