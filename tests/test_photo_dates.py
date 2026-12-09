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


# --- phase-2 recovery: provenance and uncertainty semantics -------------------------

from core.photo_dates import parse_documented_range  # noqa: E402


def test_untagged_digital_era_date_is_unverified_not_documented():
    assert date_taken_kind("2001-05-03") == "unverified"
    d = resolve_photo_date({"date_taken": "2001-05-03"}, None)
    assert d.kind == UNKNOWN and d.year is None and d.conflicts and "unverified" in d.conflicts[0]
    e = resolve_photo_date({"date_taken": "2001-05-03"}, LABEL)
    assert e.kind == ESTIMATED and e.year == 1978 and e.conflicts  # note preserved alongside the estimate
    # pre-digital untagged dates and explicit person entries stay documented
    assert date_taken_kind("1952-06-15") == DOCUMENTED
    assert date_taken_kind("2001-05-03", {"date_taken_source": "human"}) == DOCUMENTED


def test_documented_ranges_keep_their_uncertainty():
    assert parse_documented_range("c. 1920") == (1920, 1918, 1922)
    assert parse_documented_range("1920s") == (1925, 1920, 1929)
    assert parse_documented_range("1920-1925") == (1922, 1920, 1925)
    assert parse_documented_range("before 1930") == (1930, None, 1930)
    assert parse_documented_range("after 1930") == (1930, 1930, None)
    assert parse_documented_range("June 1924") == (1924, 1924, 1924)
    d = resolve_photo_date({"date_taken": "1920s", "date_taken_source": "human"}, None)
    assert (d.kind, d.year, d.low, d.high) == (DOCUMENTED, 1925, 1920, 1929)


def test_decade_only_and_rangeless_estimates_are_not_dropped():
    d = resolve_photo_date({}, {"estimated_decade": 1930})
    assert (d.kind, d.low, d.high) == (ESTIMATED, 1930, 1939) and "decade" in d.label
    r = resolve_photo_date({}, {"best_year_estimate": 1950})
    assert r.kind == ESTIMATED and (r.low, r.high) == (None, None) and "range not given" in r.label


def test_documented_estimate_conflict_is_preserved():
    d = resolve_photo_date({"date_taken": "1924", "date_taken_source": "human"},
                           {"best_year_estimate": 1955, "probable_range": [1950, 1960]})
    assert d.kind == DOCUMENTED and d.year == 1924 and d.conflicts and "1950-1960" in d.conflicts[0]
    ok = resolve_photo_date({"date_taken": "c. 1952", "date_taken_source": "human"},
                            {"best_year_estimate": 1955, "probable_range": [1950, 1960]})
    assert ok.conflicts == ()


def test_unverified_value_is_displayed_as_recorded_not_as_the_photo_date():
    from app.engagement_routes import _photo_metadata_display

    html = repr(_photo_metadata_display({"date_taken": "2001-05-03"}))
    assert "Recorded date" in html and "2001-05-03" in html and "Date: " not in html


def test_every_snapshot_timestamp_style_is_a_device_timestamp():
    """Audit regression: 14 snapshot values use "2013/09/28 17-17-35" and were treated as documented."""
    for v in ("2013/09/28 17-17-35", "2013:11:16 16:40:11", "2013-11-16T16:40", "2013.11.16 16.40.11"):
        assert date_taken_kind(v) == "device_timestamp", v
    assert capture_year({"date_taken": "2013/09/28 17-17-35"}, None) is None


# --- Verifier findings on ebfce0b0 (photo-intel phase 3) ---------------------------------------
import pytest  # noqa: E402

from core.photo_dates import age_year, capture_year, date_taken_kind, parse_documented_range, resolve_photo_date  # noqa: E402


@pytest.mark.parametrize("raw", ["2013.11.09", "2013-11-09\t15:16:41", "2013-11-09   15:16", "2013:11:09"])
def test_digital_era_clock_formats_never_become_a_capture_year(raw):
    assert date_taken_kind(raw) in ("device_timestamp", "unverified")
    assert capture_year({"date_taken": raw}, None) is None


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("before the 1930s", (1929, None, 1929)),
        ("after the 1930s", (1940, 1940, None)),
        ("by the 1930s", (1939, None, 1939)),
        ("since the 1930s", (1930, 1930, None)),
        ("the 1930s", (1935, 1930, 1939)),
    ],
)
def test_decade_with_qualifier_keeps_its_direction(raw, expected):
    assert parse_documented_range(raw) == expected


def test_decade_estimate_keeps_supplied_range():
    d = resolve_photo_date({}, {"estimated_decade": "1920s", "probable_range": [1918, 1931]})
    assert (d.low, d.high) == (1918, 1931) and "1918-1931" in d.label


