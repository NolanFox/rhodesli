"""A search record cannot borrow another archive's display key to supply evidence."""

import pytest

from app import main
from tests.test_archive_contract_people import _EmptyDB, synthetic_archive


@pytest.fixture
def archive(monkeypatch, tmp_path):
    client = synthetic_archive(monkeypatch, tmp_path, _EmptyDB())
    docs = [
        {
            "photo_id": "a_only",
            "cache_photo_id": "b_only",
            "best_year_estimate": 1881,
            "controlled_tags": ["foreign"],
            "searchable_text": "Foreign scene.",
        },
        {
            "photo_id": "b_only",
            "best_year_estimate": 1936,
            "estimated_decade": 1930,
            "controlled_tags": ["local"],
            "searchable_text": "Local scene.",
        },
    ]
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    monkeypatch.setattr(main, "_load_date_labels", lambda: {"b_only": {"confidence": "medium"}})
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {})
    return client


@pytest.mark.parametrize("path", ["/photos", "/api/photos/more"])
def test_grid_scopes_search_before_resolving_decades(archive, path):
    url = "/c/fox-family" + path
    main._load_search_index().reverse()  # Stale row last, to catch an unfiltered ID dictionary.
    result = archive.get(url, params={"page": 1, "decade": 1930, "search_q": "Local", "tag": "local"})
    assert result.status_code == 200
    assert "/c/fox-family/photo/b_only" in result.text and "1936" in result.text
    assert "1881" not in result.text and "foreign (1)" not in result.text
    if path == "/photos":
        assert "1930s (1)" in result.text and "local (1)" in result.text
    for params in ({"decade": 1880}, {"search_q": "Foreign"}, {"tag": "foreign"}):
        denied = archive.get(url, params={"page": 1, **params})
        assert denied.status_code == 200
        assert "/photo/b_only" not in denied.text


@pytest.mark.parametrize("path", ["/photos", "/api/photos/more", "/timeline", "/api/timeline/more"])
def test_documented_date_wins_after_membership_and_search(archive, path):
    main._photo_cache["b_only"].update(date_taken="June 1924", date_taken_source="human")
    params = {"start": 1924, "end": 1924, "offset": 0} if "timeline" in path else {"decade": 1920, "page": 1}
    result = archive.get("/c/fox-family" + path, params=params)
    assert result.status_code == 200
    assert "June 1924" in result.text and result.text.count('href="/c/fox-family/photo/b_only"') == 1
    assert "1881" not in result.text and "1930s (1)" not in result.text


@pytest.mark.parametrize("path", ["/photo/b_only", "/api/photo/b_only/ai-sections"])
def test_photo_evidence_rejects_mismatched_search_owner(archive, path):
    result = archive.get("/c/fox-family" + path)
    assert result.status_code == 200
    assert "Foreign scene." not in result.text
    assert "Local scene." in result.text
    if path == "/photo/b_only":
        assert 'href="/c/fox-family/photos?tag=local"' in result.text
        assert 'hx-get="/c/fox-family/api/photo/b_only/ai-sections"' in result.text
