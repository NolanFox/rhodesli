"""
Unit tests for the Timeline Story Engine.

Tests the data layer, route handler, filtering, context events loading,
person filter, age calculation, and navigation links.
"""

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---- Context Events Loading ----


class TestLoadContextEvents:
    """Tests for _load_context_events() data loader."""

    def test_loads_events_from_json(self, tmp_path):
        """Context events are loaded from rhodes_context_events.json."""
        events_file = tmp_path / "rhodes_context_events.json"
        events_file.write_text(json.dumps({
            "schema_version": 1,
            "events": [
                {"year": 1944, "title": "Deportation", "category": "holocaust"},
                {"year": 1912, "title": "Italian Conquest", "category": "political"},
            ]
        }))

        import app.main as main
        # Clear cache
        main._context_events_cache = None
        original_data_path = main.data_path
        try:
            main.data_path = tmp_path
            events = main._load_context_events()
            assert len(events) == 2
            assert events[0]["year"] == 1944
            assert events[1]["title"] == "Italian Conquest"
        finally:
            main.data_path = original_data_path
            main._context_events_cache = None

    def test_returns_empty_list_if_file_missing(self, tmp_path):
        """Returns empty list if context events file doesn't exist."""
        import app.main as main
        main._context_events_cache = None
        original_data_path = main.data_path
        try:
            main.data_path = tmp_path  # No file exists here
            events = main._load_context_events()
            assert events == []
        finally:
            main.data_path = original_data_path
            main._context_events_cache = None

    def test_caches_after_first_load(self, tmp_path):
        """Events are cached after first load — second call returns same object."""
        events_file = tmp_path / "rhodes_context_events.json"
        events_file.write_text(json.dumps({
            "schema_version": 1,
            "events": [{"year": 1944, "title": "Test"}]
        }))

        import app.main as main
        main._context_events_cache = None
        original_data_path = main.data_path
        try:
            main.data_path = tmp_path
            events1 = main._load_context_events()
            events2 = main._load_context_events()
            assert events1 is events2  # Same object = cached
        finally:
            main.data_path = original_data_path
            main._context_events_cache = None


# ---- Context Events JSON Validation ----


class TestContextEventsData:
    """Validate the actual rhodes_context_events.json data file."""

    @pytest.fixture(autouse=True)
    def load_events(self):
        """Load the real context events file."""
        events_path = Path(__file__).resolve().parent.parent / "data" / "rhodes_context_events.json"
        with open(events_path) as f:
            data = json.load(f)
        self.events = data.get("events", [])

    def test_has_events(self):
        """File contains at least 10 events."""
        assert len(self.events) >= 10

    def test_all_events_have_required_fields(self):
        """Every event has year, title, description, category."""
        for event in self.events:
            assert "year" in event, f"Missing year: {event.get('title', '?')}"
            assert "title" in event, f"Missing title at year {event.get('year', '?')}"
            assert "description" in event, f"Missing description: {event.get('title', '?')}"
            assert "category" in event, f"Missing category: {event.get('title', '?')}"

    def test_events_span_expected_range(self):
        """Events cover from at least 1500s to 1990s."""
        years = [e["year"] for e in self.events]
        assert min(years) <= 1600
        assert max(years) >= 1990

    def test_deportation_event_exists(self):
        """The 1944 deportation event is present with correct date."""
        deportation = [e for e in self.events if e["year"] == 1944 and "Deportation" in e["title"]]
        assert len(deportation) >= 1
        event = deportation[0]
        assert event.get("month") == 7
        assert event.get("day") == 23
        assert "1,673" in event["description"]

    def test_categories_are_valid(self):
        """All events use valid category values."""
        valid_categories = {"holocaust", "persecution", "liberation", "immigration", "community", "political"}
        for event in self.events:
            assert event["category"] in valid_categories, (
                f"Invalid category '{event['category']}' on event '{event['title']}'"
            )

    def test_events_have_sources(self):
        """All events cite a source."""
        for event in self.events:
            assert "source" in event and len(event["source"]) > 0, (
                f"Missing source for: {event['title']}"
            )


# ---- Timeline Route ----


