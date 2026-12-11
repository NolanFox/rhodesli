"""Independent archive acceptance I1–I3 and S1. All records are synthetic."""

import html
import re

import pytest
from starlette.testclient import TestClient

from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry

A = {"id": "a-id", "slug": "rhodes", "name": "Archive A"}
B = {"id": "b-id", "slug": "fox-family", "name": "Archive B"}
SCOPES = {"a-id": {"a_only", "inbox_shared"}, "b-id": {"b_only", "hash_shared"}}
ARCHIVES = [("", "a", "b"), ("/c/rhodes", "a", "b"), ("/c/fox-family", "b", "a")]


class _EmptyDB:
    """No optional context rows in the people fixture."""

    data = []
    count = 0

    def table(self, *args, **kwargs):
        return self

    select = eq = in_ = range = order = execute = table


def synthetic_archive(monkeypatch, tmp_path, db, *, admin=False):
    """Load real registry types with two distinct photos and one ambiguous registration."""
    from app import auth, event_routes, main, person_routes, supabase_data

    registry = IdentityRegistry()
    photo_registry = PhotoRegistry()
    cache, face_to_photo = {}, {}
    for pid, stems in (
        ("a_only", ["alpha", "joint_a", "unknown_a"]),
        ("b_only", ["bravo", "joint_b", "unknown_b"]),
        ("hash_shared", ["ambiguous"]),
    ):
        filename = f"fixture-{pid}.jpg"
        faces = []
        for i, stem in enumerate(stems):
            fid = f"inbox_{stem}"
            faces.append({"face_id": fid, "bbox": [100 * i, 10, 100 * i + 70, 80]})
            face_to_photo[fid] = pid
            photo_registry.register_face(pid, filename, fid)
        cache[pid] = dict(
            photo_id=pid,
            filename=filename,
            path=filename,
            faces=faces,
            width=800,
            height=600,
            collection=f"Collection {pid}",
        )
    photo_registry.register_face("inbox_shared", "fixture-hash_shared.jpg", "inbox_other_registration")

    for iid, name, stems, state in (
        ("ident-a", "Fixture Alpha", ["alpha"], "CONFIRMED"),
        ("ident-b", "Fixture Bravo", ["bravo"], "CONFIRMED"),
        ("ident-dup", "Fixture Collision", ["ambiguous"], "CONFIRMED"),
        ("ident-joint", "Fixture Joint", ["joint_b", "joint_a"], "CONFIRMED"),
        ("unknown-a", "Unidentified Alpha", ["unknown_a"], "INBOX"),
        ("unknown-b", "Unidentified Bravo", ["unknown_b"], "INBOX"),
    ):
        registry._identities[iid] = dict(
            identity_id=iid, state=state, name=name, anchor_ids=[f"inbox_{s}" for s in stems], candidate_ids=[]
        )
    for suffix in ("a", "b"):
        iid = f"merged-{suffix}"
        registry._identities[iid] = dict(
            identity_id=iid,
            name=f"Former {suffix}",
            state="MERGED",
            merged_into=f"ident-{suffix}",
            anchor_ids=[],
            candidate_ids=[],
        )

    user = auth.User(id="fixture-admin", email="admin@example.test", is_admin=True) if admin else None
    for module in (auth, main, event_routes, person_routes):
        monkeypatch.setattr(module, "get_current_user", lambda sess: user)
    for module in (auth, main, event_routes):
        monkeypatch.setattr(module, "is_auth_enabled", lambda: True)
    for module in (supabase_data, event_routes):
        monkeypatch.setattr(module, "get_supabase_client", lambda: db)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: {"rhodes": A, "fox-family": B}.get(slug))
    monkeypatch.setattr(supabase_data, "load_communities", lambda: [A, B])
    monkeypatch.setattr(supabase_data, "load_photos_for_community", lambda cid: list(SCOPES[cid]))
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: photo_registry)
    monkeypatch.setattr(main, "_build_caches", lambda: None)
    monkeypatch.setattr(main, "_photo_cache", cache)
    monkeypatch.setattr(main, "_photo_id_aliases", {"inbox_shared": "hash_shared"})
    monkeypatch.setattr(main, "_face_to_photo_cache", face_to_photo)
    monkeypatch.setattr(main, "_photo_alias_build_failed", False)
    monkeypatch.setattr(main, "_photo_cache_building", False)
    monkeypatch.setattr(main, "data_path", tmp_path)
    monkeypatch.setattr(main, "get_photo_dimensions", lambda _: (800, 600))
    monkeypatch.setattr(main, "get_crop_files", lambda: {f"{fid}.jpg" for fid in face_to_photo})
    monkeypatch.setattr(main, "compute_face_quality_score", lambda fid: 90 if fid == "inbox_joint_b" else 10)
    monkeypatch.setattr(
        main,
        "_load_date_labels",
        lambda: {"a_only": {"best_year_estimate": 1956}, "b_only": {"best_year_estimate": 1908}},
    )
    monkeypatch.setattr(main, "_load_search_index", lambda: [])
    monkeypatch.setattr(main, "_load_context_events", lambda: [])
    monkeypatch.setattr("core.neighbors.find_nearest_neighbors", lambda *args, **kwargs: [])
    return TestClient(main.app, follow_redirects=False)


