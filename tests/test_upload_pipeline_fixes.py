"""Tests for upload pipeline fixes — Issues 1-5.

Issue 1: Compare uploads record logged-in user's email (not "anonymous")
Issue 2: Pending page thumbnails are clickable (wrapped in <a> tag)
Issue 3: Rejection preserves metadata and the staged original
Issue 4: pending-upload sync uses the live row shape and a stable retry ID
Issue 5: Rejecting a duplicate pending entry doesn't affect already-processed photos
"""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest


# ── Issue 1: Compare uploads record user email ──


def test_compare_upload_records_user_email(client, tmp_path, monkeypatch):
    """Administrator compare upload should record the user's email."""
    import app.main as main_mod
    from app.auth import User

    monkeypatch.setattr(main_mod, "data_path", tmp_path)
    monkeypatch.setattr("app.compare_routes.PROCESSING_ENABLED", False)
    (tmp_path / "staging").mkdir(parents=True, exist_ok=True)

    user = User(id="test-user-1", email="claude.benatar@example.com", is_admin=True)
    with (
        patch("app.main.is_auth_enabled", return_value=True),
        patch("app.main.get_current_user", return_value=user),
        patch("app.main._load_pending_uploads", return_value={"uploads": {}}),
        patch("app.main._save_pending_uploads") as mock_save,
        patch("app.main.posthog_capture"),
    ):
        response = client.post(
            "/api/compare/upload",
            files={"photo": ("test.jpg", b"fake-image-data", "image/jpeg")},
        )
        assert response.status_code == 200

        # Verify pending upload was saved with user's email
        mock_save.assert_called_once()
        entry, = mock_save.call_args.args[0]["uploads"].values()
        assert entry["uploader_email"] == user.email
        assert entry["status"] == "staged"


def test_compare_contribute_records_user_email(client, monkeypatch):
    """The /api/compare/contribute route should include uploader_email key."""
    import app.main as main_mod
    from app.auth import User

    user = User(id="test-user-1", email="claude.benatar@example.com", is_admin=True)

    mock_meta = {"original_filename": "test.jpg", "faces_detected": 2}
    with (
        patch("app.main.is_auth_enabled", return_value=True),
        patch("app.main.get_current_user", return_value=user),
        patch("app.main._check_login", return_value=None),
        patch("app.main._load_pending_uploads", return_value={"uploads": {}}),
        patch("app.main._save_pending_uploads") as mock_save,
        patch("core.storage.can_write_r2", return_value=False),
        patch("pathlib.Path.exists", return_value=True),
        patch("pathlib.Path.read_text", return_value=json.dumps(mock_meta)),
    ):
        response = client.post("/api/compare/contribute?upload_id=test123")
        assert response.status_code == 200

        if mock_save.called:
            saved = mock_save.call_args[0][0]
            entry = list(saved["uploads"].values())[0]
            assert entry.get("uploader_email") == "claude.benatar@example.com"


# ── Issue 2: Pending page thumbnails clickable ──


def test_pending_thumbnails_wrapped_in_link(client, tmp_path, monkeypatch):
    """Pending upload thumbnails should be wrapped in <a> tags for click-to-open."""
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "data_path", tmp_path)

    pending_data = {
        "uploads": {
            "abc123": {
                "job_id": "abc123",
                "status": "pending",
                "uploader_email": "user@example.com",
                "source": "Compare Upload",
                "collection": "",
                "files": ["photo.jpg"],
                "file_count": 1,
                "submitted_at": "2026-03-13T00:00:00Z",
            }
        }
    }

    with (
        patch("app.main._check_admin", return_value=None),
        patch("app.admin_routes.get_current_user", return_value=None),
        patch("app.main.load_registry") as mock_reg,
        patch(
            "app.main._compute_sidebar_counts",
            return_value={
                "to_review": 0,
                "confirmed": 0,
                "skipped": 0,
                "dismissed": 0,
                "rejected": 0,
                "inbox": 0,
                "proposed": 0,
                "pending_uploads": 1,
                "proposals": 0,
                "discoveries": 0,
                "ready_to_confirm": 0,
                "rediscovered": 0,
                "unmatched": 0,
            },
        ),
        patch("app.main._load_pending_uploads", return_value=pending_data),
    ):
        mock_reg.return_value = MagicMock()
        response = client.get("/admin/pending")
        assert response.status_code == 200
        html = response.text
        # Verify thumbnail is wrapped in an anchor tag with target="_blank"
        assert 'target="_blank"' in html
        assert "staging-preview" in html
        assert 'data-testid="pending-thumb-abc123"' in html


# ── Issue 3: Rejection syncs to Supabase and retains staged bytes ──


