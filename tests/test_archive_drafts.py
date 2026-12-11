"""Offline synthetic regression checks for event creation and setup."""

from unittest.mock import Mock

import pytest

from tests.test_archive_contract_events import _EventDB, _event
from tests.test_archive_contract_people import synthetic_archive


@pytest.mark.parametrize(
    "origin,own,other,here,there",
    [
        ("", "/c/rhodes", "/c/fox-family", "a_only", "b_only"),
        ("/c/fox-family", "/c/fox-family", "", "b_only", "a_only"),
    ],
)
def test_draft_follows_archive_across_requests(monkeypatch, tmp_path, origin, own, other, here, there):
    from app import auth, event_routes, main

    db = _EventDB()
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)

    def insert(row):
        assert set(row) <= {
            "event_type", "title", "description", "location_name", "date_precision", "event_year", "created_by"
        }
        event = dict(row, id="draft")
        db.rows["life_events"].append(event)
        return event

    monkeypatch.setattr(event_routes, "create_event", insert)
    title = "Draft marker"
    made = admin.post(origin + "/api/events", data={"title": title, "event_type": "other", "event_year": "1950"})
    assert "event-created" in made.text and f'href="{origin}/events/draft"' in made.text
    assert len(db.rows["life_events"]) == 1

    # Repeat with a new client so a session flag cannot satisfy ownership.
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    for suffix in ("/events", "/events/draft"):
        local = admin.get(own + suffix)
        assert local.status_code == 200 and title in local.text
        foreign = admin.get(other + suffix)
        assert foreign.status_code == (200 if suffix == "/events" else 404) and title not in foreign.text
    assert title in admin.get(own + "/photo/" + here).text
    assert title not in admin.get(other + "/photo/" + there).text
    link = Mock(return_value=True)
    monkeypatch.setattr(event_routes, "link_photo_to_event", link)
    assert admin.post(other + "/api/events/draft/photos", data={"photo_id": there}).status_code == 404
    link.assert_not_called()
    assert admin.post(own + "/api/events/draft/photos", data={"photo_id": here}).status_code == 200
    link.assert_called_once_with("draft", here)

    # A real link controls visibility until it is removed. Setup then reverts to its origin.
    db.rows["event_photos"] = [dict(event_id="draft", photo_id=there)]
    assert admin.get(own + "/events/draft").status_code == 404
    assert title in admin.get(other + "/events/draft").text
    db.rows["event_photos"].clear()
    assert title in admin.get(own + "/events/draft").text
    assert admin.get(other + "/events/draft").status_code == 404
    db.no_count.add("event_participants")
    assert admin.get(own + "/events/draft").status_code == 404
    assert title not in admin.get(own + "/events").text
    db.no_count.clear()
    visitor = synthetic_archive(monkeypatch, tmp_path, db)
    assert visitor.get(own + "/events/draft").status_code == 404
    assert title not in visitor.get(own + "/events").text

    # A local preview may show legacy orphans, but carries no authenticated creator authority.
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    for module in (auth, main, event_routes):
        monkeypatch.setattr(module, "is_auth_enabled", lambda: False)
    assert visitor.get(own + "/events/draft").status_code == 404
    assert title not in visitor.get(own + "/events").text


def test_verified_orphans_and_corrupt_creators(monkeypatch, tmp_path):
    db = _EventDB(cap=1)
    db.rows["life_events"] = [
        _event("legacy", "Legacy marker"),
        dict(_event("plain", "Plain marker"), created_by="admin@example.test"),
        dict(_event("broken", "Broken marker"), created_by="archive:v1:"),
        dict(_event("future", "Future marker"), created_by="archive:v2:a-id:admin@example.test"),
    ]
    admin = synthetic_archive(monkeypatch, tmp_path, db, admin=True)
    for prefix in ("", "/c/fox-family"):
        page = admin.get(prefix + "/events").text
        missing = admin.get(prefix + "/events/missing")
        assert missing.status_code == 404
        for event in db.rows["life_events"]:
            allowed = event["id"] in {"legacy", "plain"}
            assert (event["title"] in page) == allowed
            result = admin.get(prefix + "/events/" + event["id"])
            if allowed:
                assert result.status_code == 200 and event["title"] in result.text
            else:
                assert result.status_code == 404 and result.content == missing.content


def test_fixture_without_auth_keeps_linked_events_only(monkeypatch, tmp_path):
    from app import auth, event_routes, main

    db = _EventDB()
    db.rows["life_events"] = [_event("empty", "Draft marker"), _event("linked", "Linked marker")]
    db.rows["event_photos"] = [dict(event_id="linked", photo_id="a_only")]
    visitor = synthetic_archive(monkeypatch, tmp_path, db)
    monkeypatch.setenv("RHODESLI_FIXTURE_DIR", str(tmp_path))
    for module in (auth, main, event_routes):
        monkeypatch.setattr(module, "is_auth_enabled", lambda: False)
    listing = visitor.get("/events")
    assert listing.status_code == 200 and "Linked marker" in listing.text
    assert "Draft marker" not in listing.text and 'data-testid="event-form"' not in listing.text
    assert visitor.get("/events/empty").status_code == 404
    assert "Linked marker" in visitor.get("/events/linked").text
    create = Mock()
    monkeypatch.setattr(event_routes, "create_event", create)
    assert visitor.post("/api/events", data={"title": "Denied", "event_type": "other"}).status_code in (401, 403, 404)
    create.assert_not_called()