@pytest.fixture
def visitor(monkeypatch, tmp_path):
    return synthetic_archive(monkeypatch, tmp_path, _EmptyDB())


@pytest.mark.parametrize("community,own,foreign", [(A, "a", "b"), (B, "b", "a")])
def test_identity_membership_requires_unambiguous_evidence(visitor, community, own, foreign):
    from app import main

    ids = main._get_community_identity_ids(community)
    assert {f"ident-{own}", "ident-joint"} <= ids
    assert {f"ident-{foreign}", "ident-dup"}.isdisjoint(ids)


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize(
    "route", ["/person/{}", "/person/{}/photos", "/api/person/{}/gallery?view=photos", "/identify/{}"]
)
def test_by_id_pages_and_partials(visitor, prefix, own, foreign, route):
    # Use a genuinely unresolved person on /identify, never a redirect to a known person.
    stem = "unknown" if route.startswith("/identify") else "ident"
    good = visitor.get(prefix + route.format(f"{stem}-{own}"))
    assert good.status_code == 200 and f"/photo/{own}_only" in good.text
    for iid in (f"{stem}-{foreign}", "ident-dup"):
        denied = visitor.get(prefix + route.format(iid))
        assert denied.status_code == 404 and "location" not in denied.headers
        assert f"{foreign}_only" not in denied.text and "hash_shared" not in denied.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
def test_merged_targets_are_scoped_before_redirect(visitor, prefix, own, foreign):
    response = visitor.get(f"{prefix}/person/merged-{own}")
    assert response.is_redirect and response.headers["location"].endswith(f"/person/ident-{own}")
    denied = visitor.get(f"{prefix}/person/merged-{foreign}")
    assert denied.status_code == 404 and "location" not in denied.headers


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize("route", ["/people?q=Fixture&sort_by=photos", "/api/search?q=Fixture"])
def test_list_and_search_hide_foreign_records_and_preferred_crop(visitor, prefix, own, foreign, route):
    response = visitor.get(prefix + route)
    assert response.status_code == 200 and f"/person/ident-{own}" in response.text
    assert "/person/ident-joint" in response.text and f"inbox_joint_{own}.jpg" in response.text
    for marker in (f"ident-{foreign}", f"inbox_joint_{foreign}", f"{foreign}_only", "ident-dup", "hash_shared"):
        assert marker not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES)
@pytest.mark.parametrize(
    "route",
    [
        "/person/ident-joint",
        "/person/ident-joint/photos",
        "/api/person/ident-joint/gallery?view=photos&sort_by=date_asc",
        "/api/person/ident-joint/gallery?view=faces&sort_by=date_desc",
    ],
)
def test_shared_identity_only_renders_local_evidence(visitor, prefix, own, foreign, route):
    response = visitor.get(prefix + route)
    assert response.status_code == 200 and f"/photo/{own}_only" in response.text
    assert f"{foreign}_only" not in response.text
    assert f"inbox_joint_{foreign}" not in response.text


@pytest.mark.parametrize("prefix,own,foreign", ARCHIVES[1:])
def test_speed_loop_launch_uses_first_authorized_unresolved_photo(monkeypatch, tmp_path, prefix, own, foreign):
    admin = synthetic_archive(monkeypatch, tmp_path, _EmptyDB(), admin=True)
    response = admin.get(f"{prefix}/api/person/ident-joint/gallery?view=photos&sort_by=date_asc")
    assert response.status_code == 200 and "Start Speed Loop" in response.text
    links = re.findall(r'href="([^"]*seq=1[^"]*)"', html.unescape(response.text))
    assert len(links) == 1 and f"/photo/{own}_only?" in links[0]
    if own == "b":
        assert links[0].startswith(prefix + "/")
    assert f"{foreign}_only" not in response.text


def test_only_bare_admin_can_redirect_to_the_other_archive(monkeypatch, tmp_path):
    admin = synthetic_archive(monkeypatch, tmp_path, _EmptyDB(), admin=True)
    redirect = admin.get("/person/ident-b?view=photos")
    assert redirect.is_redirect and redirect.headers["location"] == "/c/fox-family/person/ident-b?view=photos"
    blocked = admin.get("/c/rhodes/person/ident-b")
    assert blocked.status_code == 404 and "location" not in blocked.headers


@pytest.mark.parametrize("suffix", ["", "/partial"])
def test_foreign_navigation_context_preserves_own_photo(visitor, suffix):
    path = f"/c/rhodes/photo/a_only{suffix}"
    good = visitor.get(path, params={"identity_id": "ident-a"})
    assert good.status_code == 200 and "fixture-a_only.jpg" in good.text and "/person/ident-a" in good.text
    mixed = visitor.get(
        path,
        params={"identity_id": "ident-b", "prev_id": "b_only", "next_id": "b_only", "nav_idx": 481, "nav_total": 56789},
    )
    assert mixed.status_code == 200 and "fixture-a_only.jpg" in mixed.text
    for marker in ("ident-b", "Fixture Bravo", "b_only", "482 / 56789"):
        assert marker not in mixed.text
