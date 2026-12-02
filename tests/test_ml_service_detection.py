"""Tests for ML service detection wrapper in core/ingest_inbox.py (Session 117).

Verifies that detect_faces() correctly:
1. Uses ML service when configured
2. Falls back to local when not configured
3. Falls back to local on ML service errors
4. Transforms ML service response to correct PFE format
"""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from PIL import Image

from core.ingest_inbox import detect_faces


@pytest.fixture
def fixture_photo(tmp_path):
    path = tmp_path / "fixture.jpg"
    Image.new("RGB", (12, 10), "white").save(path)
    return path


def _run_in_worker(func, *args):
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(func, *args).result()


def _detect_with_idle_event_loop(fixture_photo, prefer_hybrid):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return detect_faces(fixture_photo, prefer_hybrid=prefer_hybrid)
    finally:
        asyncio.set_event_loop(None)
        loop.close()


class TestDetectFacesFeatureFlag:
    """Test the configured service and local fallback boundaries."""

    def test_uses_local_when_not_configured(self, fixture_photo):
        service = MagicMock(is_configured=False, detect_and_embed=AsyncMock(), close=AsyncMock())
        with (
            patch("core.ml_client.MLServiceClient", return_value=service),
            patch("core.ingest_inbox.extract_faces", return_value=([], 12, 10)) as local,
        ):
            assert _run_in_worker(detect_faces, fixture_photo) == ([], 12, 10)
        service.detect_and_embed.assert_not_called()
        local.assert_called_once_with(fixture_photo, prefer_hybrid=False)

    @pytest.mark.parametrize(
        ("detect", "error"),
        [(detect_faces, ConnectionError("timeout")), (_detect_with_idle_event_loop, RuntimeError("provider failed"))],
    )
    def test_falls_back_once_on_ml_service_error(self, fixture_photo, detect, error):
        service = MagicMock(
            is_configured=True, detect_and_embed=AsyncMock(side_effect=error), close=AsyncMock()
        )
        with (
            patch("core.ml_client.MLServiceClient", return_value=service),
            patch("core.ingest_inbox.extract_faces", return_value=([], 12, 10)) as local,
        ):
            assert _run_in_worker(detect, fixture_photo, True) == ([], 12, 10)
        service.detect_and_embed.assert_awaited_once_with(str(fixture_photo))
        service.close.assert_awaited_once_with()
        local.assert_called_once_with(fixture_photo, prefer_hybrid=True)

    def test_skips_remote_in_active_event_loop(self, fixture_photo):
        service = MagicMock(is_configured=True, detect_and_embed=AsyncMock(), close=AsyncMock())

        async def call_from_event_loop():
            return detect_faces(fixture_photo, prefer_hybrid=True)

        with (
            patch("core.ml_client.MLServiceClient", return_value=service),
            patch("core.ingest_inbox.extract_faces", return_value=([], 12, 10)) as local,
        ):
            assert _run_in_worker(asyncio.run, call_from_event_loop()) == ([], 12, 10)
        service.detect_and_embed.assert_not_called()
        local.assert_called_once_with(fixture_photo, prefer_hybrid=True)


