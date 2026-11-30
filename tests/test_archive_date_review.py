"""Accepted dates survive aliasing, failure, and new model proposals."""

import json
from unittest.mock import Mock

import pytest

from app import main
from app.date_review import DateReviewConflict, date_review_context
from core.photo_registry import PhotoRegistry


def _proposal(year=1928):
    return {"estimated_decade": year // 10 * 10, "best_year_estimate": year, "source": "gemini"}


@pytest.fixture
def reviewed_photo(monkeypatch):
    canonical = "inbox_fixture_review_photo"
    filename = "fixture-review.jpg"
    alias = main.generate_photo_id(filename)
    registry = PhotoRegistry()
    registry.register_photo(canonical, "raw_photos/" + filename)
    monkeypatch.setattr(main, "load_photo_registry", lambda: registry)
    return canonical, alias


def test_effective_date_wins_over_later_model_proposals_and_stale_search_index(monkeypatch, tmp_path, reviewed_photo):
    canonical, alias = reviewed_photo
    active_model = {canonical: _proposal(), alias: _proposal(1947)}
    reviewed = {**_proposal(1934), "source": "human", "probable_range": [1932, 1936], "confidence": "high"}
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr("app.supabase_data.load_date_labels_from_supabase", lambda: dict(active_model))
    monkeypatch.setattr("app.date_review.load_archive_date_reviews", lambda: {canonical: reviewed})
    (tmp_path / "photo_search_index.json").write_text(
        json.dumps({"documents": [{"photo_id": canonical, **_proposal()}]})
    )

    assert main._load_date_labels()[alias] == reviewed
    active_model[canonical] = _proposal(1955)
    main._date_labels_cache = None
    main._search_index_cache = None
    assert main._load_date_labels()[canonical] == reviewed
    assert main._load_date_labels()[alias] == reviewed
    assert main._load_search_index()[0]["best_year_estimate"] == 1934
    assert active_model[canonical]["source"] == "gemini"


@pytest.mark.parametrize("problem,status", ((DateReviewConflict(), 409), (ConnectionError(), 503)))
def test_postgres_review_failure_leaves_label_unverified(
    client, auth_enabled, admin_user, reviewed_photo, monkeypatch, problem, status
):
    _, alias = reviewed_photo
    label = _proposal()
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_load_date_labels", lambda: {alias: label})
    save = Mock(side_effect=problem)
    monkeypatch.setattr("app.date_review.record_archive_date_review", save)

    response = client.post(f"/api/photo/{alias}/confirm-date", data={"review_context": date_review_context(label)})

    assert response.status_code == status
    assert "Confirmed" not in response.text
    assert label == _proposal()


def test_postgres_correction_records_canonical_photo_and_the_displayed_proposal(
    client, auth_enabled, admin_user, reviewed_photo, monkeypatch
):
    canonical, alias = reviewed_photo
    label = _proposal()
    context = date_review_context(label)
    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "_load_date_labels", lambda: {alias: label})
    save = Mock(return_value={**_proposal(1934), "source": "human"})
    monkeypatch.setattr("app.date_review.record_archive_date_review", save)

    response = client.post(
        f"/api/photo/{alias}/correct-date", data={"correction_year": 1934, "review_context": context}
    )

    assert response.status_code == 200
    assert "Verified" in response.text
    assert save.call_args.args[:4] == (canonical, alias, context, 1934)
    assert save.call_args.args[4]
    assert label["source"] == "human"
