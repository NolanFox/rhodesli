"""Request-boundary coverage for the closed archive and its offline upload path."""

import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image

from scripts.prepare_staged_upload import prepare_batch, prepare_legacy_manifest


@pytest.fixture
def open_uploads(monkeypatch, tmp_path):
    monkeypatch.setenv("RHODESLI_ARCHIVE_UPLOADS_PAUSED", "false")
    monkeypatch.setattr("app.main.PROCESSING_ENABLED", False)
    monkeypatch.setattr("app.main.data_path", tmp_path / "server")
    (tmp_path / "server").mkdir()
    monkeypatch.setattr(
        "app.supabase_data.get_community_by_slug",
        lambda slug: {"id": "rhodes-id", "slug": slug, "privacy": "public"},
    )
    return tmp_path / "server"


@pytest.mark.parametrize("path", (
    "/upload",
    "/c/rhodes/upload",
    "/api/upload/stream",
    "/api/compare/upload-multiple",
    "/api/compare/pair/upload",
    "/api/facecompare/upload",
    "/api/estimate/retry",
    "/api/photo/example/correct-date",
    "/api/person/example/comment",
    "/api/identify/example/respond",
    "/api/annotations/submit",
))
def test_anonymous_cannot_mutate_archive(client, auth_enabled, no_user, path):
    response = client.post(path, headers={"Content-Type": "multipart/form-data"})
    assert response.status_code == 401


@pytest.mark.parametrize("path", ("/upload", "/api/annotations/submit", "/api/compare/contribute", "/create-archive"))
def test_registered_viewer_cannot_mutate_archive(client, auth_enabled, regular_user, path):
    assert client.post(path).status_code == 403


def test_guest_write_routes_are_retired(client, auth_enabled, admin_user):
    assert client.post("/api/annotations/guest-submit").status_code == 410
    assert client.post("/api/annotations/stash-and-login").status_code == 410


