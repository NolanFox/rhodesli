"""Tests for scripts/backup_volume_to_r2.py — R2 volume backup."""

import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

# We need to patch env vars and imports before importing the module
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def data_dir(tmp_path):
    """Create a temporary data directory with sample files."""
    d = tmp_path / "data"
    d.mkdir()
    # identities.json
    (d / "identities.json").write_text(json.dumps({"schema_version": 1, "history": [], "identities": {}}))
    # photo_index.json
    (d / "photo_index.json").write_text(json.dumps({"schema_version": 1, "face_to_photo": {}, "photos": {}}))
    # embeddings.npy
    np.save(str(d / "embeddings.npy"), np.array([{"face_id": "test"}], dtype=object))
    # date_labels.json
    (d / "date_labels.json").write_text(json.dumps({"photo1": {"label": "1940s"}}))
    # photo_locations.json
    (d / "photo_locations.json").write_text(json.dumps({"photo1": {"location": "Rhodes"}}))
    return d


@pytest.fixture
def data_dir_partial(tmp_path):
    """Data directory with only some files."""
    d = tmp_path / "data"
    d.mkdir()
    (d / "identities.json").write_text(json.dumps({"schema_version": 1, "history": [], "identities": {}}))
    (d / "photo_index.json").write_text(json.dumps({"schema_version": 1, "face_to_photo": {}, "photos": {}}))
    # Missing: embeddings.npy, date_labels.json, photo_locations.json
    return d


# ---------------------------------------------------------------------------
# Test: File selection
# ---------------------------------------------------------------------------


class TestFileSelection:
    def test_all_files_found(self, data_dir):
        from scripts.backup_volume_to_r2 import get_files_to_backup

        files = get_files_to_backup(data_dir)
        names = [name for _, name in files]
        assert "identities.json" in names
        assert "photo_index.json" in names
        assert "embeddings.npy" in names
        assert "date_labels.json" in names
        assert "photo_locations.json" in names
        assert len(files) == 5

    def test_missing_files_skipped(self, data_dir_partial):
        from scripts.backup_volume_to_r2 import get_files_to_backup

        files = get_files_to_backup(data_dir_partial)
        names = [name for _, name in files]
        assert "identities.json" in names
        assert "photo_index.json" in names
        assert "embeddings.npy" not in names
        assert len(files) == 2

    def test_empty_dir(self, tmp_path):
        from scripts.backup_volume_to_r2 import get_files_to_backup

        empty = tmp_path / "empty"
        empty.mkdir()
        files = get_files_to_backup(empty)
        assert files == []

    def test_backup_files_list_is_complete(self):
        from scripts.backup_volume_to_r2 import BACKUP_FILES

        expected = [
            "identities.json",
            "photo_index.json",
            "embeddings.npy",
            "date_labels.json",
            "photo_locations.json",
        ]
        assert BACKUP_FILES == expected


# ---------------------------------------------------------------------------
# Test: R2 key generation
# ---------------------------------------------------------------------------


class TestKeyGeneration:
    def test_basic_key(self):
        from scripts.backup_volume_to_r2 import get_backup_key

        key = get_backup_key("2026-03-05", "identities.json")
        assert key == "backups/2026-03-05/identities.json"

    def test_npy_key(self):
        from scripts.backup_volume_to_r2 import get_backup_key

        key = get_backup_key("2026-01-01", "embeddings.npy")
        assert key == "backups/2026-01-01/embeddings.npy"

    def test_prefix_is_consistent(self):
        from scripts.backup_volume_to_r2 import BACKUP_PREFIX, get_backup_key

        key = get_backup_key("2026-03-05", "photo_index.json")
        assert key.startswith(f"{BACKUP_PREFIX}/")

    def test_different_dates_produce_different_keys(self):
        from scripts.backup_volume_to_r2 import get_backup_key

        k1 = get_backup_key("2026-03-01", "identities.json")
        k2 = get_backup_key("2026-03-02", "identities.json")
        assert k1 != k2


# ---------------------------------------------------------------------------
# Test: Pruning logic
# ---------------------------------------------------------------------------


