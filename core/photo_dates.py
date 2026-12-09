"""Capture-date provenance for photos: documented vs estimated vs unknown.

``photo_index.date_taken`` historically held two different things:
- an EXIF/file timestamp copied at ingest (for a scanned print this is the SCAN date,
  e.g. "2013-11-16 16:40:11", never when the photograph was taken), and
- a capture date typed in by the archive admin through the photo metadata form.

Pages used it as a fallback "photo year", which put 2010s scan years on historical
photos and computed impossible ages. This module keeps the original value untouched
and classifies it, so callers can sort and display only real capture evidence:

- documented: a date entered by a person (form entry, or a non-timestamp value)
- estimated:  a model date estimate (``date_labels``), shown as an estimate
- unknown:    neither; a device timestamp is reported separately as a scan/file date
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# EXIF/file timestamps carry a time of day: "2013-11-16 16:40:11", "2013:11:16 16:40", "2013-11-16T16:40:11".
_DEVICE_TIMESTAMP = re.compile(r"^\s*\d{4}[-:]\d{2}[-:]\d{2}[ T]\d{1,2}:\d{2}(:\d{2})?")
_YEAR = re.compile(r"(1[6-9]\d\d|20\d\d)")

DOCUMENTED, ESTIMATED, UNKNOWN = "documented", "estimated", "unknown"


def date_taken_kind(value, photo_meta: dict | None = None) -> str | None:
    """Classify a stored ``date_taken``: "documented", "device_timestamp" or None (empty)."""
    if value is None or not str(value).strip():
        return None
    source = ((photo_meta or {}).get("date_taken_source") or "").lower()
    if source == "human":
        return DOCUMENTED
    if source in ("exif", "device") or _DEVICE_TIMESTAMP.match(str(value)):
        return "device_timestamp"
    return DOCUMENTED


def _year(value) -> int | None:
    m = _YEAR.search(str(value or ""))
    return int(m.group(1)) if m else None


@dataclass(frozen=True)
class PhotoDate:
    kind: str  # DOCUMENTED | ESTIMATED | UNKNOWN
    year: int | None
    low: int | None
    high: int | None
    label: str
    source: str

    @property
    def is_estimate(self) -> bool:
        return self.kind == ESTIMATED


def resolve_photo_date(photo_meta: dict | None, date_label: dict | None) -> PhotoDate:
    """Best available capture date with its provenance. Never returns a scan/file date."""
    photo_meta = photo_meta or {}
    raw = photo_meta.get("date_taken")
    if date_taken_kind(raw, photo_meta) == DOCUMENTED and _year(raw) is not None:
        y = _year(raw)
        return PhotoDate(DOCUMENTED, y, y, y, str(raw).strip(), "entered by the archive")
    label = date_label or {}
    est = _year(label.get("best_year_estimate"))
    if est is not None:
        rng = label.get("probable_range") or [est, est]
        try:
            lo, hi = int(rng[0]), int(rng[1])
        except (TypeError, ValueError, IndexError):
            lo = hi = est
        lo, hi = min(lo, est), max(hi, est)
        span = f", likely {lo}-{hi}" if lo != hi else ""
        # A person confirming an estimate (label source "human") reviews it; it stays an estimate.
        reviewed = str(label.get("source", "")).lower() == "human"
        return PhotoDate(ESTIMATED, est, lo, hi, f"c. {est} (estimated{span})",
                         "AI date estimate, reviewed by a person" if reviewed else "AI date estimate")
    return PhotoDate(UNKNOWN, None, None, None, "Date unknown", "")


def capture_year(photo_meta: dict | None, date_label: dict | None) -> int | None:
    """Year to sort or compute ages by: documented first, then estimate, never a scan date."""
    return resolve_photo_date(photo_meta, date_label).year


def device_timestamp(photo_meta: dict | None) -> str | None:
    """The scan/file timestamp, if ``date_taken`` (or ``exif_datetime``) holds one."""
    photo_meta = photo_meta or {}
    if photo_meta.get("exif_datetime"):
        return str(photo_meta["exif_datetime"])
    raw = photo_meta.get("date_taken")
    return str(raw) if date_taken_kind(raw, photo_meta) == "device_timestamp" else None
