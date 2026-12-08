"""Chronological contradiction checks for photo annotations (issue #16).

Deterministic, read-only, offline. Produces nonblocking review flags; it never
names a sitter, reassigns a face, edits a date or deletes anything.

Checks:
1. CO_PRESENCE: two subjects physically present in one capture whose sourced
   life intervals cannot overlap (A died before B was born). Needs no photo
   date, so it does not depend on any AI date estimate.
2. OUTSIDE_LIFESPAN: an estimated capture-date range that cannot intersect a
   subject's life interval (photo estimate = model output, so severity "review").
3. FACE_AGE: a face-aligned apparent-age estimate (per face, not the nearest of
   all faces in the photo) that is incompatible with the documented age at the
   estimated capture date, with wider tolerance for adults than for children.

Severity: "strong" only when both sides are human annotations of in-scene
subjects with sourced year-or-better dates; "review" when any input is a model
proposal, an unknown role, an estimate or an approximate date; "explained" when
a subject is marked as an embedded portrait / reprint / reflection, in which
case a deceased person can legitimately appear in a later capture.
Duplicate exposures are collapsed so one original is reported once.

Provenance contract: every flag carries the literal source of each claim
(GEDCOM match, identity metadata, human anchor, model candidate, model role,
model date estimate) so model conclusions stay separable from source facts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Iterable

HUMAN = "human"
MODEL = "model"
IN_SCENE = "in_scene"
EMBEDDED = "embedded"
UNKNOWN_ROLE = "unknown"


@dataclass(frozen=True)
class DateClaim:
    year: int
    precision: str = "year"  # "exact" | "year" | "approximate" | "estimated"
    source: str = ""  # literal provenance, e.g. "gedcom_match:@I1@"

    @property
    def sourced(self) -> bool:
        return self.precision in ("exact", "year")


@dataclass(frozen=True)
class Lifespan:
    identity_id: str
    birth: DateClaim | None = None
    death: DateClaim | None = None


@dataclass(frozen=True)
class FaceAnnotation:
    face_id: str
    photo_id: str
    identity_id: str
    provenance: str = HUMAN  # HUMAN anchor vs MODEL candidate/proposal
    role: str = UNKNOWN_ROLE  # IN_SCENE | EMBEDDED | UNKNOWN_ROLE
    role_source: str = ""  # e.g. "gemini_face_alignment" (model-inferred)
    apparent_age: float | None = None  # per-face model estimate, if aligned
    apparent_age_source: str = ""


@dataclass(frozen=True)
class CaptureEstimate:
    photo_id: str
    year: int
    low: int
    high: int
    source: str = "model_estimate"  # never a scan/EXIF date


@dataclass
class Flag:
    kind: str
    severity: str
    photo_ids: list[str]
    identity_ids: list[str]
    explanation: str
    evidence: list[dict] = field(default_factory=list)
    suggested_next_check: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _claim_dict(label: str, claim: DateClaim | None) -> dict:
    if claim is None:
        return {"claim": label, "value": None}
    return {"claim": label, "year": claim.year, "precision": claim.precision, "source": claim.source}


def _ann_dict(a: FaceAnnotation) -> dict:
    return {
        "face_id": a.face_id,
        "identity_id": a.identity_id,
        "annotation_provenance": a.provenance,
        "role": a.role,
        "role_source": a.role_source or None,
    }


def lifespans_conflict(a: Lifespan, b: Lifespan) -> tuple[Lifespan, Lifespan] | None:
    """Return (earlier, later) when one died strictly before the other's birth year.

    Same-year death/birth is NOT a conflict at year precision (both could be
    alive in that year), and a posthumous child is never co-present anyway.
    """
    if a.death and b.birth and a.death.year < b.birth.year:
        return a, b
    if b.death and a.birth and b.death.year < a.birth.year:
        return b, a
    return None


def collapse_exposures(photo_ids: Iterable[str], exposure_of: dict[str, str] | None) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for pid in photo_ids:
        key = (exposure_of or {}).get(pid, pid)
        groups.setdefault(key, []).append(pid)
    return groups


def _severity(anns: list[FaceAnnotation], claims: list[DateClaim | None]) -> str:
    if any(a.role == EMBEDDED for a in anns):
        return "explained"
    if all(a.provenance == HUMAN and a.role == IN_SCENE for a in anns) and all(c and c.sourced for c in claims):
        return "strong"
    if all(a.provenance == HUMAN for a in anns) and all(c and c.sourced for c in claims):
        # sourced dates, human labels, but in-scene role not verified
        return "strong_role_unverified"
    return "review"


def check_copresence(
    annotations: list[FaceAnnotation],
    lifespans: dict[str, Lifespan],
    *,
    exposure_of: dict[str, str] | None = None,
) -> list[Flag]:
    by_photo: dict[str, list[FaceAnnotation]] = {}
    for a in annotations:
        by_photo.setdefault(a.photo_id, []).append(a)

    seen: dict[tuple, Flag] = {}
    for photo_id, anns in by_photo.items():
        exposure = (exposure_of or {}).get(photo_id, photo_id)
        for i in range(len(anns)):
            for j in range(i + 1, len(anns)):
                a, b = anns[i], anns[j]
                if a.identity_id == b.identity_id:
                    continue
                la, lb = lifespans.get(a.identity_id), lifespans.get(b.identity_id)
                if not la or not lb:
                    continue
                hit = lifespans_conflict(la, lb)
                if not hit:
                    continue
                earlier, later = hit
                key = (exposure, tuple(sorted((a.identity_id, b.identity_id))))
                if key in seen:
                    if photo_id not in seen[key].photo_ids:
                        seen[key].photo_ids.append(photo_id)
                    continue
                ann_e = a if a.identity_id == earlier.identity_id else b
                ann_l = b if ann_e is a else a
                sev = _severity([ann_e, ann_l], [earlier.death, later.birth])
                gap = later.birth.year - earlier.death.year
                expl = (
                    f"{earlier.identity_id} died in {earlier.death.year} and {later.identity_id} was born in "
                    f"{later.birth.year} ({gap} year gap), yet both are annotated in one capture."
                )
                if sev == "explained":
                    expl += " One face is marked as an embedded portrait/reprint, which can legitimately show a deceased person."
                nxt = (
                    "Verify both identity annotations against the photo; check whether either face is an embedded "
                    "portrait, composite or later reprint; then re-check the death record of the earlier subject and "
                    "the birth record of the later subject (a remarriage or a same-name relative can explain it)."
                )
                seen[key] = Flag(
                    kind="CO_PRESENCE",
                    severity=sev,
                    photo_ids=[photo_id],
                    identity_ids=[earlier.identity_id, later.identity_id],
                    explanation=expl,
                    evidence=[
                        _ann_dict(ann_e),
                        _claim_dict("death", earlier.death),
                        _ann_dict(ann_l),
                        _claim_dict("birth", later.birth),
                    ],
                    suggested_next_check=nxt,
                )
    return list(seen.values())


def check_capture_window(
    annotations: list[FaceAnnotation],
    lifespans: dict[str, Lifespan],
    captures: dict[str, CaptureEstimate],
    *,
    exposure_of: dict[str, str] | None = None,
) -> list[Flag]:
    seen: dict[tuple, Flag] = {}
    for a in annotations:
        cap = captures.get(a.photo_id)
        life = lifespans.get(a.identity_id)
        if not cap or not life or a.role == EMBEDDED:
            continue
        problem = None
        if life.birth and cap.high < life.birth.year:
            problem = f"estimated capture {cap.low}-{cap.high} ends before birth year {life.birth.year}"
        elif life.death and cap.low > life.death.year:
            problem = f"estimated capture {cap.low}-{cap.high} starts after death year {life.death.year}"
        if not problem:
            continue
        key = ((exposure_of or {}).get(a.photo_id, a.photo_id), a.identity_id)
        if key in seen:
            seen[key].photo_ids.append(a.photo_id)
            continue
        seen[key] = Flag(
            kind="OUTSIDE_LIFESPAN",
            severity="review",  # the capture date is a model estimate
            photo_ids=[a.photo_id],
            identity_ids=[a.identity_id],
            explanation=f"{a.identity_id}: {problem}. The capture date is an estimate ({cap.source}), not a source fact.",
            evidence=[_ann_dict(a), _claim_dict("birth", life.birth), _claim_dict("death", life.death),
                      {"claim": "capture_estimate", "year": cap.year, "range": [cap.low, cap.high], "source": cap.source}],
            suggested_next_check="Check the photo's dating evidence (studio imprint, print format, inscription) and the identity annotation.",
        )
    return list(seen.values())


def age_tolerance(documented_age: float) -> float:
    """Apparent-age tolerance in years. Children age visibly faster, so the
    window is tighter in absolute years; adults get a wider window."""
    if documented_age < 13:
        return 5.0
    if documented_age < 20:
        return 8.0
    return 15.0 + 0.1 * max(0.0, documented_age - 20)


def check_face_age(
    annotations: list[FaceAnnotation],
    lifespans: dict[str, Lifespan],
    captures: dict[str, CaptureEstimate],
) -> list[Flag]:
    flags = []
    for a in annotations:
        if a.apparent_age is None or a.role == EMBEDDED:
            continue
        cap, life = captures.get(a.photo_id), lifespans.get(a.identity_id)
        if not cap or not life or not life.birth:
            continue
        lo_age, hi_age = cap.low - life.birth.year, cap.high - life.birth.year
        if hi_age < 0:
            continue  # handled by OUTSIDE_LIFESPAN
        mid = max(0.0, (lo_age + hi_age) / 2)
        tol = age_tolerance(mid)
        if lo_age - tol <= a.apparent_age <= hi_age + tol:
            continue
        flags.append(Flag(
            kind="FACE_AGE",
            severity="review",
            photo_ids=[a.photo_id],
            identity_ids=[a.identity_id],
            explanation=(
                f"Face {a.face_id} looks about {a.apparent_age:.0f} ({a.apparent_age_source}); documented age at the "
                f"estimated capture {cap.low}-{cap.high} is {max(lo_age, 0)}-{hi_age} (tolerance {tol:.0f}y)."
            ),
            evidence=[_ann_dict(a), _claim_dict("birth", life.birth),
                      {"claim": "apparent_age", "value": a.apparent_age, "source": a.apparent_age_source},
                      {"claim": "capture_estimate", "range": [cap.low, cap.high], "source": cap.source}],
            suggested_next_check="Confirm the face-to-identity annotation and the photo date; apparent age is a model estimate.",
        ))
    return flags


def audit(
    annotations: list[FaceAnnotation],
    lifespans: dict[str, Lifespan],
    captures: dict[str, CaptureEstimate] | None = None,
    *,
    exposure_of: dict[str, str] | None = None,
    scope_photo_ids: set[str] | None = None,
) -> list[Flag]:
    """Run all checks. ``scope_photo_ids`` limits work to photos touched by an
    annotation, genealogy or date edit (incremental mode)."""
    if scope_photo_ids is not None:
        annotations = [a for a in annotations if a.photo_id in scope_photo_ids]
    captures = captures or {}
    flags = check_copresence(annotations, lifespans, exposure_of=exposure_of)
    flags += check_capture_window(annotations, lifespans, captures, exposure_of=exposure_of)
    flags += check_face_age(annotations, lifespans, captures)
    order = {"strong": 0, "strong_role_unverified": 1, "review": 2, "explained": 3}
    flags.sort(key=lambda f: (order.get(f.severity, 9), f.kind))
    return flags


def check_duplicate_capture_dates(
    exposure_members: dict[str, list[str]],
    captures: dict[str, CaptureEstimate],
    *,
    max_spread: int = 5,
) -> list[Flag]:
    """Photos grouped as one exposure or one sitting (rescans, crops, reprints, or
    near-identical frames of one studio session) share one capture date. Flag
    groups whose stored estimates disagree by more than ``max_spread`` years, and
    report the intersection of their ranges as the consistent window."""
    flags = []
    for exposure, photos in exposure_members.items():
        dated = [captures[p] for p in photos if p in captures]
        if len(dated) < 2:
            continue
        years = [c.year for c in dated]
        if max(years) - min(years) <= max_spread:
            continue
        lo, hi = max(c.low for c in dated), min(c.high for c in dated)
        window = f"{lo}-{hi}" if lo <= hi else "none (ranges do not overlap)"
        flags.append(Flag(
            kind="DUPLICATE_DATE_SPREAD",
            severity="review",
            photo_ids=sorted(photos),
            identity_ids=[],
            explanation=(f"{len(dated)} photos grouped as one exposure or sitting carry capture estimates "
                         f"{sorted(years)}; one sitting has one capture date. Range intersection: {window}."),
            evidence=[{"claim": "capture_estimate", "photo_id": c.photo_id, "year": c.year,
                       "range": [c.low, c.high], "source": c.source} for c in dated],
            suggested_next_check="Confirm the photos are one exposure or sitting, then date them once from the best-preserved copy.",
        ))
    return flags


def parse_year_claim(raw, *, source: str, default_precision: str = "year") -> DateClaim | None:
    """Parse GEDCOM-ish year strings: '1937', 'ABT 1937', 'BEF 1940', '12 MAR 1937'."""
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if not text:
        return None
    import re

    m = re.search(r"(1[5-9]\d\d|20\d\d)", text)
    if not m:
        return None
    precision = default_precision
    if any(text.startswith(p) for p in ("ABT", "EST", "CAL", "BEF", "AFT", "BET", "ABOUT", "C.", "CA")):
        precision = "approximate"
    elif re.search(r"\b\d{1,2}\s+[A-Z]{3}\s+\d{4}\b", text):
        precision = "exact"
    return DateClaim(year=int(m.group(1)), precision=precision, source=source)