def test_rejection_syncs_to_supabase(client, tmp_path, monkeypatch):
    """Rejecting an upload records review status while retaining the staged original."""
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "data_path", tmp_path)

    # Create a staged original that must survive rejection.
    staging_dir = tmp_path / "staging" / "job123"
    staging_dir.mkdir(parents=True)
    (staging_dir / "photo.jpg").write_bytes(b"fake")

    pending_data = {
        "uploads": {
            "job123": {
                "job_id": "job123",
                "status": "pending",
                "uploader_email": "user@example.com",
                "source": "Compare Upload",
                "files": ["photo.jpg"],
                "file_count": 1,
                "submitted_at": "2026-03-13T00:00:00Z",
            }
        }
    }

    sync = MagicMock()

    with (
        patch("app.main._check_admin", return_value=None),
        patch("app.admin_routes.get_current_user", return_value=None),
        patch("app.main._load_pending_uploads", return_value=pending_data),
        patch("app.main._save_pending_uploads"),
        patch("app.main.log_user_action"),
        patch("app.supabase_data.sync_pending_upload", sync),
    ):
        response = client.post("/admin/pending/job123/reject")
        assert response.status_code == 200
        assert "Rejected" in response.text

    sync.assert_called_once()
    job_id, record = sync.call_args.args
    assert job_id == "job123"
    assert record["status"] == "rejected"
    assert (staging_dir / "photo.jpg").read_bytes() == b"fake"


def test_rejection_preserves_metadata_in_json(client, tmp_path, monkeypatch):
    """Rejecting an upload keeps the JSON record with rejected status."""
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "data_path", tmp_path)

    pending_data = {
        "uploads": {
            "job456": {
                "job_id": "job456",
                "status": "pending",
                "uploader_email": "user@example.com",
                "source": "Compare Upload",
                "files": ["photo.jpg"],
                "file_count": 1,
                "submitted_at": "2026-03-13T00:00:00Z",
            }
        }
    }

    saved_data = {}

    def capture_save(data):
        saved_data.update(data)

    with (
        patch("app.main._check_admin", return_value=None),
        patch("app.admin_routes.get_current_user", return_value=None),
        patch("app.main._load_pending_uploads", return_value=pending_data),
        patch("app.main._save_pending_uploads", side_effect=capture_save),
        patch("app.main.log_user_action"),
        patch("app.supabase_data.sync_pending_upload"),
    ):
        response = client.post("/admin/pending/job456/reject")
        assert response.status_code == 200

    # Verify metadata was preserved with rejected status
    assert saved_data["uploads"]["job456"]["status"] == "rejected"
    assert "reviewed_at" in saved_data["uploads"]["job456"]
    assert saved_data["uploads"]["job456"]["uploader_email"] == "user@example.com"


# ── Issue 4: Pending-upload catalog contract ──


def test_sync_pending_upload_uses_live_columns_and_preserves_intake():
    from app.supabase_data import sync_pending_upload

    client = MagicMock()
    table = client.table.return_value
    table.upsert.return_value.execute.return_value = SimpleNamespace(data=[{}])
    intake = {
        "status": "staged",
        "uploader_email": "reviewer@example.com",
        "source": "Fixture album",
        "collection": "Fixture collection",
        "files": ["photo.jpg"],
        "manifest": [{"filename": "photo.jpg", "sha256": "a" * 64}],
    }

    with patch("app.supabase_data.get_supabase_client", return_value=client):
        assert sync_pending_upload("fixture-job", intake) is True

    client.table.assert_called_with("pending_uploads")
    table.upsert.assert_called_once()
    row = table.upsert.call_args.args[0]
    assert set(row) <= {
        "id", "job_id", "filename", "uploaded_by", "status", "source", "collection",
        "processing_result", "processed_at",
    }
    assert -(2**63) <= row["id"] < 0
    assert row["job_id"] == "fixture-job"
    assert row["filename"] == "photo.jpg"
    assert row["uploaded_by"] == intake["uploader_email"]
    assert row["status"] == intake["status"]
    assert row["source"] == intake["source"]
    assert row["collection"] == intake["collection"]
    assert row["processing_result"]["intake"] == {**intake, "job_id": "fixture-job"}
    assert table.upsert.call_args.kwargs == {"on_conflict": "id", "ignore_duplicates": True}


