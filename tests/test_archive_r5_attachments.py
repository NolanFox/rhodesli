"""Read-only evidence on a shared synthetic photo, including the HTML refresh paths."""

from types import SimpleNamespace

import pytest

from app import face_alignment, main
from tests.acceptance.archive_round4 import PA, PB, lab, w  # noqa: F401


PHOTO = "b_only"
ESTIMATE = f"/tools/estimate?photo={PHOTO}"
REFRESH = f"/api/photo/{PHOTO}/ai-sections"
ALIGNMENT = f"/api/face-alignment/{PHOTO}"
TREE = "/api/tree/data?person_id=ident-joint"
EDGE = '"children":["ident-joint"]'


def origin(community):
    return dict(community_id=community["id"], community_slug=community["slug"])


@pytest.fixture
def shared(lab, monkeypatch):
    lab.b["privacy"] = "private"
    lab.owners[lab.a_row["id"]].add(PHOTO)
    lab.user = lab.admin
    lab.label = dict(origin(lab.b), best_year_estimate=1867, estimated_decade=1860)
    lab.location = dict(origin(lab.b), photo_id=PHOTO, lat=1, lng=2, location_key="bay", location_name="MarkerBay")
    lab.docs[:] = [
        dict(
            origin(lab.b),
            photo_id=PHOTO,
            searchable_text="MarkerScene",
            controlled_tags=["MarkerTag"],
            best_year_estimate=1867,
        )
    ]
    lab.alignment = dict(
        origin(lab.b),
        photo_id=PHOTO,
        aligned_faces=[dict(face_id="inbox_bravo", gemini_description="MarkerDescription")],
    )
    lab.edge = dict(origin(lab.b), person_a="ident-b", person_b="ident-joint", source="manual", type="parent_child")
    monkeypatch.setattr(main, "_load_date_labels", lambda: {PHOTO: lab.label})
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {PHOTO: lab.location})
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": [lab.edge]})
    monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda pid: None)
    monkeypatch.setattr(face_alignment, "load_alignments", lambda _: {PHOTO: lab.alignment})
    return lab


def body(lab, prefix, path):
    response = lab.c.get(prefix + path)
    assert response.status_code == 200
    return response.text


@pytest.mark.parametrize(
    "path,marker",
    [
        (ESTIMATE, "1867"),
        (REFRESH, "MarkerBay"),
        ("/map", "MarkerBay"),
        ("/photos", "MarkerTag"),
        ("/timeline", "fixture-b_only.jpg"),
        (f"/photo/{PHOTO}", "MarkerDescription"),
        (f"/photo/{PHOTO}/partial", "MarkerScene"),
        (ALIGNMENT, "MarkerDescription"),
        (TREE, EDGE),
    ],
)
def test_origins_survive_repeated_views(shared, path, marker):
    for prefix in (PB, PA, PB):
        assert (marker in body(shared, prefix, path)) == (prefix == PB)
    shared.user = None
    assert shared.c.get(PB + path).status_code == 404
    assert marker not in body(shared, PA, path)


def test_local_search_and_refresh_do_not_inherit_another_origin(shared):
    shared.docs.append(
        dict(
            origin(shared.a_row),
            photo_id=PHOTO,
            searchable_text="LocalScene",
            controlled_tags=["LocalTag"],
            estimated_decade=1920,
        )
    )
    assert "fixture-b_only.jpg" in body(shared, PA, "/photos?decade=1920")
    for path in ("/photos?search_q=MarkerScene", "/api/photos/more?page=1&tag=MarkerTag", "/photos?decade=1860"):
        assert "fixture-b_only.jpg" not in body(shared, PA, path)
    assert f'href="{PB}/photos?tag=MarkerTag"' in body(shared, PB, f"/photo/{PHOTO}")
    shared.label.update(origin(shared.a_row))
    for path in (REFRESH, f"/photo/{PHOTO}"):
        html = body(shared, PA, path)
        assert "LocalScene" in html
        assert all(marker not in html for marker in ("MarkerScene", "MarkerTag", "MarkerBay", "MarkerDescription"))


def test_cached_alignment_and_conflicting_face_claims(shared, monkeypatch):
    cached = SimpleNamespace(to_dict=lambda: shared.alignment)
    monkeypatch.setattr(face_alignment, "get_cached_alignment", lambda pid: cached)
    assert "MarkerDescription" in body(shared, PB, ALIGNMENT)
    for path in (ALIGNMENT, f"/photo/{PHOTO}"):
        assert "MarkerDescription" not in body(shared, PA, path)
    face = shared.alignment["aligned_faces"][0]
    face.update(origin(shared.a_row))
    assert "MarkerDescription" not in body(shared, PB, ALIGNMENT)
    face.update(origin(shared.b), face_id="inbox_alpha")
    assert "MarkerDescription" not in body(shared, PB, ALIGNMENT)


def test_incompatible_claim_cannot_borrow_a_local_key(shared, monkeypatch):
    shared.label.update(photo_id="a_only")
    shared.docs[0].update(cache_photo_id="a_only")
    shared.edge.update(community_slug=shared.a_row["slug"])
    monkeypatch.setattr(main, "_load_photo_locations", lambda: {PHOTO: shared.location, "a_only": shared.location})
    for path, marker in ((ESTIMATE, "1867"), ("/photos", "MarkerTag"), ("/map", "MarkerBay"), (TREE, EDGE)):
        assert marker not in body(shared, PB, path)


def test_legacy_placement_requires_evidence(lab, monkeypatch):
    monkeypatch.setattr(main, "_load_date_labels", lambda: {PHOTO: {"best_year_estimate": 1867}})
    edge = dict(person_a="ident-b", person_b="ident-joint", source="manual", type="parent_child")
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {"relationships": [edge]})
    assert "1867" in body(lab, PB, ESTIMATE)
    assert EDGE in body(lab, PB, TREE)
    lab.owners[lab.a_row["id"]].add(PHOTO)
    for prefix in (PA, PB):
        assert "1867" not in body(lab, prefix, ESTIMATE)
        assert EDGE not in body(lab, prefix, TREE)
    main.load_photo_registry()._photos[PHOTO].update(origin(lab.b))
    for prefix in (PB, PA):
        assert ("1867" in body(lab, prefix, ESTIMATE)) == (prefix == PB)
        assert (EDGE in body(lab, prefix, TREE)) == (prefix == PB)


def test_invalid_claim_never_uses_legacy():
    from app.archive_evidence import origin_matches

    scope = SimpleNamespace(mode="scoped", community={"id": "local", "slug": "here"})
    assert origin_matches(scope, {"community_id": "local"})
    assert origin_matches(scope, {}, legacy=True)
    assert not origin_matches(scope, {})
    for row in (
        {"community_id": None},
        {"community_slug": "here"},
        {"community_id": "elsewhere", "community_slug": "here"},
        {"community_id": "local", "community_slug": "elsewhere"},
        {"community_id": "local", "data": {"community_id": "elsewhere"}},
    ):
        assert not origin_matches(scope, row, legacy=True)
    assert origin_matches(SimpleNamespace(mode="open"), {})
    assert not origin_matches(SimpleNamespace(mode="deny", community=None), {}, legacy=True)
