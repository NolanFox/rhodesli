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

import re

HUMAN = "human"
MODEL = "model"
IN_SCENE = "in_scene"
EMBEDDED = "embedded"
UNKNOWN_ROLE = "unknown"


_XREF = re.compile(r"@I\d+@")
_MODEL_WORDS = re.compile(r"gemini|model|estimate|coral|predict|inferred|\bai\b", re.I)
_DEVICE_WORDS = re.compile(r"exif|scan|date_taken|upload|file[_ ]?time|mtime", re.I)
DOCUMENTARY_KINDS = ("gedcom", "record")


def source_kind(source: str) -> str:
    """Classify a claim's literal provenance. Only documentary kinds ("gedcom" with an
    INDI xref or a "gedcom..." citation, or an explicit "record:"/"document:" citation)
    can make a date "sourced"; model output, device/scan timestamps, admin-entered years
    without a citation and empty or unrecognized strings never can."""
    text = (source or "").strip()
    if not text:
        return "missing"
    if "[sources disagree]" in text:
        return "disputed"
    if text.lower().startswith(("record:", "document:")):
        citation = text.split(":", 1)[1].strip()
        # an explicit human-written citation wins over keyword heuristics, but it must cite something
        return "record" if len(citation) >= 4 else "missing"
    if _DEVICE_WORDS.search(text):
        return "device"
    if _MODEL_WORDS.search(text):
        return "model"
    if "unsourced" in text.lower():
        return "unsourced"
    if _XREF.search(text) or text.lower().startswith("gedcom"):
        return "gedcom"
    if text.lower().startswith("identity_metadata"):
        return "human_entered"
    return "unrecognized"


@dataclass(frozen=True)
class DateClaim:
    year: int
    precision: str = "year"  # "exact" | "year" | "approximate" | "estimated" | "disputed"
    source: str = ""  # literal provenance, e.g. "gedcom_match:@I1@"
    qualifier: str = ""  # "" | "about" | "before" | "after" | "between" | "unbounded"
    high: int | None = None  # upper year for "between" / disputed ranges

    @property
    def earliest(self) -> int | None:
        if self.qualifier in ("before", "unbounded"):
            return None
        if self.qualifier == "about":
            return self.year - 2
        return self.year

    @property
    def latest(self) -> int | None:
        if self.qualifier in ("after", "unbounded"):
            return None
        if self.qualifier == "about":
            return self.year + 2
        if self.qualifier == "between" and self.high is not None:
            return self.high
        return self.year

    @property
    def source_kind(self) -> str:
        return source_kind(self.source)

    @property
    def sourced(self) -> bool:
        return self.precision in ("exact", "year") and not self.qualifier and self.source_kind in DOCUMENTARY_KINDS


def combine_claims(claims: list[DateClaim]) -> DateClaim | None:
    """One claim per field. Agreeing claims keep the most precise; disagreeing claims
    become a disputed range spanning all of them (never the first one silently)."""
    claims = [c for c in claims if c]
    if not claims:
        return None
    lows = [c.earliest for c in claims]
    highs = [c.latest for c in claims]
    if len({(c.year, c.qualifier, c.high) for c in claims}) == 1:
        order = {"exact": 0, "year": 1, "approximate": 2, "estimated": 3}
        return sorted(claims, key=lambda c: order.get(c.precision, 9))[0]
    lo = None if any(x is None for x in lows) else min(lows)
    hi = None if any(x is None for x in highs) else max(highs)
    src = " | ".join(sorted({c.source for c in claims})) + " [sources disagree]"
    if lo is None and hi is None:
        # open on both sides (e.g. "BEF 1900" vs "AFT 1950"): claim no bound at all
        return DateClaim(min(c.year for c in claims), "disputed", src, "unbounded", None)
    if lo is None:
        return DateClaim(hi, "disputed", src, "before", None)
    if hi is None:
        return DateClaim(lo, "disputed", src, "after", None)
    return DateClaim(lo, "disputed", src, "between", hi)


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

    def __post_init__(self):
        if source_kind(self.source) == "device":
            raise ValueError(f"capture estimate for {self.photo_id} comes from a device/scan timestamp ({self.source}); "
                             "scan and upload dates are not capture dates")
        if not (self.low <= self.year <= self.high):
            raise ValueError(f"capture estimate for {self.photo_id}: year {self.year} outside [{self.low}, {self.high}]")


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
    return {"claim": label, "year": claim.year, "precision": claim.precision, "qualifier": claim.qualifier or None,
            "earliest": claim.earliest, "latest": claim.latest, "source": claim.source, "source_kind": claim.source_kind}