def _make_client(dates=(), filename="identities.json"):
    """Serve both roots from the same in-memory objects, including actual PUT bytes."""
    client = MagicMock()
    objects = {f"backups/{day}/{filename}": (b"{}", {}) for day in dates}

    def put_object(*, Key, Body, Metadata, **kwargs):
        objects[Key] = (Body, Metadata.copy())
        return {}

    def list_objects_v2(*, Prefix, Delimiter=None, **kwargs):
        keys = sorted(key for key in objects if key.startswith(Prefix))
        if Delimiter:
            groups = sorted({Prefix + key[len(Prefix) :].split(Delimiter)[0] + Delimiter for key in keys})
            return {"CommonPrefixes": [{"Prefix": group} for group in groups]}
        return {"Contents": [{"Key": key, "Size": len(objects[key][0])} for key in keys]}

    def get_object(*, Key, **kwargs):
        data, metadata = objects[Key]
        return {"Body": BytesIO(data), "ContentLength": len(data), "Metadata": metadata.copy()}

    def delete_objects(*, Delete, **kwargs):
        for item in Delete["Objects"]:
            del objects[item["Key"]]
        return {}

    client.put_object.side_effect = put_object
    client.list_objects_v2.side_effect = list_objects_v2
    client.get_object.side_effect = get_object
    client.delete_objects.side_effect = delete_objects
    return client


def _run_backup(client, data_dir):
    from scripts import backup_volume_to_r2 as backup

    with (
        patch.object(backup, "can_write_r2", return_value=True),
        patch.object(backup, "R2_BUCKET_NAME", "test-bucket"),
        patch.object(backup, "_get_r2_client", return_value=client),
    ):
        return backup.run_backup(dry_run=False, data_dir=data_dir)


class TestPruning:
    def test_prune_old_dates(self, data_dir):
        today = datetime.now(timezone.utc)
        old_date = (today - timedelta(days=10)).strftime("%Y-%m-%d")
        recent_date = (today - timedelta(days=2)).strftime("%Y-%m-%d")
        today_str = today.strftime("%Y-%m-%d")

        client = _make_client([old_date, recent_date, today_str])
        result = _run_backup(client, data_dir)
        assert result["errors"] == []
        assert result["uploaded"] == client.get_object.call_count == 5
        pruned = result["pruned"]
        assert pruned == 1
        client.delete_objects.assert_called_once_with(
            Bucket="test-bucket", Delete={"Objects": [{"Key": f"backups/{old_date}/identities.json"}], "Quiet": True}
        )

    def test_live_prune_requires_verified_replacement(self):
        from scripts.backup_volume_to_r2 import prune_old_backups

        client = _make_client(["2000-01-01"])
        with pytest.raises(ValueError, match="without a new generation"):
            prune_old_backups(client, "test-bucket", retention_days=7, dry_run=False)
        client.delete_objects.assert_not_called()

    @pytest.mark.parametrize("age,retention", [(10, 7), (4, 3)])
    def test_unknown_file_blocks_dry_run(self, age, retention):
        from scripts.backup_volume_to_r2 import prune_old_backups

        day = (datetime.now(timezone.utc) - timedelta(days=age)).strftime("%Y-%m-%d")
        client = _make_client([day], "test.json")
        with pytest.raises(ValueError, match="Unexpected or duplicate key"):
            prune_old_backups(client, "test-bucket", retention_days=retention, dry_run=True)
        client.delete_objects.assert_not_called()

    def test_unknown_file_blocks_live_prune_after_verification(self, data_dir):
        client = _make_client(["2000-01-01", "2000-01-02"])
        client.put_object(Bucket="test-bucket", Key="backups/2000-01-02/test.json", Body=b"{}", Metadata={})
        result = _run_backup(client, data_dir)
        assert result["uploaded"] == client.get_object.call_count == 5
        assert "Unexpected or duplicate key" in result["errors"][0]
        assert result["pruned"] == 0
        client.delete_objects.assert_not_called()

    def test_legacy_uploader_prunes_only_legacy_root(self, data_dir):
        from scripts import backup_to_r2 as legacy

        client = _make_client()
        result = _run_backup(client, data_dir)
        assert result["errors"] == []
        uploaded = {call.kwargs["Key"]: call.kwargs["Body"] for call in client.put_object.call_args_list}
        assert len(uploaded) == 5

        # Seed a legacy deletion control, then age both sets past the legacy cutoff.
        client.put_object(Bucket="test-bucket", Key="backups/2000-01-01/identities.json", Body=b"{}", Metadata={})
        paginate = client.get_paginator.return_value.paginate
        paginate.side_effect = lambda **kwargs: [client.list_objects_v2(**kwargs)]
        with patch.object(legacy, "datetime") as clock:
            clock.now.return_value = datetime.now(timezone.utc) + timedelta(days=legacy.MAX_BACKUP_AGE_DAYS + 2)
            assert legacy.backup_files(client, "test-bucket", data_dir, dry_run=False) == (5, 0)
            assert legacy.prune_old_backups(client, "test-bucket", dry_run=False) == 1

        assert [call.kwargs["Prefix"] for call in paginate.call_args_list] == ["backups/", "backups/2000-01-01/"]
        client.delete_objects.assert_called_once_with(
            Bucket="test-bucket", Delete={"Objects": [{"Key": "backups/2000-01-01/identities.json"}]}
        )
        for key, data in uploaded.items():
            assert key.startswith("volume-backups/")
            assert client.get_object(Bucket="test-bucket", Key=key)["Body"].read() == data

    def test_nothing_to_prune(self):
        from scripts.backup_volume_to_r2 import prune_old_backups

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")

        client = _make_client([yesterday, today])
        pruned = prune_old_backups(client, "test-bucket", retention_days=7, dry_run=True)
        assert pruned == 0

    def test_prune_dry_run_does_not_delete(self):
        from scripts.backup_volume_to_r2 import prune_old_backups

        old_date = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d")
        client = _make_client([old_date])
        pruned = prune_old_backups(client, "test-bucket", retention_days=7, dry_run=True)
        assert pruned == 1
        # delete_objects should NOT have been called
        client.delete_objects.assert_not_called()

    def test_empty_backup_list(self):
        from scripts.backup_volume_to_r2 import prune_old_backups

        client = MagicMock()
        client.list_objects_v2.return_value = {}
        pruned = prune_old_backups(client, "test-bucket", retention_days=7, dry_run=True)
        assert pruned == 0

    def test_retention_days_configurable(self):
        from scripts.backup_volume_to_r2 import prune_old_backups

        today = datetime.now(timezone.utc)
        # 4 days old — should survive 7-day retention but not 3-day
        date_4d = (today - timedelta(days=4)).strftime("%Y-%m-%d")

        client = _make_client([date_4d])
        # 7-day retention: should NOT prune
        pruned = prune_old_backups(client, "test-bucket", retention_days=7, dry_run=True)
        assert pruned == 0

        # 3-day retention: should prune
        client2 = _make_client([date_4d])
        pruned = prune_old_backups(client2, "test-bucket", retention_days=3, dry_run=True)
        assert pruned == 1