@pytest.mark.parametrize("bad", [{"probable_range": {"a": 1}, "best_year_estimate": 1930}, "not a dict", {"probable_range": [1, "x"]}])
def test_malformed_estimate_never_hides_a_documented_date(bad):
    d = resolve_photo_date({"date_taken": "1925", "date_taken_source": "human"}, bad)
    assert d.kind == "documented" and d.year == 1925


@pytest.mark.parametrize(
    "meta,label,expected",
    [
        ({"date_taken": "1925", "date_taken_source": "human"}, None, 1925),
        ({"date_taken": "c. 1920"}, None, 1920),
        ({"date_taken": "1920s"}, None, None),  # decade: no exact age
        ({"date_taken": "before 1930"}, None, None),  # open-ended: no age
        ({}, {"estimated_decade": "1920s"}, None),  # decade-only estimate: no training label
        ({}, {"best_year_estimate": 1925, "probable_range": [1920, 1930]}, 1925),
        ({"date_taken": "2013-11-09 15:16:41"}, None, None),  # scan timestamp
    ],
)
def test_age_year_only_for_precise_enough_dates(meta, label, expected):
    assert age_year(meta, label) == expected


@pytest.mark.parametrize("raw", ["11/09/2013", "20131109", "2013-11-09 151641", "2015"])
def test_untagged_digits_only_digital_era_values_are_unverified(raw):
    assert date_taken_kind(raw) == "unverified" and capture_year({"date_taken": raw}, None) is None


def test_curly_apostrophe_decade_qualifier():
    assert parse_documented_range("before the 1930’s") == (1929, None, 1929)


@pytest.mark.parametrize(
    "label",
    [{"best_year_estimate": "1920s"}, {"best_year_estimate": 1925, "probable_range": [1875, 1975]}],
)
def test_training_rule_rejects_decade_strings_and_wide_ranges(label):
    assert age_year({}, label) is None


@pytest.mark.parametrize("rng", [None, [1920], {"a": 1}, ["x", 1930]])
def test_renderer_tolerates_malformed_ranges(rng):
    from app.components.photo_analysis import _valid_range

    assert _valid_range(rng) == []



@pytest.mark.parametrize("raw", ["2013-11-09T151641Z", "09/11/2013 03:16 PM", "2013-11-09 3.16 pm"])
def test_clock_formats_are_device_timestamps(raw):
    assert date_taken_kind(raw) == "device_timestamp" and capture_year({"date_taken": raw}, None) is None


def test_untagged_year_range_keeps_its_documented_range():
    d = resolve_photo_date({"date_taken": "1999-2001"}, None)
    assert d.kind == "documented" and (d.low, d.high) == (1999, 2001)


@pytest.mark.parametrize("rng", [[1875, "unknown"], [1920, 1930, 1999], "1920-1930"])
def test_malformed_supplied_range_gives_no_training_age(rng):
    assert age_year({}, {"best_year_estimate": 1925, "probable_range": rng}) is None


@pytest.mark.parametrize("rng", ["1920-1930", [1920, float("inf")], [True, 1930]])
def test_strict_range_rejects_strings_infinities_and_bools(rng):
    from app.components.photo_analysis import _valid_range

    assert _valid_range(rng) == []


@pytest.mark.parametrize("raw", ["2013-1109", "2013-11-09 151641 UTC", "2001-1999", "2015"])
def test_ambiguous_digital_era_values_are_never_documented(raw):
    assert date_taken_kind(raw) in ("unverified", "device_timestamp")
    assert age_year({"date_taken": raw}, None) is None


@pytest.mark.parametrize("raw", ["c. 2015", "circa 2015", "before 2001", "1990s", "1999-2001"])
def test_person_entered_digital_era_forms_stay_documented(raw):
    assert date_taken_kind(raw) == "documented"


def test_fractional_range_bounds_are_rejected():
    from core.photo_dates import parse_range

    assert parse_range([1920.1, 1930.9]) is None and parse_range([1920.0, 1930.0]) == (1920, 1930)
    assert age_year({}, {"best_year_estimate": 1925, "probable_range": [1920.1, 1930.9]}) is None


@pytest.mark.parametrize(
    "raw,low,high",
    [("2010’s", 2010, 2019), ("2010s", 2010, 2019), ("between 1999 and 2001", 1999, 2001)],
)
def test_person_entered_digital_era_ranges_stay_documented(raw, low, high):
    d = resolve_photo_date({"date_taken": raw}, None)
    assert d.kind == "documented" and (d.low, d.high) == (low, high)


def test_digits_ending_in_s_are_not_a_decade():
    assert date_taken_kind("2013-11-09 151640s") != "documented"
    assert age_year({"date_taken": "2013-11-09 151640s"}, None) is None
