"""Private and legacy preparation must retain local history without a provider call."""

import hashlib
import json
from unittest.mock import Mock

import numpy as np
from PIL import Image

from app import supabase_data
from core.ingest_inbox import repair_batch_orphan_faces
from core.photo_registry import PhotoRegistry
from core.registry import IdentityRegistry
from scripts.prepare_staged_upload import prepare_legacy_manifest, prepare_private_manifest


def _fixture_detector(path, **_):
    vector = np.zeros(512, dtype=np.float32)
    vector[0] = 1
    return [{"mu": vector, "sigma_sq": np.ones(512, dtype=np.float32), "bbox": [4, 4, 20, 20],
             "det_score": 0.99, "quality": 0.9, "filename": path.name, "filepath": str(path)}], 40, 30


def _original(path, color):
    with Image.new("RGB", (40, 30), color) as image:
        image.save(path, "PNG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_private_prepare_keeps_the_first_and_subsequent_identity_events_local(tmp_path, monkeypatch):
    outbound = Mock(side_effect=RuntimeError("A private preparation contacted its provider"))
    monkeypatch.setattr(supabase_data, "get_supabase_client", outbound)
    assets = []
    for index, color in enumerate(("red", "blue")):
        path = tmp_path / f"scan-{index}.png"
        assets.append({"asset_ref": f"fixture-{index}", "path": path.name, "sha256": _original(path, color)})
    manifest = tmp_path / "intake.json"
    manifest.write_text(json.dumps({
        "schema": "private-photo-intake/1", "review_approved_by": "Fixture reviewer",
        "collection_ref": "synthetic-local", "batch_ref": "two-originals", "source": "Fixture source",
        "collection": "Fixture collection", "approved_at": "2026-12-01T17:00:00+00:00", "assets": assets,
    }))
    bundle = tmp_path / "bundle"
    result = prepare_private_manifest(manifest, bundle, detector=_fixture_detector, temp_parent=tmp_path)
    assert result["faces_extracted"] == 2 and len(result["identities_created"]) == 2
    registry = IdentityRegistry.load(bundle / "data/identities.json", sync_history=False)
    assert all(len(registry.get_history(identity)) == 1 for identity in result["identities_created"])
    outbound.assert_not_called()


def test_prepare_legacy_sidecar_keeps_generated_events_local(tmp_path, monkeypatch):
    outbound = Mock(side_effect=RuntimeError("A legacy preparation contacted its provider"))
    monkeypatch.setattr(supabase_data, "get_supabase_client", outbound)
    monkeypatch.setattr("scripts.prepare_staged_upload.extract_faces", _fixture_detector)
    job_id = "aced1234"
    source = tmp_path / job_id
    source.mkdir()
    digest = _original(source / "fixture.png", "green")
    sidecar = json.dumps({"job_id": job_id, "files": ["fixture.png"], "uploaded_at": "2026-12-01T17:00:00+00:00"}).encode()
    (source / "_metadata.json").write_bytes(sidecar)
    approval = tmp_path / "legacy-approval.json"
    approval.write_text(json.dumps({
        "schema": "rhodesli-legacy-intake/1", "scope": "public-archive-review", "reviewed_by": "Fixture reviewer",
        "authority_ref": "synthetic-only", "batch_dir": job_id, "job_id": job_id,
        "community_id": "6cf0f714-7dc1-41af-9b14-7e453ab66a39",
        "sidecar_sha256": hashlib.sha256(sidecar).hexdigest(), "files": [{"filename": "fixture.png", "sha256": digest}],
    }))
    bundle = tmp_path / "legacy-bundle"
    result = prepare_legacy_manifest(approval, bundle)
    registry = IdentityRegistry.load(bundle / "data/identities.json", sync_history=False)
    identity_id, = result["identities_created"]
    assert len(registry.get_history(identity_id)) == 1
    assert (source / "_metadata.json").read_bytes() == sidecar
    outbound.assert_not_called()


def test_offline_batch_repairs_preserve_local_events_and_default_registry_still_syncs(tmp_path, monkeypatch):
    sync = Mock()
    monkeypatch.setattr(supabase_data, "sync_identity_history_event", sync)
    photo_file = tmp_path / "photos.json"
    photos = PhotoRegistry()
    photos.register_face("synthetic-photo", "raw_photos/fixture.png", "synthetic-face")
    photos.save(photo_file)
    identity_file = tmp_path / "identities.json"
    made = repair_batch_orphan_faces(identity_file, photo_file, ["synthetic-photo"], "synthetic-job",
                                     sync_identity_history=False)
    sync.assert_not_called()
    registry = IdentityRegistry.load(identity_file)
    assert len(registry.get_history(made[0])) == 1
    registry.create_identity(["another-fixture-face"], user_source="fixture")
    sync.assert_called_once()
