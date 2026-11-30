"""Tests for restricted annotation intake and historical guest review."""

import pytest
import json
from starlette.testclient import TestClient
from unittest.mock import patch, MagicMock


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app)


@pytest.fixture
def tmp_annotations(tmp_path):
    """Create temp annotations file and patch data_path + cache."""
    from app.main import _invalidate_annotations_cache

    ann_path = tmp_path / "annotations.json"
    ann_path.write_text(json.dumps({"schema_version": 1, "annotations": {}}))
    _invalidate_annotations_cache()
    with patch("app.main.data_path", tmp_path):
        yield tmp_path
    _invalidate_annotations_cache()


ANNOTATION = {
    "target_type": "identity",
    "target_id": "test-id-123",
    "annotation_type": "name_suggestion",
    "value": "Sample Name",
}


class TestAnnotationIntake:
    def test_anonymous_submit_is_unauthorized(self, client, auth_enabled, no_user):
        resp = client.post("/api/annotations/submit", data=ANNOTATION, headers={"HX-Request": "true"})
        assert resp.status_code == 401

    def test_anonymous_submit_does_not_create_annotation(self, client, auth_enabled, no_user, tmp_annotations):
        client.post("/api/annotations/submit", data=ANNOTATION)
        assert json.loads((tmp_annotations / "annotations.json").read_text())["annotations"] == {}

    def test_admin_empty_value_is_rejected(self, client, auth_enabled, admin_user, tmp_annotations):
        resp = client.post("/api/annotations/submit", data={**ANNOTATION, "value": ""})
        assert resp.status_code == 400

    def test_signed_in_viewer_cannot_submit(self, client, auth_enabled, regular_user, tmp_annotations):
        resp = client.post("/api/annotations/submit", data=ANNOTATION)
        assert resp.status_code == 403
        assert json.loads((tmp_annotations / "annotations.json").read_text())["annotations"] == {}

    def test_admin_submit_preserves_attribution(self, client, auth_enabled, admin_user, tmp_annotations):
        resp = client.post("/api/annotations/submit", data=ANNOTATION)
        assert resp.status_code == 200
        saved, = json.loads((tmp_annotations / "annotations.json").read_text())["annotations"].values()
        assert saved["submitted_by"] == admin_user.email
        assert saved["status"] == "pending"

    def test_local_dev_submit_saves_as_local_dev(self, client, auth_disabled, no_user, tmp_annotations):
        resp = client.post("/api/annotations/submit", data=ANNOTATION)
        assert resp.status_code == 200
        saved, = json.loads((tmp_annotations / "annotations.json").read_text())["annotations"].values()
        assert saved["submitted_by"] == "local_dev"
        assert saved["status"] == "pending"


class TestRetiredAnnotationIntake:
    @pytest.mark.parametrize("route", ["guest-submit", "stash-and-login", "login-and-submit"])
    def test_retired_route_cannot_write_or_stash(self, client, auth_enabled, no_user, tmp_annotations, route):
        resp = client.post(f"/api/annotations/{route}", data=ANNOTATION)
        assert resp.status_code == 410
        assert "set-cookie" not in resp.headers
        assert json.loads((tmp_annotations / "annotations.json").read_text())["annotations"] == {}

    @pytest.mark.parametrize("route", ["guest-submit", "stash-and-login", "login-and-submit"])
    def test_retired_route_stays_closed_for_admin(self, client, auth_enabled, admin_user, tmp_annotations, route):
        resp = client.post(f"/api/annotations/{route}", data=ANNOTATION)
        assert resp.status_code == 410
        assert json.loads((tmp_annotations / "annotations.json").read_text())["annotations"] == {}


class TestAdminApprovalsGuest:
    """Tests for guest annotations in admin approvals."""

    def test_approvals_include_guest_annotations(self, client, tmp_annotations):
        """Admin approvals page shows pending_unverified annotations."""
        # First create a guest annotation
        from app.main import _invalidate_annotations_cache
        ann_data = {
            "schema_version": 1,
            "annotations": {
                "guest-ann-1": {
                    "annotation_id": "guest-ann-1",
                    "type": "name_suggestion",
                    "target_type": "identity",
                    "target_id": "test-id-123",
                    "value": "Leon Capeluto",
                    "confidence": "likely",
                    "reason": "",
                    "submitted_by": "anonymous",
                    "submitted_at": "2026-02-10T00:00:00+00:00",
                    "status": "pending_unverified",
                    "reviewed_by": None,
                    "reviewed_at": None,
                }
            }
        }
        (tmp_annotations / "annotations.json").write_text(json.dumps(ann_data))
        _invalidate_annotations_cache()

        with patch("app.main.is_auth_enabled", return_value=False):
            resp = client.get("/admin/approvals")
            assert resp.status_code == 200
            assert "Leon Capeluto" in resp.text

    def test_guest_badge_shown(self, client, tmp_annotations):
        """Guest badge appears for anonymous submissions."""
        from app.main import _invalidate_annotations_cache
        ann_data = {
            "schema_version": 1,
            "annotations": {
                "guest-ann-1": {
                    "annotation_id": "guest-ann-1",
                    "type": "name_suggestion",
                    "target_type": "identity",
                    "target_id": "test-id-123",
                    "value": "Leon Capeluto",
                    "confidence": "likely",
                    "reason": "",
                    "submitted_by": "anonymous",
                    "submitted_at": "2026-02-10T00:00:00+00:00",
                    "status": "pending_unverified",
                    "reviewed_by": None,
                    "reviewed_at": None,
                }
            }
        }
        (tmp_annotations / "annotations.json").write_text(json.dumps(ann_data))
        _invalidate_annotations_cache()

        with patch("app.main.is_auth_enabled", return_value=False):
            resp = client.get("/admin/approvals")
            assert resp.status_code == 200
            assert "Guest" in resp.text