def test_sync_pending_upload_retries_same_job_with_scoped_update():
    from app.supabase_data import sync_pending_upload

    client = MagicMock()
    table = client.table.return_value
    table.upsert.return_value.execute.side_effect = [
        SimpleNamespace(data=[{}]),
        SimpleNamespace(data=[]),
    ]
    updates = table.update.return_value
    updates.eq.return_value = updates
    updates.execute.return_value = SimpleNamespace(data=[{}])
    intake = {"status": "staged", "submitted_by": "reviewer@example.com", "files": ["photo.jpg"]}
    reviewed = {**intake, "status": "rejected", "rejection_reason": "Duplicate"}

    with patch("app.supabase_data.get_supabase_client", return_value=client):
        assert sync_pending_upload("fixture-job", intake) is True
        assert sync_pending_upload("fixture-job", reviewed) is True

    first, second = [entry.args[0] for entry in table.upsert.call_args_list]
    assert first["id"] == second["id"]
    assert first["uploaded_by"] == "reviewer@example.com"
    table.update.assert_called_once()
    changed = table.update.call_args.args[0]
    assert changed["status"] == "rejected"
    assert changed["processing_result"]["intake"]["rejection_reason"] == "Duplicate"
    assert [(call.args[0], call.args[1]) for call in updates.eq.call_args_list] == [
        ("id", first["id"]), ("job_id", "fixture-job"),
    ]


def test_sync_pending_upload_does_not_acknowledge_unmatched_update():
    from app.supabase_data import sync_pending_upload

    client = MagicMock()
    table = client.table.return_value
    table.upsert.return_value.execute.return_value = SimpleNamespace(data=[])
    updates = table.update.return_value
    updates.eq.return_value = updates
    updates.execute.return_value = SimpleNamespace(data=[])

    with patch("app.supabase_data.get_supabase_client", return_value=client):
        assert sync_pending_upload("fixture-job", {"status": "staged", "files": ["photo.jpg"]}) is False
    table.update.assert_called_once()


def test_load_pending_upload_receipts_keeps_coherent_intake_only():
    from app.supabase_data import load_pending_upload_receipts

    client = MagicMock()
    query = client.table.return_value.select.return_value
    query.lt.return_value = query
    query.order.return_value = query
    accepted = {"job_id": "fixture-job", "status": "staged", "files": ["photo.jpg"]}
    query.execute.return_value = SimpleNamespace(data=[
        {"job_id": "fixture-job", "processing_result": {"intake": accepted}},
        {"job_id": "mismatch", "processing_result": {"intake": accepted}},
        {"job_id": "no-intake", "processing_result": {}},
    ])

    with patch("app.supabase_data.get_supabase_client", return_value=client):
        assert load_pending_upload_receipts() == {"fixture-job": accepted}
    query.lt.assert_called_once_with("id", 0)


def test_sync_pending_upload_derives_filename_from_files_list():
    from app.supabase_data import sync_pending_upload

    client = MagicMock()
    table = client.table.return_value
    table.upsert.return_value.execute.return_value = SimpleNamespace(data=[{}])

    with patch("app.supabase_data.get_supabase_client", return_value=client):
        assert sync_pending_upload("job3", {"files": ["photo.jpg"], "status": "pending"}) is True
    row = table.upsert.call_args.args[0]
    assert row["filename"] == "photo.jpg"


# ── Issue 5: Duplicate rejection safety ──


def test_reject_duplicate_does_not_affect_processed_upload(client, tmp_path, monkeypatch):
    """Rejecting a duplicate pending entry must not affect already-processed photos.

    Verifies that rejection keeps both the staged duplicate and processed original.
    """
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "data_path", tmp_path)

    # Simulate already-processed upload in uploads dir
    processed_dir = tmp_path / "uploads"
    processed_dir.mkdir(parents=True)
    processed_file = processed_dir / "unknown_1.jpg"
    processed_file.write_bytes(b"processed photo data")

    # Duplicate pending entry
    dup_staging = tmp_path / "staging" / "efea638c"
    dup_staging.mkdir(parents=True)
    (dup_staging / "unknown_1.jpg").write_bytes(b"duplicate staging data")

    pending_data = {
        "uploads": {
            "efea638c": {
                "job_id": "efea638c",
                "status": "pending",
                "uploader_email": "user@example.com",
                "source": "Compare Upload",
                "files": ["unknown_1.jpg"],
                "file_count": 1,
                "submitted_at": "2026-03-13T00:00:00Z",
            }
        }
    }

    with (
        patch("app.main._check_admin", return_value=None),
        patch("app.admin_routes.get_current_user", return_value=None),
        patch("app.main._load_pending_uploads", return_value=pending_data),
        patch("app.main._save_pending_uploads"),
        patch("app.main.log_user_action"),
        patch("app.supabase_data.sync_pending_upload"),
    ):
        response = client.post("/admin/pending/efea638c/reject")
        assert response.status_code == 200

    assert (dup_staging / "unknown_1.jpg").read_bytes() == b"duplicate staging data"
    # Already-processed file must be untouched
    assert processed_file.exists()
    assert processed_file.read_bytes() == b"processed photo data"
