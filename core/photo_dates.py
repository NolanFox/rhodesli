"""Capture-date provenance for photos: documented vs estimated vs unknown, with uncertainty.

``photo_index.date_taken`` historically held two different things:
- an EXIF/file timestamp copied at ingest (for a scanned print this is the SCAN date,
  e.g. "2013-11-16 16:40:11", never when the photograph was taken), and
- a capture date typed in by the archive admin through the photo metadata form.

Pages used it as a fallback "photo year", which put 2010s scan years on historical
photos and computed impossible ages. This module never modifies stored values. It classifies
them and returns the best capture date with its provenance and uncertainty:

- documented: entered by a person. Explicitly tagged (``date_taken_source == "human"``), or an
  untagged value that cannot be a device clock (free text such as "c. 1920" or "1920s", or a
  date before 1990, when no scanner or digital camera wrote these records).
- estimated:  a model date estimate (``date_labels``). A person confirming an estimate makes it
  "reviewed", not documented, and its range is kept.
- unknown:    neither. An untagged digital-era date (1990 or later, no time of day) could be a
  device date, so it is reported as unverified rather than trusted or discarded.

Ranges: ``low``/``high`` carry the uncertainty; either may be None for an open bound ("before
1930"). ``conflicts`` lists disagreements that are preserved, never silently resolved (for
example a documented year outside the model estimate's range).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# EXIF/file timestamps carry a time of day, in several separator styles seen in this archive:
# "2013-11-16 16:40:11", "2013:11:16 16:40", "2013-11-16T16:40:11", "2013/09/28 17-17-35",
# and tab- or multi-space-separated variants.
_DEVICE_TIMESTAMP = re.compile(r"^\s*\d{4}[-:/.]\d{1,2}[-:/.]\d{1,2}[\sT_]+\d{1,2}[:.\-]\d{2}([:.\-]\d{2})?")
# Date-only values in any of those separators ("2013-11-09", "2013.11.09", "2013:11:09").
# A time of day anywhere in the value ("03:16 PM", "15.16", "T151641Z"): a device clock wrote it.
_CLOCK = re.compile(r"(\d{1,2}[:.]\d{2}([:.]\d{2})?\s*([ap]\.?\s?m\.?)?\b|T\d{4,6}Z?\b)", re.I)
_YEAR_RANGE = re.compile(r"^\s*(1[6-9]\d\d|20\d\d)\s*(-|\u2013|to)\s*(1[6-9]\d\d|20\d\d)\s*$", re.I)
# Person-entered approximate forms that may legitimately carry a digital-era year.
_HUMAN_FORM = re.compile(
    r"^\s*(c\.|ca\.?|circa|about|abt\.?|approx\w*\.?|before|bef\.?|after|aft\.?|by|since|between)(?=[\s\d]|$)"
    r"|(?<!\d)(1[6-9]|20)\d0'?s\b",
    re.I
)
_ISO_DATE_ONLY = re.compile(r"^\s*(\d{4})[-:/.](\d{1,2})[-:/.](\d{1,2})\s*$")
_YEAR = re.compile(r"(1[6-9]\d\d|20\d\d)")
DIGITAL_ERA = 1990  # earliest year a scanner/camera clock plausibly wrote a date_taken value

DOCUMENTED, ESTIMATED, UNKNOWN = "documented", "estimated", "unknown"


def _date_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_date_value(value) -> bool:
    # Capture dates can be free text or a bare year in the range recognized by _YEAR.
    return _date_text(value) or (isinstance(value, int) and 1600 <= value < 2100)


def validated_photo_dates(fields: dict) -> tuple[dict, bool]:
    """Project readable registry dates and report any malformed groups.

    Keep provenance with its value. Dropping only a bad source could turn a
    clock into a documented date, or attach a source to a different date.
    """
    dates = {}
    invalid = False
    for key, tag in (("date_taken", "date_taken_source"), ("exif_datetime", "exif_datetime_tag")):
        value, source = fields.get(key), fields.get(tag)
        if value is None and source is None:
            continue
        valid = _valid_date_value(value) if key == "date_taken" else _date_text(value)
        if not valid or (source is not None and not _date_text(source)):
            invalid = True
            continue
        dates[key] = value
        if source is not None:
            dates[tag] = source

    estimate = fields.get("date_estimate")
    if estimate is not None:
        if _valid_date_value(estimate):
            dates["date_estimate"] = estimate
        else:
            invalid = True
    return dates, invalid


def date_taken_kind(value, photo_meta: dict | None = None) -> str | None:
    """Classify a stored ``date_taken``: "documented", "device_timestamp", "unverified" or None."""
    source = (photo_meta or {}).get("date_taken_source")
    if not _valid_date_value(value) or (source is not None and not isinstance(source, str)):
        return None
    text = str(value).strip().replace("\u2019", "'").replace("\u2018", "'")
    source = (source or "").lower()
    if source == "human":
        return DOCUMENTED
    if source in ("exif", "device") or _DEVICE_TIMESTAMP.match(text):
        return "device_timestamp"
    first_years = _years(text)
    if first_years and first_years[0] >= DIGITAL_ERA and _CLOCK.search(text):
        return "device_timestamp"
    iso = _ISO_DATE_ONLY.match(text)
    if iso and int(iso.group(1)) >= DIGITAL_ERA:
        return "unverified"  # untagged digital-era date: could be a device date-only value
    years = _years(text)
    if years and years[0] >= DIGITAL_ERA:
        m = _YEAR_RANGE.match(text)
        valid_range = bool(m) and int(m.group(1)) <= int(m.group(3))
        if not valid_range and not _HUMAN_FORM.search(text):
            # Untagged digital-era value that is neither a year range nor a person-entered approximate
            # form ("11/09/2013", "20131109", "2013-11-09 151641 UTC", "2013-1109"): could be any
            # device clock format, so never a documented capture date or a training label.
            return "unverified"
    return DOCUMENTED


def _years(text: str) -> list[int]:
    return [int(y) for y in _YEAR.findall(text)]


def parse_documented_range(raw) -> tuple[int | None, int | None, int | None]:
    """(year, low, high) for a person-entered date. Approximate forms widen the range:
    "c. 1920" / "ca 1920" / "about 1920" -> 1918-1922; "1920s" -> 1920-1929;
    "1920-1925" -> range; "before 1930" -> (None, 1930); "after 1930" -> (1930, None)."""
    text = str(raw or "").strip().lower().replace("\u2019", "'").replace("\u2018", "'")
    years = _years(text)
    if not years:
        return None, None, None
    first = years[0]
    decade = re.search(r"\b(1[6-9]\d0|20\d0)'?s\b", text)
    # Qualifiers first, so "before the 1930s" is not read as the 1930s.
    if re.match(r"^(before|bef\.?)\b", text):
        hi = int(decade.group(1)) - 1 if decade else first
        return hi, None, hi
    if re.match(r"^by\b", text):
        hi = int(decade.group(1)) + 9 if decade else first
        return hi, None, hi
    if re.match(r"^(after|aft\.?)\b", text):
        lo = int(decade.group(1)) + 10 if decade else first
        return lo, lo, None
    if re.match(r"^since\b", text):
        lo = int(decade.group(1)) if decade else first
        return lo, lo, None
    if decade:
        lo = int(decade.group(1))
        return lo + 5, lo, lo + 9
    if len(years) >= 2 and re.search(r"\d{4}\s*(-|–|to|and)\s*\d{4}", text):
        lo, hi = min(years[:2]), max(years[:2])
        return (lo + hi) // 2, lo, hi
    if re.match(r"^(c\.|ca\.?|circa|about|abt\.?|approx)", text) or text.endswith("?"):
        return first, first - 2, first + 2
    return first, first, first


@dataclass(frozen=True)
class PhotoDate:
    kind: str  # DOCUMENTED | ESTIMATED | UNKNOWN
    year: int | None  # representative year for sorting (midpoint of a closed range)
    low: int | None  # None = open lower bound
    high: int | None  # None = open upper bound
    label: str
    source: str
    conflicts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_estimate(self) -> bool:
        return self.kind == ESTIMATED


def parse_range(rng) -> tuple[int, int] | None:
    """A model label's probable_range as (low, high), or None unless it is exactly two finite
    numbers (a string such as "1920-1930", three values, or an infinite bound are rejected)."""
    if not isinstance(rng, (list, tuple)) or len(rng) != 2:
        return None
    vals = []
    for v in rng:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        try:
            iv = int(v)
        except (OverflowError, ValueError):
            return None
        if iv != v:  # a fractional bound would be truncated and could shrink the span
            return None
        vals.append(iv)
    lo, hi = vals
    return (lo, hi) if lo <= hi else (hi, lo)


_range = parse_range


def _estimate(label) -> tuple[int, int | None, int | None, str] | None:
    """(year, low, high, label_text) from a model date label, or None. Malformed labels give None."""
    if not isinstance(label, dict):
        return None
    est = _years(str(label.get("best_year_estimate") or ""))
    decade = _years(str(label.get("estimated_decade") or ""))
    rng = _range(label.get("probable_range"))
    if est:
        year = est[0]
        if rng is None:
            return year, None, None, f"c. {year} (estimated, range not given)"
        lo, hi = min(rng[0], year), max(rng[1], year)
        span = f", likely {lo}-{hi}" if lo != hi else ""
        return year, lo, hi, f"c. {year} (estimated{span})"
    if decade:
        lo = decade[0] // 10 * 10
        if rng is not None:  # a supplied range is kept, never replaced by the decade
            return (rng[0] + rng[1]) // 2, rng[0], rng[1], f"{lo}s (estimated decade, likely {rng[0]}-{rng[1]})"
        return lo + 5, lo, lo + 9, f"{lo}s (estimated decade)"
    return None


def resolve_photo_date(photo_meta: dict | None, date_label: dict | None) -> PhotoDate:
    """Best available capture date with provenance and uncertainty. Never returns a scan/file date."""
    photo_meta = photo_meta or {}
    label = date_label if isinstance(date_label, dict) else {}
    raw = photo_meta.get("date_taken")
    kind = date_taken_kind(raw, photo_meta)
    try:
        est = _estimate(label)
    except Exception:  # a malformed estimate must never hide a documented date
        est = None
    reviewed = str(label.get("source", "")).lower() == "human"
    est_source = "AI date estimate, reviewed by a person" if reviewed else "AI date estimate"

    if kind == DOCUMENTED:
        year, lo, hi = parse_documented_range(raw)
        if year is not None:
            conflicts = ()
            if est is not None and est[1] is not None and est[2] is not None:
                doc_lo = lo if lo is not None else -(10**6)
                doc_hi = hi if hi is not None else 10**6
                if doc_hi < est[1] or doc_lo > est[2]:
                    conflicts = (f"{est_source} {est[1]}-{est[2]} disagrees with the documented date",)
            return PhotoDate(DOCUMENTED, year, lo, hi, str(raw).strip(), "entered by the archive", conflicts)

    notes = ()
    if kind == "unverified":
        notes = (f"unverified date_taken {str(raw).strip()!r} (no source; may be a device date)",)
    if est is not None:
        year, lo, hi, text = est
        return PhotoDate(ESTIMATED, year, lo, hi, text, est_source, notes)
    return PhotoDate(UNKNOWN, None, None, None, "Date unknown", "", notes)


def capture_year(photo_meta: dict | None, date_label: dict | None) -> int | None:
    """Year to sort or compute ages by: documented first, then estimate, never a scan date."""
    return resolve_photo_date(photo_meta, date_label).year


AGE_MAX_SPAN = 4  # widest documented range (years) an age label or a training label may rest on
ESTIMATE_MAX_SPAN = 10  # widest model-estimate range that may still feed an age or training label


def age_year(photo_meta: dict | None, date_label: dict | None) -> int | None:
    """Year to compute an age from, or None when the date is too uncertain for one.

    Documented dates need both bounds within AGE_MAX_SPAN years ("c. 1920" is fine; "1920s",
    "before 1930" are not). Estimates need a best-year estimate (a decade-only label or a
    wide supplied range gives no age). Used by age badges and the ground-truth writer.
    """
    d = resolve_photo_date(photo_meta, date_label)
    if d.year is None:
        return None
    if d.kind == ESTIMATED:
        best = str((date_label or {}).get("best_year_estimate") or "").strip() if isinstance(date_label, dict) else ""
        if "decade" in d.label or not re.fullmatch(r"\d{4}", best):
            return None  # decade-only, or a best "year" that is really a decade or free text
        if "probable_range" in date_label and date_label.get("probable_range") is not None and parse_range(
            date_label.get("probable_range")
        ) is None:
            return None  # a supplied but malformed range: not precise enough for a training label
        if d.low is not None and d.high is not None and d.high - d.low > ESTIMATE_MAX_SPAN:
            return None
        return d.year
    if d.low is None or d.high is None or d.high - d.low > AGE_MAX_SPAN:
        return None
    return d.year


def device_timestamp(photo_meta: dict | None) -> str | None:
    """The scan/file timestamp, if ``date_taken`` (or ``exif_datetime``) holds one."""
    photo_meta = photo_meta or {}
    exif = photo_meta.get("exif_datetime")
    if _date_text(exif):
        return exif
    raw = photo_meta.get("date_taken")
    return str(raw) if date_taken_kind(raw, photo_meta) == "device_timestamp" else None
