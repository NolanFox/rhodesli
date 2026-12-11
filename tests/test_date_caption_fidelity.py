"""Visitor captions keep their evidence when a result is filtered or refreshed."""

import re

import pytest
from fasthtml.common import to_xml

from app import main
from app.browse_routes import _apply_photo_dates
from app.components import photo_analysis
from app.tools_routes import _render_search_results


ESTIMATE = {"best_year_estimate": 1934, "estimated_decade": 1930, "probable_range": [1931, 1939]}


def test_index_only_print_keeps_capture_and_file_dates_separate(monkeypatch):
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "_load_search_index", lambda: [dict(photo_id="print", **ESTIMATE)])
    photo = {"exif_datetime": "2018-01-02 12:00:00"}
    overlay, confidence, _ = photo_analysis._get_date_badge("print", photo)
    summary = to_xml(photo_analysis._build_photo_date_badge("print", photo))
    for text in (overlay, summary):
        assert "1934" in text and "1931–1939" in text and "estimate" in text.lower()
    assert confidence is None and "confidence" not in summary
    assert "2018" not in overlay and "File timestamp" in summary and "2018-01-02" in summary


@pytest.mark.parametrize("fields", [{}, {"confidence": None}, {"confidence": "medium"}])
def test_analysis_and_refresh_only_show_supplied_confidence(monkeypatch, fields):
    label = {"date_estimation": {**ESTIMATE, **fields}}
    monkeypatch.setattr(main, "_load_date_labels", lambda: {"print": label})
    monkeypatch.setattr(main, "_load_search_index", lambda: [])
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {})
    assert photo_analysis._get_date_badge("print")[1] == fields.get("confidence")
    for section in (
        photo_analysis._build_ai_analysis_section("print"),
        photo_analysis._build_ai_sections_list("print", label),
    ):
        text = re.sub(r"<[^>]+>", " ", to_xml(section)).lower()
        assert "1931–1939" in text
        assert ("medium" in text) == bool(fields.get("confidence"))
        if not fields.get("confidence"):
            assert "confidence:" not in text


@pytest.mark.parametrize(
    "raw, decade, caption",
    [("April 1926", 1920, "April 1926"), ("1917–1921", 1910, "1917–1921"), (None, 1930, "1931–1939")],
)
def test_grid_and_search_display_the_caption_instead_of_the_sort_year(monkeypatch, raw, decade, caption):
    monkeypatch.setattr(main, "_photo_cache", {"print": {"date_taken": raw}})
    monkeypatch.setattr(main, "_load_date_labels", lambda: {"print": {"date_estimation": ESTIMATE}})
    cards, counts = _apply_photo_dates([{"photo_id": "print"}], decade, [])
    assert counts == {decade: 1}
    card = cards[0]
    assert caption in card["date_caption"]
    year = card["capture_date"].year
    item = {"photo_id": "print", "date_label": card["date_caption"], "date_estimate": year}
    text = to_xml(_render_search_results({"result_type": "photos", "items": [item]}, ""))
    assert caption in text and f"~{year}" not in text