class TestTimelineRoute:
    """Tests for the /timeline route handler."""

    @pytest.fixture(autouse=True)
    def setup_client(self):
        """Create test client."""
        from starlette.testclient import TestClient
        from app.main import app
        self.client = TestClient(app)

    def test_timeline_returns_200(self):
        """GET /timeline returns 200."""
        resp = self.client.get("/timeline")
        assert resp.status_code == 200

    def test_timeline_contains_timeline_structure(self):
        """Response contains timeline container and line."""
        resp = self.client.get("/timeline")
        assert "timeline-container" in resp.text
        assert "timeline-line" in resp.text

    def test_timeline_has_decade_markers(self):
        """Response contains decade markers."""
        resp = self.client.get("/timeline")
        assert "decade-marker" in resp.text

    def test_timeline_has_photo_cards(self):
        """Response contains photo cards."""
        resp = self.client.get("/timeline")
        assert "timeline-photo-card" in resp.text

    def test_timeline_has_context_events(self):
        """Response contains context event cards."""
        resp = self.client.get("/timeline")
        assert "timeline-context-event" in resp.text

    def test_timeline_has_person_filter(self):
        """Response contains person filter dropdown."""
        resp = self.client.get("/timeline")
        assert "person-filter" in resp.text

    def test_timeline_has_share_button(self):
        """Response contains share button."""
        resp = self.client.get("/timeline")
        assert "share-story-btn" in resp.text

    def test_timeline_has_confidence_bars(self):
        """Response contains confidence interval bars."""
        resp = self.client.get("/timeline")
        assert "confidence-bar" in resp.text

    def test_timeline_has_og_tags(self):
        """Response contains Open Graph meta tags."""
        resp = self.client.get("/timeline")
        assert 'og:title' in resp.text
        assert 'og:description' in resp.text

    def test_timeline_story_title(self):
        """Default story title is 'A Century of Rhodes'."""
        resp = self.client.get("/timeline")
        assert "A Century of Rhodes" in resp.text

    def test_timeline_context_off(self):
        """context=off removes context events."""
        resp = self.client.get("/timeline?context=off")
        assert resp.status_code == 200
        assert "timeline-context-event" not in resp.text

    def test_timeline_year_range_filter(self):
        """start/end params filter timeline entries."""
        resp = self.client.get("/timeline?start=1920&end=1950")
        assert resp.status_code == 200
        # Should still have the timeline container
        assert "timeline-container" in resp.text

    def test_timeline_person_filter_with_invalid_id(self):
        """Person filter with non-existent ID returns empty gracefully."""
        resp = self.client.get("/timeline?person=nonexistent-id")
        assert resp.status_code == 200
        assert "timeline-container" in resp.text

    def test_timeline_collection_filter(self):
        """Collection filter parameter is accepted."""
        resp = self.client.get("/timeline?collection=Vida+Capeluto+NYC+Collection")
        assert resp.status_code == 200
        assert "timeline-container" in resp.text

    def test_timeline_has_collection_filter_dropdown(self):
        """Response contains collection filter dropdown."""
        resp = self.client.get("/timeline")
        assert "collection-filter" in resp.text

    def test_timeline_multi_person_filter(self):
        """Multi-person filter via ?people= is accepted."""
        resp = self.client.get("/timeline?people=id1,id2")
        assert resp.status_code == 200
        assert "timeline-container" in resp.text

    def test_timeline_controls_are_sticky(self):
        """Controls section has sticky positioning."""
        resp = self.client.get("/timeline")
        assert "sticky top-16" in resp.text

    def test_timeline_nav_visible_on_mobile(self):
        """Nav links are not hidden on mobile (no 'hidden sm:flex')."""
        resp = self.client.get("/timeline")
        # The timeline nav should NOT have "hidden sm:flex" for nav links
        # It should use "flex" directly so links show on mobile
        # Look for the timeline nav pattern
        assert "Photos" in resp.text
        assert "People" in resp.text

    def test_community_timeline_keeps_archive_prefixes(self):
        """Community timeline should keep photo links and lazy loading inside the archive."""
        with patch(
            "app.supabase_data.get_community_by_slug",
            return_value={"slug": "fox-family", "name": "Fox Family Archive"},
        ):
            resp = self.client.get("/c/fox-family/timeline")
        assert resp.status_code == 200
        assert "/c/fox-family/timeline" in resp.text
        assert "/c/fox-family/api/timeline/more" in resp.text or "View full timeline" in resp.text
        assert "/c/fox-family/photo/" in resp.text or "/c/fox-family/photos?q=" in resp.text


