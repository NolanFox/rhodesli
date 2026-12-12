"""The print and Estimate lookup, grid and timeline agree on one date per visible print."""

from copy import deepcopy

import pytest

from app import main, page_routes
from app.browse_routes import _apply_photo_dates
from app.components.photo_analysis import _indexed_photo_date, _print_date


def _dates(monkeypatch, docs, *, registry_ids=("print",), labels=None, photo=None):
    photo, labels = photo or {}, labels or {}
    original = deepcopy((docs, labels, photo))
    cache = {"print": photo}
    rows = {"print": set(registry_ids)}
    aliases = {key: "print" for key in registry_ids if key != "print"}
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_photo_id_aliases", aliases)
    monkeypatch.setattr(main, "_cache_registry_rows", lambda: rows)
    monkeypatch.setattr(main, "_load_search_index", lambda: docs)
    monkeypatch.setattr(main, "_load_date_labels", lambda: labels)

    date, label = _print_date("print", photo, labels)
    for alias in aliases:
        assert _print_date(alias, photo, labels)[0] == date
    cards, counts = _apply_photo_dates([{"photo_id": "print"}], None)
    assert cards[0]["capture_date"] == date
    assert counts == ({date.year // 10 * 10: 1} if date.year else {})
    timeline = page_routes._timeline_photo_documents(docs, cache, set(registry_ids), rows)
    assert len(timeline) == 1
    assert _indexed_photo_date(timeline[0], photo, labels)[0] == date
    assert (docs, labels, photo) == original
    return date, label


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "sparse", [{}, {"best_year_estimate": None}, {"best_year_estimate": "?"}, {"estimated_decade": 1930}]
)
def test_only_precise_estimate_survives_sparse_duplicate(monkeypatch, reverse, sparse):
    dated = dict(photo_id="print", best_year_estimate=1936, probable_range=[1932, 1941])
    docs = [dated, dict(photo_id="print", **sparse)]
    date, _ = _dates(monkeypatch, docs[::-1] if reverse else docs)
    assert (date.year, date.low, date.high) == (1936, 1932, 1941)


def test_conflicting_estimates_keep_last_year_without_borrowing_bounds_or_confidence(monkeypatch):
    docs = [
        dict(photo_id="print", best_year_estimate=1936, probable_range=[1932, 1941], confidence="high"),
        dict(photo_id="print", best_year_estimate=1957),
    ]
    date, label = _dates(monkeypatch, docs)
    assert (date.year, date.low, date.high) == (1957, None, None)
    assert not label.get("confidence")
    assert any("1936" in note for note in date.conflicts)


def test_registered_alias_only_and_unrelated_index_row(monkeypatch):
    docs = [
        dict(photo_id="alias", cache_photo_id="print", best_year_estimate=1936),
        dict(photo_id="unrelated", cache_photo_id="print", best_year_estimate=1982),
    ]
    date, _ = _dates(monkeypatch, docs, registry_ids=("alias",))
    assert date.year == 1936 and not date.conflicts


def test_current_label_wins_even_if_a_different_local_row_has_the_index_year(monkeypatch):
    docs = [dict(photo_id="print", best_year_estimate=1936)]
    labels = {"alias": {"best_year_estimate": 1944}, "print": {"best_year_estimate": None}}
    date, _ = _dates(monkeypatch, docs, registry_ids=("print", "alias"), labels=labels)
    assert date.year == 1944


def test_missing_index_and_nested_label_do_not_override_documented_date(monkeypatch):
    labels = {"alias": {"date_estimation": {"best_year_estimate": 1944, "probable_range": [1940, 1949]}}}
    date, _ = _dates(monkeypatch, [], registry_ids=("alias",), labels=labels)
    assert (date.year, date.low, date.high) == (1944, 1940, 1949)
    photo = {"date_taken": "June 1924", "date_taken_source": "human"}
    date, _ = _dates(monkeypatch, [], registry_ids=("alias",), labels=labels, photo=photo)
    assert date.label == "June 1924" and date.conflicts


def test_split_registration_cannot_supply_a_timeline_date():
    docs = [dict(photo_id="alias", cache_photo_id="print", best_year_estimate=1936)]
    rows = {"print": {"alias", "print"}}
    for scope in ({"alias"}, {"print"}):
        assert not page_routes._timeline_photo_documents(docs, ["print"], scope, rows)