def _ann_dict(a: FaceAnnotation) -> dict:
    return {
        "face_id": a.face_id,
        "identity_id": a.identity_id,
        "annotation_provenance": a.provenance,
        "role": a.role,
        "role_source": a.role_source or None,
    }


def lifespans_conflict(a: Lifespan, b: Lifespan) -> tuple[Lifespan, Lifespan] | None:
    """Return (earlier, later) when one's LATEST possible death precedes the other's
    EARLIEST possible birth. Same-year death/birth is not a conflict; "AFT 1900" death or
    "BEF 1941" birth leave that side unbounded, so they never prove a conflict."""
    def gap(x: Lifespan, y: Lifespan) -> bool:
        return bool(x.death and y.birth and x.death.latest is not None and y.birth.earliest is not None
                    and x.death.latest < y.birth.earliest)

    if gap(a, b):
        return a, b
    if gap(b, a):
        return b, a
    return None


def collapse_exposures(photo_ids: Iterable[str], exposure_of: dict[str, str] | None) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for pid in photo_ids:
        key = (exposure_of or {}).get(pid, pid)
        groups.setdefault(key, []).append(pid)
    return groups


def _severity(anns: list[FaceAnnotation], claims: list[DateClaim | None]) -> tuple[str, list[str]]:
    """'strong' needs human labels, human-verified in-scene roles and sourced dates;
    otherwise 'review' with the reasons listed. Embedded portraits are 'explained'."""
    if any(a.role == EMBEDDED for a in anns):
        return "explained", ["a face is marked as an embedded portrait/reprint/reflection (model-inferred)"]
    reasons = []
    if any(a.provenance != HUMAN for a in anns):
        reasons.append("a label is a model proposal")
    if any(not (a.role == IN_SCENE and a.role_source.startswith("human")) for a in anns):
        reasons.append("in-scene role not verified by a person")
    if not all(c and c.sourced for c in claims):
        reasons.append("a date is approximate, disputed or unsourced")
    return ("strong", []) if not reasons else ("review", reasons)