class TestTransformMLResponse:
    """Test conversion of service output to PFE format from a worker."""

    @staticmethod
    def _make_ml_response(num_faces=1):
        faces = []
        for i in range(num_faces):
            embedding = np.arange(1 + i, 513 + i, dtype=np.float32)
            faces.append(
                {
                    "bbox": [10 + i * 50, 20, 60 + i * 50, 80],
                    "det_score": 0.95 - i * 0.1,
                    "quality": float(np.linalg.norm(embedding)),
                    "embedding": embedding.tolist(),
                }
            )
        return {
            "faces": faces,
            "image_size": {"width": 640, "height": 480},
            "processing_time_ms": 150,
        }

    @staticmethod
    def _detect(fixture_photo, response):
        service = MagicMock(is_configured=True, detect_and_embed=AsyncMock(return_value=response), close=AsyncMock())
        with (
            patch("core.ml_client.MLServiceClient", return_value=service),
            patch("core.ingest_inbox.extract_faces") as local,
        ):
            result = _run_in_worker(detect_faces, fixture_photo)
        service.detect_and_embed.assert_awaited_once_with(str(fixture_photo))
        service.close.assert_awaited_once_with()
        local.assert_not_called()
        return result

    def test_transformed_face_has_required_keys(self, fixture_photo):
        faces, _, _ = self._detect(fixture_photo, self._make_ml_response())
        face, = faces
        assert {"mu", "sigma_sq", "det_score", "bbox", "filename", "filepath", "quality"} <= face.keys()
        assert face["filename"] == fixture_photo.name
        assert face["filepath"] == str(fixture_photo)

    def test_embedding_is_normalized(self, fixture_photo):
        faces, _, _ = self._detect(fixture_photo, self._make_ml_response())
        assert np.linalg.norm(faces[0]["mu"]) == pytest.approx(1.0)

    def test_normalized_service_vector_retains_original_quality(self, fixture_photo):
        response = self._make_ml_response()
        entry = response["faces"][0]
        vector = np.array(entry["embedding"])
        entry["embedding"] = (vector / np.linalg.norm(vector)).tolist()
        entry["quality"] = 24.5
        faces, _, _ = self._detect(fixture_photo, response)
        assert np.linalg.norm(faces[0]["mu"]) == pytest.approx(1.0)
        assert faces[0]["quality"] == 24.5

    def test_embedding_is_512_dim(self, fixture_photo):
        faces, _, _ = self._detect(fixture_photo, self._make_ml_response())
        assert faces[0]["mu"].shape == (512,)
        assert faces[0]["mu"].dtype == np.float32

    def test_image_dimensions_returned(self, fixture_photo):
        _, width, height = self._detect(fixture_photo, self._make_ml_response())
        assert (width, height) == (640, 480)

    def test_multiple_faces(self, fixture_photo):
        faces, _, _ = self._detect(fixture_photo, self._make_ml_response(num_faces=3))
        assert len(faces) == 3

    def test_zero_faces(self, fixture_photo):
        assert self._detect(fixture_photo, self._make_ml_response(num_faces=0)) == ([], 640, 480)

    def test_det_score_preserved(self, fixture_photo):
        response = self._make_ml_response()
        response["faces"][0]["det_score"] = 0.87
        faces, _, _ = self._detect(fixture_photo, response)
        assert faces[0]["det_score"] == 0.87

    def test_bbox_preserved(self, fixture_photo):
        response = self._make_ml_response()
        response["faces"][0]["bbox"] = [10, 20, 100, 150]
        faces, _, _ = self._detect(fixture_photo, response)
        assert faces[0]["bbox"] == [10, 20, 100, 150]


class TestMLHealthEndpoint:
    """Test the /api/admin/ml-health endpoint."""

    def test_ml_health_not_configured(self):
        """Returns not_configured when ML_SERVICE_URL is empty."""
        from app.main import app as fasthtml_app
        from starlette.testclient import TestClient

        with (
            patch("app.admin_routes._main_mod._check_admin", return_value=None),
            patch.dict(os.environ, {"ML_SERVICE_URL": ""}, clear=False),
        ):
            client = TestClient(fasthtml_app)
            resp = client.get("/api/admin/ml-health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "not_configured"

    def test_ml_health_connected(self):
        """Returns connected when ML service responds."""
        from app.main import app as fasthtml_app
        from starlette.testclient import TestClient

        with (
            patch("app.admin_routes._main_mod._check_admin", return_value=None),
            patch.dict(os.environ, {"ML_SERVICE_URL": "http://ml:5002"}, clear=False),
            patch(
                "app.admin_routes._run_ml_client_async",
                return_value={"status": "ok", "version": "0.1.0"},
            ),
        ):
            client = TestClient(fasthtml_app)
            resp = client.get("/api/admin/ml-health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "connected"
            assert data["ml_service"]["status"] == "ok"

    def test_ml_health_unreachable(self):
        """Returns unreachable when ML service is down."""
        from app.main import app as fasthtml_app
        from starlette.testclient import TestClient

        with (
            patch("app.admin_routes._main_mod._check_admin", return_value=None),
            patch.dict(os.environ, {"ML_SERVICE_URL": "http://ml:5002"}, clear=False),
            patch(
                "app.admin_routes._run_ml_client_async",
                side_effect=Exception("Connection refused"),
            ),
        ):
            client = TestClient(fasthtml_app)
            resp = client.get("/api/admin/ml-health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "unreachable"
            assert "Connection refused" in data["error"]

    def test_ml_health_requires_admin(self):
        """Non-admin users should be denied."""
        from app.main import app as fasthtml_app
        from starlette.testclient import TestClient
        from starlette.responses import Response

        with patch(
            "app.admin_routes._main_mod._check_admin",
            return_value=Response("Forbidden", status_code=403),
        ):
            client = TestClient(fasthtml_app)
            resp = client.get("/api/admin/ml-health")
            assert resp.status_code == 403
