"""Capture-date provenance (photo-intel phase 2): scan/EXIF timestamps are never photo dates."""

from core.photo_dates import (
    DOCUMENTED,
    ESTIMATED,
    UNKNOWN,
    capture_year,
    date_taken_kind,
    device_timestamp,
    resolve_photo_date,
)

SCAN = {"date_taken": "2013-11-16 16:40:11"}
LABEL = {"best_year_estimate": 1978, "probable_range": [1976, 1982]}


def test_exif_timestamp_is_a_device_timestamp():
    assert date_taken_kind("2013-11-16 16:40:11") == "device_timestamp"
    assert date_taken_kind("2013:11:16 16:40:11") == "device_timestamp"
    assert date_taken_kind("2013-11-16T16:40") == "device_timestamp"


def test_human_entries_are_documented():
    for v in ("1945", "1945-06-15", "c. 1920", "June 1924"):
        assert date_taken_kind(v) == DOCUMENTED
    # explicit provenance wins even if the value looks like a timestamp
    assert date_taken_kind("1952-06-15 14:30:00", {"date_taken_source": "human"}) == DOCUMENTED
    assert date_taken_kind("") is None and date_taken_kind(None) is None


def test_scan_date_never_becomes_capture_year():
    """Regression: a 2010s scan date was used as the photo year when no estimate existed."""
    assert capture_year(SCAN, None) is None
    assert resolve_photo_date(SCAN, None).kind == UNKNOWN
    assert capture_year(SCAN, LABEL) == 1978
    assert device_timestamp(SCAN) == "2013-11-16 16:40:11"


def test_documented_date_beats_estimate_and_estimates_are_labelled():
    d = resolve_photo_date({"date_taken": "1924", "date_taken_source": "human"}, LABEL)
    assert d.kind == DOCUMENTED and d.year == 1924 and d.label == "1924"
    e = resolve_photo_date({}, LABEL)
    assert e.kind == ESTIMATED and e.is_estimate and (e.low, e.high) == (1976, 1982)
    assert "estimated" in e.label


def test_exif_datetime_field_is_reported_as_device_timestamp():
    assert device_timestamp({"exif_datetime": "2019-05-01 10:00:00"}) == "2019-05-01 10:00:00"
    assert capture_year({"exif_datetime": "2019-05-01 10:00:00"}, None) is None


def test_metadata_display_separates_scan_timestamp_from_date():
    from app.engagement_routes import _photo_metadata_display

    html = repr(_photo_metadata_display({"date_taken": "2013-11-16 16:40:11", "caption": "x"}))
    assert "Date: " not in html and "File timestamp" in html and "2013-11-16" in html
    html2 = repr(_photo_metadata_display({"date_taken": "1924", "date_taken_source": "human"}))
    assert "Date: " in html2 and "1924" in html2 and "File timestamp" not in html2



def test_person_confirmed_estimate_stays_an_estimate_with_its_range():
    """Audit verification regression: confirming an unchanged estimate sets source="human";
    that is a review, not documentary evidence."""
    d = resolve_photo_date({}, {"best_year_estimate": 1931, "probable_range": [1928, 1934], "source": "human"})
    assert d.kind == ESTIMATED and (d.low, d.high) == (1928, 1934) and "reviewed" in d.source