# ---------------------------------------------------------------------------
# Test: List backup dates
# ---------------------------------------------------------------------------


class TestListBackupDates:
    def test_parses_dates(self):
        from scripts.backup_volume_to_r2 import list_backup_dates

        client = MagicMock()
        client.list_objects_v2.return_value = {
            "CommonPrefixes": [
                {"Prefix": "backups/2026-03-01/"},
                {"Prefix": "backups/2026-03-05/"},
                {"Prefix": "backups/2026-03-03/"},
            ]
        }
        dates = list_backup_dates(client, "test-bucket")
        assert dates == ["2026-03-01", "2026-03-03", "2026-03-05"]

    def test_ignores_invalid_dates(self):
        from scripts.backup_volume_to_r2 import list_backup_dates

        client = MagicMock()
        client.list_objects_v2.return_value = {
            "CommonPrefixes": [
                {"Prefix": "backups/2026-03-01/"},
                {"Prefix": "backups/not-a-date/"},
                {"Prefix": "backups/2026-13-99/"},
            ]
        }
        dates = list_backup_dates(client, "test-bucket")
        assert dates == ["2026-03-01"]

    def test_handles_api_error(self):
        from scripts.backup_volume_to_r2 import list_backup_dates

        client = MagicMock()
        client.list_objects_v2.side_effect = Exception("API error")
        dates = list_backup_dates(client, "test-bucket")
        assert dates == []


# ---------------------------------------------------------------------------
# Test: Delete backup date
# ---------------------------------------------------------------------------


class TestDeleteBackupDate:
    def test_delete_live(self):
        from scripts.backup_volume_to_r2 import delete_backup_date

        client = MagicMock()
        client.list_objects_v2.return_value = {
            "Contents": [
                {"Key": "backups/2026-03-01/identities.json"},
                {"Key": "backups/2026-03-01/photo_index.json"},
            ]
        }
        deleted = delete_backup_date(client, "test-bucket", "2026-03-01", dry_run=False)
        assert deleted == 2
        client.delete_objects.assert_called_once()

    def test_delete_dry_run(self):
        from scripts.backup_volume_to_r2 import delete_backup_date

        client = MagicMock()
        client.list_objects_v2.return_value = {"Contents": [{"Key": "backups/2026-03-01/identities.json"}]}
        deleted = delete_backup_date(client, "test-bucket", "2026-03-01", dry_run=True)
        assert deleted == 1
        client.delete_objects.assert_not_called()

    def test_empty_prefix(self):
        from scripts.backup_volume_to_r2 import delete_backup_date

        client = MagicMock()
        client.list_objects_v2.return_value = {"Contents": []}
        deleted = delete_backup_date(client, "test-bucket", "2026-03-01", dry_run=False)
        assert deleted == 0


# ---------------------------------------------------------------------------
# Test: Full backup run (mocked R2)
# ---------------------------------------------------------------------------


