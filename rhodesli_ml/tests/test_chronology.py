"""Issue #16 chronology checks — synthetic, anonymized fixtures only."""

from rhodesli_ml.chronology import (
    EMBEDDED,
    HUMAN,
    IN_SCENE,
    MODEL,
    UNKNOWN_ROLE,
    CaptureEstimate,
    DateClaim,
    FaceAnnotation,
    Lifespan,
    age_tolerance,
    audit,
    check_copresence,
    check_duplicate_capture_dates,
    lifespans_conflict,
    parse_year_claim,
)

A = Lifespan("A", birth=DateClaim(1880, "year", "gedcom:A"), death=DateClaim(1937, "year", "gedcom:A"))
B = Lifespan("B", birth=DateClaim(1941, "year", "gedcom:B"), death=None)
C = Lifespan("C", birth=DateClaim(1905, "year", "gedcom:C"), death=DateClaim(1990, "year", "gedcom:C"))
LIVES = {"A": A, "B": B, "C": C}


def ann(face, photo, ident, provenance=HUMAN, role=IN_SCENE, age=None):
    return FaceAnnotation(face, photo, ident, provenance=provenance, role=role,
                          role_source="fixture", apparent_age=age, apparent_age_source="fixture_model")


def test_nonoverlapping_lifespans_flag_strong_without_any_photo_date():
    flags = audit([ann("f1", "p1", "A"), ann("f2", "p1", "B")], LIVES, captures={})
    assert len(flags) == 1
    f = flags[0]
    assert (f.kind, f.severity) == ("CO_PRESENCE", "strong")
    assert f.identity_ids == ["A", "B"]
    # both claims preserved with provenance
    sources = [e.get("source") for e in f.evidence if "source" in e]
    assert sources == ["gedcom:A", "gedcom:B"]


def test_valid_family_control_no_flag():
    assert audit([ann("f1", "p1", "A"), ann("f2", "p1", "C")], LIVES) == []


def test_same_year_death_and_birth_is_not_a_conflict():
    d = Lifespan("D", birth=DateClaim(1937, "year", "x"))
    assert lifespans_conflict(A, d) is None


def test_embedded_portrait_is_explained_not_strong():
    flags = audit([ann("f1", "p1", "A", role=EMBEDDED), ann("f2", "p1", "B")], LIVES)
    assert [f.severity for f in flags] == ["explained"]


def test_unknown_role_needs_role_review():
    flags = audit([ann("f1", "p1", "A", role=UNKNOWN_ROLE), ann("f2", "p1", "B")], LIVES)
    assert [f.severity for f in flags] == ["strong_role_unverified"]


def test_model_proposal_downgrades_to_review():
    flags = audit([ann("f1", "p1", "A", provenance=MODEL), ann("f2", "p1", "B")], LIVES)
    assert [f.severity for f in flags] == ["review"]


def test_approximate_date_downgrades_to_review():
    approx = {"A": Lifespan("A", birth=A.birth, death=DateClaim(1937, "approximate", "gedcom:A ABT")), "B": B}
    flags = audit([ann("f1", "p1", "A"), ann("f2", "p1", "B")], approx)
    assert [f.severity for f in flags] == ["review"]


def test_missing_metadata_is_silent():
    assert audit([ann("f1", "p1", "A"), ann("f2", "p1", "X")], LIVES) == []


def test_duplicate_exposures_collapse_to_one_flag():
    anns = [ann("f1", "p1", "A"), ann("f2", "p1", "B"), ann("g1", "p2", "A"), ann("g2", "p2", "B")]
    flags = check_copresence(anns, LIVES, exposure_of={"p1": "E1", "p2": "E1"})
    assert len(flags) == 1 and sorted(flags[0].photo_ids) == ["p1", "p2"]
    # without exposure grouping they are two independent flags
    assert len(check_copresence(anns, LIVES)) == 2


def test_capture_window_uses_estimate_and_is_review_only():
    caps = {"p1": CaptureEstimate("p1", 1955, 1950, 1960, source="model_estimate")}
    flags = audit([ann("f1", "p1", "A")], LIVES, caps)
    assert [(f.kind, f.severity) for f in flags] == [("OUTSIDE_LIFESPAN", "review")]


def test_per_face_age_not_nearest_of_all_faces():
    # C born 1905, photo ~1915 -> documented age ~10. The child's OWN face is aged 60:
    # an old nearest-age-of-any-subject check would pass because another face is 10.
    caps = {"p1": CaptureEstimate("p1", 1915, 1913, 1917)}
    anns = [ann("f1", "p1", "C", age=60), ann("f2", "p1", "Z", age=10)]
    flags = [f for f in audit(anns, LIVES, caps) if f.kind == "FACE_AGE"]
    assert len(flags) == 1 and flags[0].identity_ids == ["C"]


def test_child_tolerance_tighter_than_adult():
    assert age_tolerance(8) < age_tolerance(40)


def test_scope_limits_incremental_run():
    anns = [ann("f1", "p1", "A"), ann("f2", "p1", "B"), ann("g1", "p9", "A"), ann("g2", "p9", "B")]
    assert {p for f in audit(anns, LIVES, scope_photo_ids={"p9"}) for p in f.photo_ids} == {"p9"}


def test_parse_year_claim_precision():
    assert parse_year_claim("12 MAR 1937", source="s").precision == "exact"
    assert parse_year_claim("ABT 1937", source="s").precision == "approximate"
    assert parse_year_claim("1937", source="s").year == 1937
    assert parse_year_claim("", source="s") is None
    assert parse_year_claim(None, source="s") is None


def test_duplicate_exposure_dates_must_agree():
    caps = {"p1": CaptureEstimate("p1", 1919, 1915, 1925), "p2": CaptureEstimate("p2", 1935, 1930, 1940),
            "p3": CaptureEstimate("p3", 1920, 1918, 1922)}
    flags = check_duplicate_capture_dates({"E1": ["p1", "p2"], "E2": ["p3"]}, caps)
    assert len(flags) == 1 and flags[0].kind == "DUPLICATE_DATE_SPREAD"
    assert "do not overlap" in flags[0].explanation
    assert check_duplicate_capture_dates({"E1": ["p1", "p3"]}, caps) == []  # 1919 vs 1920 within spread
