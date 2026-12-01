"""Public archive detail, gallery and metadata visibility with synthetic photos."""

from unittest.mock import MagicMock

import pytest
from PIL import Image
from starlette.testclient import TestClient

from app import main, person_routes, public_archive_view, supabase_data
from app.auth import User
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry, IdentityState


@pytest.fixture
def archive_fixture(tmp_path, monkeypatch):
    registry, photos = IdentityRegistry(), PhotoRegistry()
    archive_ids = {"rhodes": {"alpha", "alpha-alias", "gamma"}, "public-family": {"beta"}, "private": {"restricted"}}
    archives = [
        {"id": slug, "slug": slug, "name": slug, "is_public": True, "config": {"privacy": visibility}}
        for slug, visibility in (("rhodes", "public"), ("public-family", "public"), ("private", "private"))
    ]
    first = registry.create_identity(
        anchor_ids=["alpha-accepted", "beta-accepted"], user_source="fixture", name="Confirmed Anchor",
        state=IdentityState.CONFIRMED,
    )
    registry._identities[first]["candidate_ids"] = ["gamma-candidate"]
    pending = registry.create_identity(
        anchor_ids=["alpha-proposal"], user_source="fixture", name="Unreviewed Name", state=IdentityState.PROPOSED,
    )
    restricted = registry.create_identity(
        anchor_ids=["restricted-accepted"], user_source="fixture", name="Private Archive Name",
        state=IdentityState.CONFIRMED,
    )
    names = {"alpha": ["alpha-accepted", "alpha-proposal"], "beta": ["beta-accepted"],
             "gamma": ["gamma-candidate"], "restricted": ["restricted-accepted"]}
    metadata, face_to_photo = {}, {}
    for photo_id, faces in names.items():
        filename = f"{photo_id}.jpg"
        Image.new("RGB", (100, 80), "ivory").save(tmp_path / filename)
        metadata[photo_id] = {
            "filename": filename, "source": "Fixture custodian", "collection": "Same collection label",
            "faces": [{"face_id": face_id, "bbox": [5 + index * 18, 6, 15 + index * 18, 20]}
                      for index, face_id in enumerate(faces)],
        }
        for face_id in faces:
            photos.register_face(photo_id, f"raw_photos/{filename}", face_id)
            face_to_photo[face_id] = photo_id
    metadata["alpha-alias"] = metadata["alpha"]
    provider = MagicMock()
    provider.table.return_value.select.return_value.execute.return_value.data = []
    loads = []

    def load_communities():
        loads.append(True)
        return archives

    monkeypatch.setattr(main, "DATA_SOURCE", "postgres")
    monkeypatch.setattr(main, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(main, "get_current_user", lambda _session: None)
    monkeypatch.setattr(person_routes, "get_current_user", lambda _session: None)
    monkeypatch.setattr(main, "load_registry", lambda: registry)
    monkeypatch.setattr(main, "load_photo_registry", lambda: photos)
    monkeypatch.setattr(main, "get_photo_metadata", metadata.get)
    monkeypatch.setattr(main, "_photo_cache", {pid: meta for pid, meta in metadata.items() if pid != "alpha-alias"})
    monkeypatch.setattr(main, "canonical_photo_id", lambda pid: "alpha" if pid == "alpha-alias" else pid)
    monkeypatch.setattr(main, "get_photo_id_for_face", face_to_photo.get)
    monkeypatch.setattr(main, "get_photo_dimensions", lambda _filename: (100, 80))
    monkeypatch.setattr(main, "photos_path", tmp_path)
    monkeypatch.setattr(main, "get_crop_files", lambda: {"fixture"})
    monkeypatch.setattr(main, "get_best_face_id", lambda faces: photos_fid(faces[-1]) if faces else None)
    monkeypatch.setattr(main, "resolve_face_image_url", lambda face_id, _files: f"/static/{face_id}.jpg")
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda archive: archive_ids[archive["id"]])
    monkeypatch.setattr(main, "_load_relationship_graph", lambda: {})
    monkeypatch.setattr(main, "_load_date_labels", lambda: {})
    monkeypatch.setattr(main, "_build_face_alignment_section", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(main, "_community_photo_ids_cache", {})
    monkeypatch.setattr(public_archive_view, "_cached_public_scope", None)
    monkeypatch.setattr(supabase_data, "get_community_by_slug", lambda slug: next(
        (archive for archive in archives if archive["slug"] == slug), None
    ))
    monkeypatch.setattr(supabase_data, "load_communities", load_communities)
    monkeypatch.setattr(supabase_data, "get_supabase_client", lambda: provider)
    return TestClient(main.app), first, pending, restricted, loads, tmp_path


def photos_fid(entry):
    return IdentityRegistry._face_id_from_entry(entry)


def test_scoped_photo_public_names_and_lightbox(archive_fixture):
    client, first, _, _, _, _ = archive_fixture
    full = client.get(f"/c/rhodes/photo/alpha-alias?identity_id={first}")
    assert full.status_code == 200
    assert "Confirmed Anchor" in full.text and "Unreviewed Name" not in full.text and "Fixture custodian" in full.text
    assert 'property="og:url"' in full.text and "/c/rhodes/photo/alpha-alias" in full.text
    assert "/c/rhodes/photo/beta" not in full.text
    partial = client.get(f"/c/rhodes/photo/alpha/partial?identity_id={first}&next_id=beta&nav_total=2")
    assert partial.status_code == 200
    assert "Confirmed Anchor" in partial.text and "Unreviewed Name" not in partial.text
    assert "/c/rhodes/photo/beta" not in partial.text
    assert "/c/rhodes/photo/alpha" in partial.text
    api = client.get("/c/rhodes/api/photo/alpha").json()
    assert [(face["display_name"], face["identity_id"]) for face in api["faces"]] == [
        ("Confirmed Anchor", first), ("Unidentified", None)
    ]
    assert client.get("/c/rhodes/api/photo/gamma").json()["faces"][0]["identity_id"] is None


def test_other_archive_detail_uses_its_own_scope(archive_fixture):
    client, _, _, _, _, tmp_path = archive_fixture
    for suffix in ("", "/partial", "/download"):
        assert client.get(f"/c/rhodes/photo/beta{suffix}").status_code == 404
    for suffix in ("", "/media-group"):
        assert client.get(f"/c/rhodes/api/photo/beta{suffix}").status_code == 404
    allowed = client.get("/c/rhodes/photo/alpha/download")
    assert allowed.status_code == 200 and allowed.content == (tmp_path / "alpha.jpg").read_bytes()
    assert client.get("/c/public-family/photo/beta").status_code == 200
    assert client.get("/photo/beta").status_code == 200
    assert client.get("/photo/restricted").status_code == 404
    assert client.get("/api/photo/restricted").status_code == 404
    assert client.get("/c/private/photo/restricted").status_code == 404


def test_person_accepted_gallery_and_og_use_only_scoped_anchors(archive_fixture, monkeypatch):
    client, first, pending, restricted, loads, _ = archive_fixture
    for path in (f"/c/rhodes/person/{first}", f"/c/rhodes/person/{first}/photos",
                 f"/c/rhodes/api/person/{first}/gallery?view=photos"):
        result = client.get(path)
        assert result.status_code == 200
        assert "/c/rhodes/photo/alpha" in result.text
        assert "/photo/beta" not in result.text and "/photo/gamma" not in result.text
        assert "beta-accepted.jpg" not in result.text and "gamma-candidate.jpg" not in result.text
        if "/api/" not in path:
            assert "alpha-accepted.jpg" in result.text and 'property="og:image"' in result.text
    assert client.get(f"/c/rhodes/person/{pending}").status_code == 404
    assert client.get(f"/c/rhodes/api/person/{restricted}/gallery").status_code == 404
    assert "/photo/beta" in client.get(f"/person/{first}/photos").text
    assert client.get(f"/person/{restricted}/photos").status_code == 404
    assert len(loads) == 1

    staff = User(id="staff", email="staff@example.test", is_admin=True)
    monkeypatch.setattr(main, "get_current_user", lambda _session: staff)
    monkeypatch.setattr(person_routes, "get_current_user", lambda _session: staff)
    staff_api = client.get("/c/rhodes/api/photo/alpha").json()
    assert staff_api["faces"][1]["display_name"] == "Unreviewed Name"
    staff_gallery = client.get(f"/c/rhodes/person/{first}/photos")
    assert "/c/rhodes/photo/gamma" in staff_gallery.text
    assert "/photo/beta" not in staff_gallery.text
    assert 'property="og:image"' in staff_gallery.text and "alpha-accepted.jpg" in staff_gallery.text


def test_hosted_missing_membership_denies_detail_and_offline_json_can_browse(archive_fixture, monkeypatch):
    client, _, _, _, _, _ = archive_fixture
    monkeypatch.setattr(main, "_get_community_photo_ids", lambda _archive: None)
    assert client.get("/c/rhodes/photo/alpha").status_code == 404
    assert client.get("/photo/alpha").status_code == 404
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(public_archive_view, "hosted_archive", lambda: False)
    assert client.get("/photo/alpha").status_code == 200


def test_staff_lightbox_sequences_and_public_lightbox_does_not(archive_fixture, monkeypatch):
    client, _, pending, _, _, _ = archive_fixture
    path = "/c/rhodes/photo/alpha/partial?seq=1"
    public = client.get(path)
    assert public.status_code == 200 and "Naming faces" not in public.text
    assert "Unreviewed Name" not in public.text and f"/person/{pending}" not in public.text

    staff_user = User(id="staff", email="staff@example.test", is_admin=True)
    monkeypatch.setattr(main, "get_current_user", lambda _session: staff_user)
    staff = client.get(path)
    assert staff.status_code == 200 and "1 of 2 identified" in staff.text
    assert 'id="tag-dropdown-alpha-proposal" class="tag-dropdown' in staff.text
    assert f"/c/rhodes/person/{pending}" in staff.text


def test_provider_archive_missing_auth_remains_in_public_scope(archive_fixture, monkeypatch):
    client, first, pending, restricted, _, _ = archive_fixture
    monkeypatch.setattr(main, "is_auth_enabled", lambda: False)
    for endpoint in ("/photo/restricted", "/photo/restricted/partial", "/photo/restricted/download", "/api/photo/restricted", f"/person/{restricted}"):
        response = client.get(endpoint)
        assert response.status_code == 404 and "Private Archive Name" not in response.text
    allowed = client.get("/photo/alpha/partial?seq=1")
    assert "Confirmed Anchor" in allowed.text and "Unreviewed Name" not in allowed.text and "Naming faces" not in allowed.text
    faces = client.get("/api/photo/alpha").json()["faces"]
    assert [entry["identity_id"] for entry in faces] == [first, None]
    assert client.get(f"/person/{pending}").status_code == 404
