"""Tests for F-MOD-001: Video Ingestion from URL or File Upload.

Covers behavioral expectations from the feature spec:
  - POST /api/ingest/url with non-instagram.com domain → 422 with ErrorResponse
  - POST /api/ingest/url with valid instagram.com URL → 202 with {id, status: "pending"}
  - yt-dlp subprocess failure (any error) → job status becomes "error"
  - POST /api/ingest/upload with oversized file → 422 "File exceeds 500MB limit"
  - POST /api/ingest/upload with non-video MIME → 422 "Downloaded file is not a supported video format"
  - POST /api/ingest/upload with valid video → 202 with IngestJobResponse
  - GET /api/ingest/{id}/status with known ID → 200 with job fields
  - GET /api/ingest/{id}/status with unknown ID → 404 with ErrorResponse

Naming convention: test_f_mod_001_<short_description> so that
``pytest -k f_mod_001`` selects exactly this feature's tests.
"""
from __future__ import annotations

import os
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

# ── Minimal video bytes that filetype identifies as video/mp4 ──────────────────
# Structure: ftyp box (box_size=24, type='ftyp', major_brand='isom', compat='isomiso2')
# filetype Mp4 matcher: buf[4:8] == b'ftyp' AND buf[8:12] in (..., b'isom', ...)
MINIMAL_MP4_BYTES = (
    b"\x00\x00\x00\x18"  # box size: 24 bytes (big-endian uint32)
    b"ftyp"              # box type at offset 4 → triggers filetype Mp4 match
    b"isom"              # major brand at offset 8 → in Mp4 matcher's list
    b"\x00\x00\x02\x00"  # minor version
    b"isomiso2"          # compatible brands
)

# Bytes that filetype identifies as image/png (not video)
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"


# ── Module-level fixtures ─────────────────────────────────────────────────────