class TestRunBackup:
    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=False)
    def test_skips_when_no_r2_creds(self, mock_can, data_dir):
        from scripts.backup_volume_to_r2 import run_backup

        result = run_backup(dry_run=True, data_dir=data_dir)
        assert len(result["errors"]) == 1
        assert "credentials" in result["errors"][0]

    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=True)
    def test_skips_when_no_files(self, mock_can, tmp_path):
        from scripts.backup_volume_to_r2 import run_backup

        empty = tmp_path / "empty"
        empty.mkdir()
        result = run_backup(dry_run=True, data_dir=empty)
        assert len(result["errors"]) == 1
        assert "No data files" in result["errors"][0]

    @patch("scripts.backup_volume_to_r2._get_r2_client")
    @patch("scripts.backup_volume_to_r2.R2_BUCKET_NAME", "test-bucket")
    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=True)
    def test_dry_run_uploads_nothing(self, mock_can, mock_client, data_dir):
        from scripts.backup_volume_to_r2 import run_backup

        client = MagicMock()
        client.list_objects_v2.return_value = {}
        mock_client.return_value = client

        result = run_backup(dry_run=True, data_dir=data_dir)
        assert result["uploaded"] == 5
        # put_object should NOT be called in dry-run
        client.put_object.assert_not_called()

    @patch("scripts.backup_volume_to_r2._get_r2_client")
    @patch("scripts.backup_volume_to_r2.R2_BUCKET_NAME", "test-bucket")
    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=True)
    def test_execute_uploads_files(self, mock_can, mock_client, data_dir):
        from scripts.backup_volume_to_r2 import run_backup

        client = _make_client()
        mock_client.return_value = client

        result = run_backup(dry_run=False, data_dir=data_dir)
        assert result["uploaded"] == 5
        assert client.put_object.call_count == 5
        assert result["errors"] == []
        uploaded_keys = {call.kwargs["Key"] for call in client.put_object.call_args_list}
        assert len(uploaded_keys) == 5
        assert {call.kwargs["Key"] for call in client.get_object.call_args_list} == uploaded_keys

    @pytest.mark.parametrize("fault", ["empty_listing", "empty_body"])
    def test_empty_read_back_blocks_pruning(self, data_dir, fault):
        client = _make_client(["2000-01-01"])
        if fault == "empty_listing":
            list_objects = client.list_objects_v2.side_effect

            def empty_listing(**kwargs):
                if kwargs["Prefix"].startswith("volume-backups/") and "Delimiter" not in kwargs:
                    return {}
                return list_objects(**kwargs)

            client.list_objects_v2.side_effect = empty_listing
        else:
            get_object = client.get_object.side_effect

            def empty_body(**kwargs):
                response = get_object(**kwargs)
                response["Body"] = BytesIO()
                return response

            client.get_object.side_effect = empty_body

        result = _run_backup(client, data_dir)
        assert result["uploaded"] == 5
        expected = "membership or size mismatch" if fault == "empty_listing" else "Remote content mismatch"
        assert expected in result["errors"][0]
        assert result["pruned"] == 0
        client.delete_objects.assert_not_called()

    @patch("scripts.backup_volume_to_r2._get_r2_client")
    @patch("scripts.backup_volume_to_r2.R2_BUCKET_NAME", "test-bucket")
    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=True)
    def test_upload_error_captured(self, mock_can, mock_client, data_dir):
        from scripts.backup_volume_to_r2 import run_backup

        client = _make_client(["2000-01-01"])
        client.put_object.side_effect = Exception("Network error")
        mock_client.return_value = client

        result = run_backup(dry_run=False, data_dir=data_dir)
        assert result["uploaded"] == 0
        assert len(result["errors"]) == 5
        assert result["pruned"] == 0
        client.delete_objects.assert_not_called()

    @patch("scripts.backup_volume_to_r2._get_r2_client")
    @patch("scripts.backup_volume_to_r2.R2_BUCKET_NAME", "test-bucket")
    @patch("scripts.backup_volume_to_r2.can_write_r2", return_value=True)
    def test_content_type_set_correctly(self, mock_can, mock_client, data_dir):
        from scripts.backup_volume_to_r2 import run_backup

        client = _make_client()
        mock_client.return_value = client

        result = run_backup(dry_run=False, data_dir=data_dir)
        assert result["errors"] == []
        assert client.put_object.call_count == 5

        # Check that JSON files got application/json content type
        calls = client.put_object.call_args_list
        for call in calls:
            key = call[1]["Key"] if "Key" in call[1] else call[0][0]
            ct = call[1].get("ContentType", "")
            if key.endswith(".json"):
                assert ct == "application/json"
            elif key.endswith(".npy"):
                assert ct == "application/octet-stream"