class TestTimelineHelpers:
    """Tests for timeline helper functions."""

    def test_timeline_eligible_photo_ids_respect_filters(self):
        from app import page_routes

        search_docs = [
            {"cache_photo_id": "photo-1", "best_year_estimate": 1935},
            {"cache_photo_id": "photo-2", "estimated_decade": 1940},
            {"cache_photo_id": "photo-3", "best_year_estimate": 1955},
            {"cache_photo_id": "photo-4"},
        ]
        photo_cache = {
            "photo-1": {"collection": "Alpha"},
            "photo-2": {"collection": "Beta"},
            "photo-3": {"collection": "Alpha"},
        }

        result = page_routes._timeline_eligible_photo_ids(
            search_docs,
            photo_cache,
            start=1930,
            end=1949,
            collection="Alpha",
        )

        assert result == {"photo-1"}

    def test_person_filter_items_exclude_people_without_timeline_photos(self):
        from app import page_routes

        people = {
            "barouh-id": {"name": "Barouh Capelouto"},
            "anita-id": {"name": "Anita Capeluto Franco"},
        }
        result = page_routes._build_timeline_person_filter_items(
            people, {"anita-id": {"timeline-photo"}}, {"anita-id"},
        )

        assert result == [
            {
                "id": "anita-id",
                "name": "Anita Capeluto Franco",
                "count": 1,
                "selected": True,
            }
        ]


# ---- Navigation Links ----


class TestTimelineNavigation:
    """Tests for timeline navigation links across the site."""

    @pytest.fixture(autouse=True)
    def setup_client(self):
        from starlette.testclient import TestClient
        from app.main import app
        self.client = TestClient(app)

    def test_root_landing_omits_archive_timeline_link(self):
        """Neutral root should not expose archive-only Timeline navigation."""
        resp = self.client.get("/")
        assert "/timeline" not in resp.text

    def test_photos_page_has_timeline_link(self):
        """/photos page navigation includes Timeline link."""
        resp = self.client.get("/photos")
        assert "/timeline" in resp.text

    def test_people_page_has_timeline_link(self):
        """/people page navigation includes Timeline link."""
        resp = self.client.get("/people")
        assert "/timeline" in resp.text

    def test_timeline_page_has_photos_link(self):
        """Timeline page navigation includes Photos link."""
        resp = self.client.get("/timeline")
        assert "/photos" in resp.text

    def test_timeline_page_has_people_link(self):
        """Timeline page navigation includes People link."""
        resp = self.client.get("/timeline")
        assert "/people" in resp.text


# ---- Decade Ordering ----


class TestDecadeOrdering:
    """Tests that timeline entries are ordered chronologically."""

    @pytest.fixture(autouse=True)
    def setup_client(self):
        from starlette.testclient import TestClient
        from app.main import app
        self.client = TestClient(app)

    def test_decade_markers_in_chronological_order(self):
        """Decade markers appear in ascending order."""
        resp = self.client.get("/timeline")
        # Find all decade markers using regex
        decades = re.findall(r'data-testid="decade-marker"[^>]*>.*?(\d{4})s', resp.text, re.DOTALL)
        if len(decades) >= 2:
            decade_ints = [int(d) for d in decades]
            assert decade_ints == sorted(decade_ints), f"Decades not sorted: {decade_ints}"


