"""Landmarks and date correction controls on synthetic archive pages."""

from unittest.mock import Mock

import pytest
from bs4 import BeautifulSoup
from fasthtml.common import to_xml


@pytest.mark.parametrize(
    "path,first_control",
    [
        ("/", "#hero a"),
        ("/c/rhodes/", "#hero a"),
        ("/c/prints/", '[data-testid="upload-cta"]'),
        ("/c/prints/tools/search", 'input[name="q"]'),
        ("/c/prints/timeline?context=off", '[data-testid="person-filter"]'),
    ],
)
def test_archive_skip_target(client, auth_enabled, no_user, monkeypatch, path, first_control):
    from app import event_routes, main, supabase_data

    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: dict(id=slug, slug=slug, name="Prints"))
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda community: set())
    monkeypatch.setattr(main, "_get_community_identity_ids", lambda community: set())
    monkeypatch.setattr(supabase_data, "load_communities", list)
    monkeypatch.setattr(main, "_get_featured_photos", lambda limit: [])
    monkeypatch.setattr(
        main, "_compute_landing_stats", lambda: dict(photo_count=0, named_count=0, total_faces=0, needs_help=0)
    )
    registry = Mock()
    registry.list_identities.return_value = []
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: None)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", {})
    monkeypatch.setattr(main, "get_crop_files", set)
    monkeypatch.setattr(main, "_load_search_index", list)
    monkeypatch.setattr(main, "_load_date_labels", dict)
    monkeypatch.setattr(event_routes, "list_events", list)

    response = client.get(path)
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")
    (target,) = page.select("#main-content")
    assert target.name == "main" and target["tabindex"] == "-1"
    assert target.h1 and not target.nav
    if path != "/c/prints/":
        assert target.find_previous("nav")
    first = target.select_one("a[href], button, input, select, textarea")
    assert first is not None and first is target.select_one(first_control)


@pytest.mark.parametrize("prefix", ["", "/c/prints"])
def test_date_correction_disclosure(monkeypatch, prefix):
    from app import main

    monkeypatch.setattr(main, "_load_date_labels", lambda: {"sample": {"best_year_estimate": 1920}})
    monkeypatch.setattr(main, "_load_search_index", list)
    monkeypatch.setattr(main, "_load_photo_locations", dict)
    section = main._build_ai_analysis_section("sample", nav_prefix=prefix)
    page = BeautifulSoup(to_xml(section), "html.parser")
    opener = page.select_one('button[aria-label="Correct this date"]')
    assert opener["type"] == "button" and opener["aria-expanded"] == "false"
    panel = page.find(id=opener["aria-controls"])
    assert "hidden" in panel["class"]
    assert panel.form["action"] == panel.form["hx-post"] == f"{prefix}/api/photo/sample/correct-date"
    assert panel.label["for"] == panel.select_one('input[name="correction_year"]')["id"]
    assert panel.select_one('button[type="button"]').get_text(strip=True) == "Cancel"