@pytest.fixture(scope="module", autouse=True)
def ensure_tables() -> None:
    """Create all ORM tables in the test database before any test in this module."""
    from sqlalchemy import create_engine

    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client for the FastAPI application.

    main.py calls check_env() at import time; env vars are set by conftest.py.
    """
    import main

    return TestClient(main.app)


# ── Status endpoint tests ─────────────────────────────────────────────────────


class TestFMod001StatusEndpoint:
    """GET /api/ingest/{id}/status contract."""

    def test_f_mod_001_status_unknown_id_returns_404(self, client: TestClient) -> None:
        """GET /api/ingest/{id}/status with an unknown UUID returns HTTP 404."""
        response = client.get("/api/ingest/00000000-0000-0000-0000-000000000000/status")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_001_status_known_id_returns_200(self, client: TestClient) -> None:
        """GET /api/ingest/{id}/status for an existing job returns HTTP 200 with fields."""
        # Create a job via the upload endpoint so we have a known ID
        resp = client.post(
            "/api/ingest/upload",
            files={"file": ("status_test.mp4", BytesIO(MINIMAL_MP4_BYTES), "video/mp4")},
        )
        assert resp.status_code == 202, f"Upload failed: {resp.text}"
        job_id = resp.json()["id"]

        status_resp = client.get(f"/api/ingest/{job_id}/status")
        assert status_resp.status_code == 200
        data = status_resp.json()
        assert data["id"] == job_id
        assert "status" in data
        assert "source_type" in data

    def test_f_mod_001_status_error_response_has_required_fields(
        self, client: TestClient
    ) -> None:
        """404 response for unknown job has both 'error' and 'message' fields."""
        response = client.get("/api/ingest/nonexistent-uuid-f-mod-001/status")
        assert response.status_code == 404
        data = response.json()
        # ErrorResponse requires: error (machine code), message (human text)
        assert isinstance(data["error"], str) and len(data["error"]) > 0
        assert isinstance(data["message"], str) and len(data["message"]) > 0


# ── URL ingest endpoint tests ─────────────────────────────────────────────────


class TestFMod001UrlIngest:
    """POST /api/ingest/url contract."""

    def test_f_mod_001_url_non_instagram_domain_returns_422(
        self, client: TestClient
    ) -> None:
        """Non-instagram.com domain returns HTTP 422 with a descriptive error message."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
        )
        assert response.status_code == 422
        data = response.json()
        assert "message" in data
        assert "instagram.com" in data["message"].lower() or "instagram" in data["message"]

    def test_f_mod_001_url_non_instagram_error_message_content(
        self, client: TestClient
    ) -> None:
        """Error message is exactly 'URL must be a public instagram.com Reel'."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://tiktok.com/@user/video/12345"},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["message"] == "URL must be a public instagram.com Reel"

    def test_f_mod_001_url_valid_instagram_returns_202(
        self, client: TestClient
    ) -> None:
        """Valid instagram.com URL returns HTTP 202 with {id, status: 'pending'}."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://www.instagram.com/reel/FAKE_ID_F_MOD_001_TEST/"},
        )
        assert response.status_code == 202
        data = response.json()
        assert "id" in data
        assert len(data["id"]) > 0

    def test_f_mod_001_url_valid_instagram_initial_status_pending(
        self, client: TestClient
    ) -> None:
        """The immediate 202 response contains status='pending' (job just created)."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://www.instagram.com/reel/FAKE_ID_PENDING_TEST/"},
        )
        assert response.status_code == 202
        data = response.json()
        # The API response body is serialized with status=pending at creation time
        assert data["status"] == "pending"

    def test_f_mod_001_url_ytdlp_failure_sets_error_status(
        self, client: TestClient
    ) -> None:
        """When yt-dlp subprocess fails (any error), job status transitions to 'error'.

        This test is reliable in both environments:
        - yt-dlp not installed: FileNotFoundError → status=error (instant)
        - yt-dlp installed, fake URL: non-zero exit code → status=error (fast)
        """
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://www.instagram.com/reel/NONEXISTENT_REEL_F_MOD_001/"},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        # BackgroundTasks in TestClient complete synchronously before client.post() returns.
        # By this point the background task has run and updated the DB.
        status_resp = client.get(f"/api/ingest/{job_id}/status")
        data = status_resp.json()
        assert data["status"] == "error"
        assert data["error_message"] is not None
        assert len(data["error_message"]) > 0

    def test_f_mod_001_url_non_http_scheme_returns_422(
        self, client: TestClient
    ) -> None:
        """URL with non-http scheme is rejected."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "ftp://instagram.com/reel/test/"},
        )
        assert response.status_code == 422

    def test_f_mod_001_url_job_stored_in_db(self, client: TestClient) -> None:
        """A submitted URL job is persisted in the DB and retrievable via status endpoint."""
        response = client.post(
            "/api/ingest/url",
            json={"url": "https://www.instagram.com/reel/DB_TEST_F_MOD_001/"},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        status_resp = client.get(f"/api/ingest/{job_id}/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["id"] == job_id
        assert status_resp.json()["source_type"] == "url"


# ── Upload ingest endpoint tests ──────────────────────────────────────────────


class TestFMod001UploadIngest:
    """POST /api/ingest/upload contract."""

    def test_f_mod_001_upload_valid_video_returns_202(
        self, client: TestClient
    ) -> None:
        """Valid MP4 upload (≤500MB) returns HTTP 202 with IngestJobResponse."""
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("clip.mp4", BytesIO(MINIMAL_MP4_BYTES), "video/mp4")},
        )
        assert response.status_code == 202
        data = response.json()
        assert "id" in data
        assert "status" in data

    def test_f_mod_001_upload_valid_returns_job_id(
        self, client: TestClient
    ) -> None:
        """202 response contains a non-empty job id string."""
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("clip2.mp4", BytesIO(MINIMAL_MP4_BYTES), "video/mp4")},
        )
        assert response.status_code == 202
        data = response.json()
        assert isinstance(data["id"], str)
        assert len(data["id"]) > 0

    def test_f_mod_001_upload_oversized_returns_422(
        self, client: TestClient
    ) -> None:
        """File exceeding 500MB returns HTTP 422 with message 'File exceeds 500MB limit'."""
        # Simulate size > 500MB by using a 500MB+1B fake payload.
        # We send real bytes to avoid short-circuit in reading.
        # To keep test fast, use a 500MB+1 sized BytesIO (sparse).
        # Actually, we override just the size check — use 501MB of zeros via a wrapper.
        # FastAPI reads the whole file — use a small number of real bytes but patch
        # the size. Instead, test with actual oversized content check:
        # 500 MB = 524_288_000 bytes — we send just enough bytes to exceed the limit.
        # For test speed, we construct a BytesIO that returns the right len() by
        # subclassing. However, the cleanest approach: we test the exact limit boundary
        # by sending MAX_BYTES + 1 bytes of content. For speed, we can create a BytesIO
        # that reads as 500MB + 1 by using a memoryview or a large buffer.
        # We'll use a generator-based approach via a custom file-like object.
        # SIMPLEST: use a sparse buffer. BytesIO doesn't support sparse; just send
        # enough bytes to trigger the check.
        # file.read() returns all bytes — we just need len(bytes) > 524_288_000.
        # Skip if this would take too long — use a small representative boundary.
        # The endpoint reads ALL bytes to check size. For the test, we use real
        # MAX_UPLOAD_BYTES + 1 bytes.
        oversized = BytesIO(b"\x00" * (500 * 1024 * 1024 + 1))
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("big.mp4", oversized, "video/mp4")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["message"] == "File exceeds 500MB limit"

    def test_f_mod_001_upload_non_video_mime_returns_422(
        self, client: TestClient
    ) -> None:
        """File with non-video MIME type returns HTTP 422 with correct message."""
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("image.png", BytesIO(PNG_HEADER), "image/png")},
        )
        assert response.status_code == 422
        data = response.json()
        assert data["message"] == "Downloaded file is not a supported video format"

    def test_f_mod_001_upload_unknown_type_returns_422(
        self, client: TestClient
    ) -> None:
        """File with unrecognized bytes (not a known type) returns HTTP 422."""
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("garbage.bin", BytesIO(b"this is not a video file"), "text/plain")},
        )
        assert response.status_code == 422

    def test_f_mod_001_upload_job_source_type_is_file(
        self, client: TestClient
    ) -> None:
        """Upload job has source_type='file' in status response."""
        response = client.post(
            "/api/ingest/upload",
            files={"file": ("source_type_test.mp4", BytesIO(MINIMAL_MP4_BYTES), "video/mp4")},
        )
        assert response.status_code == 202
        job_id = response.json()["id"]

        status_resp = client.get(f"/api/ingest/{job_id}/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["source_type"] == "file"