def test_missing_hosted_auth_fails_closed(client, auth_disabled, monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    assert client.post("/upload").status_code == 503
    assert client.get("/upload/status/fixture").status_code == 503
    assert client.get("/api/compare/from-photo").status_code == 503


def test_admin_mutation_rejects_foreign_origin(client, auth_enabled, admin_user):
    assert client.post("/upload", headers={"Origin": "https://example.com"}).status_code == 403


@pytest.mark.parametrize("path", ("/api/compare", "/api/compare/from-photo"))
def test_persisting_comparison_reads_require_admin(client, auth_enabled, no_user, path):
    assert client.get(path).status_code == 401


def test_private_community_cannot_be_browsed_or_selected(client, auth_enabled, admin_user, monkeypatch):
    community = {"id": "private", "slug": "fixture", "name": "Private Fixture", "privacy": "private"}
    monkeypatch.setattr("app.supabase_data.get_community_by_slug", lambda slug: community if slug == "fixture" else {"slug": "rhodes", "id": "public"})
    monkeypatch.setattr("app.supabase_data.load_communities", lambda: [community])
    assert client.get("/c/fixture/").status_code == 404
    assert client.get("/c/fixture/api/search?q=fixture").status_code == 404
    assert client.post("/c/fixture/upload").status_code == 404
    assert "Private Fixture" not in client.get("/").text


def png_bytes(color="gold"):
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_public_media_stays_within_public_photo_directory(client, tmp_path, monkeypatch):
    from app import main

    public = tmp_path / "public"
    public.mkdir()
    media = png_bytes()
    (public / "fixture.png").write_bytes(media)
    sibling = tmp_path / "restricted.png"
    sibling.write_bytes(png_bytes("blue"))
    (public / "outside.png").symlink_to(sibling)
    monkeypatch.setattr(main, "photos_path", public)

    assert client.get("/photos/fixture.png").content == media
    assert client.get("/photos/outside.png").status_code == 404


def test_admin_stage_download_prepare_and_retry(
    client, auth_enabled, admin_user, open_uploads, tmp_path, monkeypatch
):
    job_id = "a" * 32
    photo = png_bytes()
    zipped = io.BytesIO()
    with ZipFile(zipped, "w") as archive:
        archive.writestr("one/scan.png", png_bytes("red"))
        archive.writestr("two/scan.png", png_bytes("blue"))
        archive.writestr("three/duplicate.png", photo)

    def submit(content=photo):
        return client.post(
            "/c/rhodes/upload",
            data={
                "request_id": job_id,
                "source": "Synthetic source",
                "collection": "Synthetic collection",
                "source_url": "https://example.com/citation",
                "upload_community": "rhodes",
            },
            files=[
                ("files", ("scan.png", content, "image/png")),
                ("files", ("bundle.zip", zipped.getvalue(), "application/zip")),
            ],
        )

    assert submit().status_code == 200
    assert submit().status_code == 200
    assert submit(png_bytes("green")).status_code == 409
    staged = open_uploads / "staging" / job_id
    metadata = json.loads((staged / "_metadata.json").read_text())
    assert metadata["manifest"][0]["original_filename"] == "scan.png"
    assert (staged / metadata["files"][0]).read_bytes() == photo

    assert not client.get("/api/sync/staged").is_success
    monkeypatch.setattr("app.main.SYNC_API_TOKEN", "fixture-sync-token")
    headers = {"Authorization": "Bearer fixture-sync-token"}
    listing = client.get("/api/sync/staged", headers=headers).json()["files"]
    from scripts import download_staged

    def fixture_download(path, directory, expected_bytes):
        response = client.get(f"/api/sync/staged/download/{path}", headers=headers)
        assert response.status_code == 200
        assert len(response.content) == expected_bytes
        (directory / Path(path).name).write_bytes(response.content)
        return True

    monkeypatch.setattr(download_staged, "download_file", fixture_download)
    batch = download_staged.download_job(job_id, tmp_path / "downloads", listing)
    monkeypatch.setattr("scripts.prepare_staged_upload.extract_faces", lambda *_, **__: ([], 40, 30))
    destination = tmp_path / "review"
    result = prepare_batch(batch, destination)
    assert len(result["photo_ids"]) == 3
    photos = json.loads((destination / "data/photo_index.json").read_text())["photos"]
    assert all(row["source"] == "Synthetic source" for row in photos.values())
    assert all(row["source_url"] == "https://example.com/citation" for row in photos.values())
    assert len({row["path"] for row in photos.values()}) == 3
    outcome = json.loads((destination / "receipt.json").read_text())["input_outcomes"]
    assert sorted(item["outcome"] for item in outcome) == [
        "exact_duplicate", "prepared", "prepared", "prepared"
    ]
    assert (destination / "review.html").read_text().count("<img src=") == 3
    for item in (destination / "raw_photos").iterdir():
        with Image.open(item) as image:
            assert image.size == (40, 30)
            image.load()
    assert staged.is_dir()

    # Exercise normal catalog and media reads against the isolated fixture output.
    from app import main
    from core.photo_registry import PhotoRegistry

    fixture_catalog = destination / "data" / "photo_index.json"
    registry = PhotoRegistry.load(fixture_catalog)
    registry.register_photo("previous-photo", "raw_photos/previous.png", "Previous fixture")
    registry.save(fixture_catalog)
    previous = png_bytes("white")
    (destination / "raw_photos" / "previous.png").write_bytes(previous)
    monkeypatch.setattr(main, "DATA_SOURCE", "json")
    monkeypatch.setattr(main, "data_path", fixture_catalog.parent)
    monkeypatch.setattr(main, "REGISTRY_PATH", fixture_catalog.parent / "identities.json")
    monkeypatch.setattr(main, "photos_path", destination / "raw_photos")
    main._invalidate_all_caches()

    new_id = result["photo_ids"][0]
    new_name = Path(photos[new_id]["path"]).name
    detail = client.get(f"/photo/{new_id}")
    assert detail.status_code == 200
    assert "Synthetic source" in detail.text
    assert client.get(f"/photos/{new_name}").content == (destination / photos[new_id]["path"]).read_bytes()
    assert client.get("/photo/previous-photo").status_code == 200
    assert client.get("/photos/previous.png").content == previous


def test_invalid_batch_leaves_no_visible_files(client, auth_enabled, admin_user, open_uploads):
    response = client.post(
        "/upload",
        files=[
            ("files", ("valid.png", png_bytes(), "image/png")),
            ("files", ("broken.png", b"invalid", "image/png")),
        ],
    )
    assert response.status_code == 422
    assert not list((open_uploads / "staging").iterdir())


def test_legacy_batch_recovery_pins_bytes_and_preserves_sidecar(tmp_path, monkeypatch):
    job_id = "a1b2c3d4"
    staged = tmp_path / job_id
    staged.mkdir()
    original = png_bytes()
    sidecar = json.dumps({
        "job_id": job_id, "files": ["historical.png"], "source": "Synthetic legacy fixture",
        "collection": "Fixture collection", "uploaded_at": "2026-11-30T00:00:00Z",
    }).encode()
    (staged / "historical.png").write_bytes(original)
    (staged / "_metadata.json").write_bytes(sidecar)
    approval_path = tmp_path / "legacy-approval.json"
    approval_path.write_text(json.dumps({
        "schema": "rhodesli-legacy-intake/1", "scope": "public-archive-review", "reviewed_by": "Fixture reviewer",
        "authority_ref": "fixture-source", "job_id": job_id, "batch_dir": job_id,
        "community_id": "6cf0f714-7dc1-41af-9b14-7e453ab66a39", "sidecar_sha256": hashlib.sha256(sidecar).hexdigest(),
        "files": [{"filename": "historical.png", "sha256": hashlib.sha256(original).hexdigest()}],
    }))
    monkeypatch.setattr("scripts.prepare_staged_upload.extract_faces", lambda *args, **kwargs: ([], 40, 30))
    bundle = tmp_path / "legacy-bundle"

    result = prepare_legacy_manifest(approval_path, bundle)
    receipt = json.loads((bundle / "receipt.json").read_text())

    assert len(result["photo_ids"]) == 1
    assert receipt["job_id"] == job_id
    assert receipt["batch_manifest"][0]["original_filename"] == "historical.png"
    assert receipt["legacy_intake"]["sidecar_sha256"] == hashlib.sha256(sidecar).hexdigest()
    assert (staged / "_metadata.json").read_bytes() == sidecar
    assert (staged / "historical.png").read_bytes() == original
    (staged / "historical.png").write_bytes(png_bytes("blue"))
    with pytest.raises(ValueError, match="approved digest"):
        prepare_legacy_manifest(approval_path, tmp_path / "unapproved")
    assert not (tmp_path / "unapproved").exists()


def test_private_manifest_preserves_asset_reference_and_review_history(tmp_path, monkeypatch):
    from scripts.prepare_staged_upload import prepare_private_manifest
    from scripts.record_photo_review import record_decision

    image = tmp_path / "scan.png"
    image.write_bytes(png_bytes())
    manifest = tmp_path / "approved.json"
    manifest.write_text(json.dumps({
        "schema": "private-photo-intake/1",
        "review_approved_by": "fixture-reviewer",
        "approved_at": "2026-11-30T00:00:00Z",
        "collection_ref": "fixture-collection",
        "batch_ref": "fixture-batch",
        "source": "Fixture album",
        "collection": "Fixture collection",
        "assets": [{"path": image.name, "asset_ref": "fixture-asset",
                    "sha256": hashlib.sha256(image.read_bytes()).hexdigest()}],
    }))
    def remote_call():
        pytest.fail("Private preparation must never use the hosted ML client.")

    monkeypatch.setattr("core.ml_client.get_ml_client", remote_call)
    monkeypatch.setattr("scripts.prepare_staged_upload.extract_faces", lambda *_, **__: ([], 40, 30))
    bundle = tmp_path / "bundle"
    result = prepare_private_manifest(manifest, bundle)
    receipt = json.loads((bundle / "receipt.json").read_text())
    assert receipt["batch_manifest"][0]["asset_ref"] == "fixture-asset"

    photo_id = result["photo_ids"][0]
    annotation, first = record_decision(
        bundle, photo_id, region="photo", reviewer="fixture-reviewer",
        state="unresolved", evidence="album caption ambiguous"
    )
    with pytest.raises(ValueError, match="prior revision"):
        record_decision(
            bundle, photo_id, region="photo", reviewer="fixture-reviewer",
            state="human_confirmed", evidence="fixture corroboration", person_ref="fixture-person"
        )
    _, second = record_decision(
        bundle, photo_id, region="photo", reviewer="fixture-reviewer",
        state="human_confirmed", evidence="fixture corroboration", person_ref="fixture-person", supersedes=first
    )
    _, third = record_decision(
        bundle, photo_id, region="photo", reviewer="fixture-reviewer",
        state="retracted", evidence="fixture correction", supersedes=second
    )
    log = bundle / "reviews" / annotation
    assert json.loads((log / f"{first}.json").read_text())["state"] == "unresolved"
    assert json.loads((log / f"{third}.json").read_text())["supersedes"] == second


def test_browser_can_retry_after_hosted_queue_registration_failure(
    client, auth_enabled, admin_user, open_uploads, monkeypatch
):
    monkeypatch.setenv("STORAGE_DIR", str(open_uploads))
    monkeypatch.setattr("app.main.PROCESSING_ENABLED", True)
    results = iter((False, True))
    monkeypatch.setattr("app.supabase_data.sync_pending_upload", lambda *args: next(results))
    job_id = "b" * 32

    def post():
        return client.post(
            "/upload", data={"request_id": job_id},
            files={"files": ("fixture.png", png_bytes(), "image/png")},
        )

    assert post().status_code == 503
    assert not (open_uploads / "pending_uploads.json").exists()
    assert list((open_uploads / "staging" / job_id).glob("*.png"))
    assert post().status_code == 200
    assert len(json.loads((open_uploads / "pending_uploads.json").read_text())["uploads"]) == 1


def test_crop_rejects_invalid_boxes_and_writes_a_decodable_edge_crop(tmp_path):
    pytest.importorskip("cv2")
    from core.ingest_inbox import generate_crop

    image = tmp_path / "fixture.png"
    image.write_bytes(png_bytes())
    crops = tmp_path / "crops"
    face = {"filepath": str(image), "face_id": "fixture-face", "bbox": [float("nan"), 0, 10, 10]}
    assert generate_crop(face, crops) is None
    face["bbox"] = [50, 50, 60, 60]
    assert generate_crop(face, crops) is None
    face["bbox"] = [-2, -2, 8, 8]
    with Image.open(crops / generate_crop(face, crops)) as crop:
        crop.load()
        assert crop.width > 0 and crop.height > 0


def test_r2_legacy_inventory_never_includes_staging_or_sidecars(tmp_path):
    from scripts.upload_to_r2 import list_files_to_upload

    (tmp_path / "pending").mkdir()
    (tmp_path / "pending" / "rejected.jpg").write_bytes(b"fixture")
    (tmp_path / "_metadata.json").write_text("{}")
    published = tmp_path / "reviewed.jpg"
    published.write_bytes(b"fixture")
    assert list_files_to_upload(tmp_path, "raw_photos") == [(published, "raw_photos/reviewed.jpg")]


def test_hosted_upload_requires_free_space(client, auth_enabled, admin_user, open_uploads, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("STORAGE_DIR", str(open_uploads))
    monkeypatch.setattr("app.upload_routes.disk_usage", lambda path: SimpleNamespace(free=1))
    response = client.post("/upload", files={"files": ("fixture.png", png_bytes(), "image/png")})
    assert response.status_code == 507
    assert not list((open_uploads / "staging").iterdir())


def test_hosted_receipt_write_fails_closed_before_privacy_rollout(monkeypatch):
    from app.supabase_data import sync_pending_upload

    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    monkeypatch.delenv("RHODESLI_PENDING_RECEIPTS_PRIVATE", raising=False)
    def unexpected_database_write():
        pytest.fail("Hosted receipts cannot use an unverified table.")

    monkeypatch.setattr("app.supabase_data.get_supabase_client", unexpected_database_write)
    assert not sync_pending_upload("fixture", {"source": "synthetic"})