def check_copresence(
    annotations: list[FaceAnnotation],
    lifespans: dict[str, Lifespan],
    *,
    exposure_of: dict[str, str] | None = None,
) -> list[Flag]:
    by_photo: dict[str, list[FaceAnnotation]] = {}
    for a in sorted(annotations, key=lambda x: (x.photo_id, x.face_id)):
        by_photo.setdefault(a.photo_id, []).append(a)

    seen: dict[tuple, Flag] = {}
    for photo_id, anns in sorted(by_photo.items()):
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
                sev, reasons = _severity([ann_e, ann_l], [earlier.death, later.birth])
                gap = later.birth.earliest - earlier.death.latest
                expl = (
                    f"{earlier.identity_id} died by {earlier.death.latest} and {later.identity_id} was born no earlier "
                    f"than {later.birth.earliest} ({gap} year gap), yet both are annotated in one capture."
                )
                if reasons:
                    expl += " Severity " + sev + " because: " + "; ".join(reasons) + "."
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
        if not cap or not life:
            continue
        problem = None
        if life.birth and life.birth.earliest is not None and cap.high < life.birth.earliest:
            problem = f"estimated capture {cap.low}-{cap.high} ends before earliest birth {life.birth.earliest}"
        elif life.death and life.death.latest is not None and cap.low > life.death.latest:
            problem = f"estimated capture {cap.low}-{cap.high} starts after latest death {life.death.latest}"
        if not problem:
            continue
        key = ((exposure_of or {}).get(a.photo_id, a.photo_id), a.identity_id)
        if key in seen:
            seen[key].photo_ids.append(a.photo_id)
            continue
        seen[key] = Flag(
            kind="OUTSIDE_LIFESPAN",
            # the capture date is a model estimate; an embedded portrait legitimately predates the capture
            severity="explained" if a.role == EMBEDDED else "review",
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
    *,
    exposure_of: dict[str, str] | None = None,
) -> list[Flag]:
    seen: dict[tuple, Flag] = {}
    for a in sorted(annotations, key=lambda x: (x.photo_id, x.face_id)):
        if a.apparent_age is None:
            continue
        cap, life = captures.get(a.photo_id), lifespans.get(a.identity_id)
        if not cap or not life or not life.birth:
            continue
        born_lo, born_hi = life.birth.earliest, life.birth.latest
        if born_lo is None and born_hi is None:
            continue  # no birth bound at all
        # Open birth bounds leave that side of the documented age open: "AFT 1900" (no latest
        # birth) allows any younger age, "BEF 1900" (no earliest birth) any older age.
        lo_age = cap.low - born_hi if born_hi is not None else None
        hi_age = cap.high - born_lo if born_lo is not None else None
        if hi_age is not None and hi_age < 0:
            continue  # handled by OUTSIDE_LIFESPAN
        bounded = [x for x in (lo_age, hi_age) if x is not None]
        tol = age_tolerance(max(0.0, sum(bounded) / len(bounded)))
        too_young = lo_age is not None and a.apparent_age < lo_age - tol
        too_old = hi_age is not None and a.apparent_age > hi_age + tol
        if not (too_young or too_old):
            continue
        age_txt = f"{max(lo_age, 0) if lo_age is not None else 'any'}-{hi_age if hi_age is not None else 'open'}"
        key = ((exposure_of or {}).get(a.photo_id, a.photo_id), a.identity_id)
        if key in seen:
            seen[key].photo_ids.append(a.photo_id)
            continue
        seen[key] = Flag(
            kind="FACE_AGE",
            severity="explained" if a.role == EMBEDDED else "review",
            photo_ids=[a.photo_id],
            identity_ids=[a.identity_id],
            explanation=(
                f"Face {a.face_id} looks about {a.apparent_age:.0f} ({a.apparent_age_source}); documented age at the "
                f"estimated capture {cap.low}-{cap.high} is {age_txt} (tolerance {tol:.0f}y)."
            ),
            evidence=[_ann_dict(a), _claim_dict("birth", life.birth),
                      {"claim": "apparent_age", "value": a.apparent_age, "source": a.apparent_age_source},
                      {"claim": "capture_estimate", "range": [cap.low, cap.high], "source": cap.source}],
            suggested_next_check="Confirm the face-to-identity annotation and the photo date; apparent age is a model estimate.",
        )
    return list(seen.values())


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
    flags += check_face_age(annotations, lifespans, captures, exposure_of=exposure_of)
    order = {"strong": 0, "review": 1, "explained": 2}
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
    """Parse GEDCOM-ish dates: '1937', '12 MAR 1937', 'ABT 1937', 'BEF 1940', 'AFT 1900',
    'BET 1900 AND 1905'. Qualifiers keep their bounds instead of collapsing to one year."""
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if not text:
        return None
    years = [int(y) for y in re.findall(r"(1[5-9]\d\d|20\d\d)", text)]
    if not years:
        return None
    if (text.startswith("BET") or (text.startswith("FROM ") and " TO " in text)) and len(years) >= 2:
        return DateClaim(min(years[:2]), "approximate", source, "between", max(years[:2]))
    if text.startswith(("BEF", "TO ")):
        return DateClaim(years[0], "approximate", source, "before")
    if text.startswith(("AFT", "FROM ")):
        return DateClaim(years[0], "approximate", source, "after")
    if text.startswith(("ABT", "EST", "CAL", "ABOUT", "C.", "CA ", "CIRCA")):
        return DateClaim(years[0], "approximate", source, "about")
    if len(years) >= 2 and re.fullmatch(r"\s*\d{4}\s*[-\u2013/]\s*\d{4}\s*", text):
        return DateClaim(min(years[:2]), "approximate", source, "between", max(years[:2]))
    dual = re.search(r"\b(\d{4})/(\d{2})\b", text)  # dual dating such as 1905/06
    if dual:
        lo = int(dual.group(1))
        hi = lo // 100 * 100 + int(dual.group(2))
        if hi == lo + 1:
            return DateClaim(lo, "approximate", source, "between", hi)
    if re.search(r"\b\d{1,2}\s+[A-Z]{3,9}\s+\d{4}\b", text):
        return DateClaim(years[0], "exact", source)
    return DateClaim(years[0], default_precision, source)