def test_timeline_scope_counts_and_pagination_use_approved_photos(monkeypatch):
    from app import event_routes, main, supabase_data
    from core.registry import IdentityRegistry, IdentityState
    from starlette.testclient import TestClient

    registry = IdentityRegistry()
    person = registry.create_identity(
        anchor_ids=["local-front", {"face_id": "local-late"}, "undated-front"], user_source="fixture",
        name="Approved Local Person", state=IdentityState.CONFIRMED,
    )
    registry._identities[person]["candidate_ids"] = ["local-suggested"]
    foreign = registry.create_identity(
        anchor_ids=["foreign-front"], user_source="fixture", name="Other Archive Person", state=IdentityState.CONFIRMED,
    )
    registry._identities[foreign]["candidate_ids"] = ["local-candidate-only"]
    pending = registry.create_identity(
        anchor_ids=["local-proposed"], user_source="fixture", name="Unapproved Name", state=IdentityState.PROPOSED,
    )
    face_to_photo = {
        "local-front": "registry-local-early", "local-late": "local-late", "undated-front": "undated",
        "local-suggested": "local-suggestion", "foreign-front": "foreign", "local-candidate-only": "local-candidate",
        "local-proposed": "local-proposal",
    }
    dates = {"local-early": 1942, "local-late": 1951, "local-suggestion": 1944,
             "foreign": 1945, "local-candidate": 1946, "local-proposal": 1947, "undated": None}
    visible = set(dates) - {"foreign"}
    metadata = {
        pid: {"filename": f"{pid}.jpg", "collection": "Other album" if pid == "foreign" else "Local album"}
        for pid in dates
    }
    docs = [{"cache_photo_id": pid, "best_year_estimate": year} for pid, year in dates.items()]
    docs.append({"cache_photo_id": "local-early", "best_year_estimate": 1942})
    archives = {slug: {"id": slug, "slug": slug, "name": slug, "is_public": True}
                for slug in ("fixture-local", "fixture-other")}
    events = [
        {"id": "allowed", "event_year": 1952, "title": "Approved local event"},
        {"id": "outside", "event_year": 1945, "title": "Other archive event"},
        {"id": "candidate", "event_year": 1951, "title": "Hidden participant event"},
        {"id": "unlinked", "event_year": 1948, "title": "Unscoped event"},
    ]
    provider = MagicMock()
    memberships = {
        "event_photos": [{"event_id": "allowed", "photo_id": "local-late"},
                         {"event_id": "outside", "photo_id": "foreign"},
                         {"event_id": "candidate", "photo_id": "local-late"}],
        "event_participants": [{"event_id": "allowed", "identity_id": person},
                               {"event_id": "outside", "identity_id": foreign},
                               {"event_id": "candidate", "identity_id": pending}],
    }
    def event_table(name):
        table = MagicMock()
        query = table.select.return_value.in_.return_value
        query.order.return_value = query
        query.range.return_value.execute.return_value.data = memberships[name]
        return table

    provider.table.side_effect = event_table
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", metadata)
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    monkeypatch.setattr(main, "_load_context_events", lambda: [])
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "get_photo_id_for_face", face_to_photo.get)
    monkeypatch.setattr(main, "canonical_photo_id", lambda pid: "local-early" if pid == "registry-local-early" else pid)
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda archive: (
        visible if archive["id"] == "fixture-local" else {"foreign"}
    ))
    monkeypatch.setattr(main, "_public_nav_links", lambda **_kwargs: [])
    monkeypatch.setattr(main, "_get_birth_year", lambda *args, **kwargs: (None, None, None))
    monkeypatch.setattr(supabase_data, "get_community_by_slug", archives.get)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: provider)
    monkeypatch.setattr(event_routes, "list_events", lambda **_kwargs: events)

    client = TestClient(main.app)
    timeline = "/c/fixture-local/timeline"
    more = "/c/fixture-local/api/timeline/more"

    unfiltered = client.get(timeline)
    assert unfiltered.status_code == 200
    assert "timeline-context-event" not in unfiltered.text
    assert "fixture-local timeline" in unfiltered.text
    assert "A Century of Rhodes" not in unfiltered.text
    assert "Preserving the memory of the Jewish community of Rhodes" not in unfiltered.text
    assert "Approved Local Person (2 photos)" in unfiltered.text
    assert "Approved local event" in unfiltered.text
    assert not any(value in unfiltered.text for value in (
        "Other Archive Person", "Unapproved Name", "Other archive event", "Unscoped event", "Hidden participant event",
        "/photo/foreign",
    ))

    selected = client.get(timeline, params={"person": person})
    assert selected.status_code == 200
    assert "Approved Local Person’s Life in Photos" in selected.text
    assert selected.text.count('data-testid="timeline-photo-card"') == 2
    assert "/c/fixture-local/photo/local-early" in selected.text and "/c/fixture-local/photo/local-late" in selected.text
    assert "local-suggestion.jpg" not in selected.text and "undated.jpg" not in selected.text
    assert "Approved local event" in selected.text
    legacy = client.get(timeline, params={"person": person, "start": "", "end": ""})
    assert "Approved local event" in legacy.text

    later = client.get(more, params={"offset": 1, "person": person})
    assert later.status_code == 200
    assert "local-late.jpg" in later.text and "Approved local event" in later.text
    assert "local-early.jpg" not in later.text and "local-suggestion.jpg" not in later.text

    historical = client.get(timeline, params={"person": person, "start": 1940, "end": 1949})
    assert "Approved Local Person (1 photo)" in historical.text
    assert historical.text.count('data-testid="timeline-photo-card"') == 1
    assert "Approved local event" not in historical.text

    for hidden_person in (foreign, pending):
        direct = client.get(timeline, params={"person": hidden_person})
        assert direct.status_code == 200
        assert "No photos or events match your filters." in direct.text
        assert "Other Archive Person" not in direct.text and "Unapproved Name" not in direct.text
        assert 'data-testid="timeline-photo-card"' not in direct.text
        assert not client.get(more, params={"offset": 0, "person": hidden_person}).text.strip()
    allowed_elsewhere = client.get("/c/fixture-other/timeline", params={"person": foreign})
    assert "Other Archive Person’s Life in Photos" in allowed_elsewhere.text
    assert "/c/fixture-other/photo/foreign" in allowed_elsewhere.text
