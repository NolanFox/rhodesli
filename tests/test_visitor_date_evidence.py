"""Documented dates, estimated dates and file dates are separate in visitor views."""

import pytest

from app import main, page_routes


ESTIMATE = {"estimated_decade": 1930, "best_year_estimate": 1936, "probable_range": [1932, 1941]}


def badge(monkeypatch, photo, estimate=None):
    monkeypatch.setattr(main, "_load_date_labels", lambda: {"sample": estimate} if estimate else {})
    return repr(main._build_photo_date_badge("sample", photo))


def test_photo_summary_keeps_asymmetric_bounds_and_review_status(monkeypatch):
    html = badge(monkeypatch, {"date_taken": "2013-11-09 12:30:00"}, {**ESTIMATE, "source": "human"})
    assert "1936" in html and "1932–1941" in html and "±" not in html
    assert "estimate" in html.lower() and "reviewed" in html.lower()
    assert "File timestamp" in html and "2013-11-09" in html


def test_documented_date_keeps_conflicting_estimate_visible(monkeypatch):
    html = badge(monkeypatch, {"date_taken": "June 1924", "date_taken_source": "human"}, ESTIMATE)
    assert "June 1924" in html and "1932–1941" in html and "disagree" in html.lower()
    assert "confidence" not in html


@pytest.mark.parametrize("raw", ["before 1920", "1920s", "1916–1920", "c. 1924"])
def test_literal_uncertainty_survives_display(monkeypatch, raw):
    html = badge(monkeypatch, {"date_taken": raw, "date_taken_source": "human"})
    assert raw in html and "confidence" not in html


def test_file_only_and_source_unknown_have_different_labels(monkeypatch):
    scan = badge(monkeypatch, {"exif_datetime": "2016-06-15 12:00:00"})
    unknown = badge(monkeypatch, {"date_taken": "2016-06-15"})
    assert "Date unknown" in scan and "File timestamp" in scan and "2016-06-15" in scan
    assert "Date unknown" in unknown and "unverified" in unknown.lower() and "File timestamp" not in unknown


def test_decade_only_keeps_its_precision_and_supplied_bounds(monkeypatch):
    html = badge(monkeypatch, {}, {"estimated_decade": "1920s", "probable_range": [1918, 1931]})
    assert "1920s" in html and "1918–1931" in html and "1920ss" not in html
    assert "1924" not in html and "1925" not in html


def test_timeline_filter_uses_documented_year_and_excludes_device_only():
    docs = [{"photo_id": "conflict", **ESTIMATE}, {"photo_id": "scan"}, {"photo_id": "range"}]
    cache = {
        "conflict": {"date_taken": "June 1924", "date_taken_source": "human"},
        "scan": {"date_taken": "2013-11-09 12:30:00"},
        "range": {"date_taken": "1916–1920"},
    }
    eligible = page_routes._timeline_eligible_photo_ids
    assert eligible(docs, cache) == {"conflict", "range"}
    assert eligible(docs, cache, start=1924, end=1924) == {"conflict"}
    assert eligible(docs, cache, start=1936, end=1936) == set()


def test_grid_facets_match_timeline_and_ignore_foreign_and_device_years(monkeypatch):
    from app.browse_routes import _apply_photo_dates

    cache = {
        "conflict": {"date_taken": "June 1924", "date_taken_source": "human"},
        "scan": {"date_taken": "2013-11-09 12:30:00"},
        "range": {"date_taken": "1916–1920"},
        "estimate": {},
        "legacy": {},
    }
    docs = [{"photo_id": "legacy", "best_year_estimate": 1943}]
    labels = {"conflict": ESTIMATE, "estimate": ESTIMATE, "elsewhere": {"best_year_estimate": 2005}}
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)

    def grid(decade=None):
        return _apply_photo_dates([{"photo_id": pid} for pid in cache], decade, docs)

    rows, counts = grid()
    assert counts == {1910: 1, 1920: 1, 1930: 1, 1940: 1}
    for decade, pid in [(1910, "range"), (1920, "conflict"), (1930, "estimate"), (1940, "legacy")]:
        matches, other_counts = grid(decade)
        assert other_counts == counts
        assert [card["photo_id"] for card in matches] == [pid]
    assert not grid(2010)[0]

    def order(sort):
        return [card["photo_id"] for card in page_routes._sort_photos(rows, sort)]

    assert order("oldest") == ["range", "conflict", "estimate", "legacy", "scan"]
    assert order("newest") == ["legacy", "estimate", "conflict", "range", "scan"]
