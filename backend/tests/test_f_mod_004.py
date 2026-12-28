"""Tests for F-MOD-004: YouTube OAuth Authorization and Video Upload.

Behavioral expectations tested (from feature spec):
  - Required env vars are registered in REQUIRED_ENV
  - GET /api/auth/youtube → 200 with {redirect_url} starting with google oauth URL
  - GET /api/auth/youtube/callback with no code → 400 ErrorResponse
  - GET /api/auth/youtube/status with no token file → {connected: false}
  - GET /api/auth/youtube/status with encrypted token file → {connected: true, email}
  - DELETE /api/auth/youtube with no file → {connected: false}
  - DELETE /api/auth/youtube with file → file deleted, {connected: false}
  - POST /api/upload with no token file → 400 ErrorResponse
  - POST /api/upload with invalid metadata_id → 400 ErrorResponse
  - POST /api/upload valid → 202 UploadJobResponse
  - GET /api/upload/{id}/status unknown id → 404
  - GET /api/upload/{id}/status known id → 200 with status shape
  - POST /api/upload retry creates a new row (prior failed row retained)

Naming: test_f_mod_004_<short> so that ``pytest -k f_mod_004`` selects this feature.
"""

from __future__ import annotations

import datetime
import json
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as _Session

# ── Module-level fixtures ─────────────────────────────────────────────────────


@pytest.fixture(scope="module", autouse=True)
def ensure_tables() -> None:
    """Create all ORM tables in the test DB before any test in this module."""
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client backed by the FastAPI application."""
    import main

    return TestClient(main.app)


# ── Token file helpers ────────────────────────────────────────────────────────


def _token_file_path() -> Path:
    return Path(os.environ["OAUTH_TOKEN_FILE"])


def _write_fake_token(
    email: str = "test@example.com", refresh_token: str = "fake-refresh-token"
) -> None:
    """Write an encrypted fake token to OAUTH_TOKEN_FILE for tests that require connected state."""
    from services import encryption_service

    token_data = json.dumps({"refresh_token": refresh_token, "email": email})
    encrypted = encryption_service.encrypt(token_data)
    token_path = _token_file_path()
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(encrypted)


def _delete_token_file() -> None:
    """Remove the token file if it exists."""
    token_path = _token_file_path()
    if token_path.exists():
        token_path.unlink()


# ── DB helpers ────────────────────────────────────────────────────────────────


def _create_ingest_job(status: str = "ready") -> str:
    from db.models import IngestJob

    job_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        job = IngestJob(
            id=job_id,
            source_type="file",
            source_url=None,
            file_path="/tmp/fake.mp4",
            duration_s=30,
            status=status,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(job)
        session.commit()
    return job_id


def _create_process_job(
    ingest_id: str, status: str = "done", output_path: str = "/tmp/fake_processed.mp4"
) -> str:
    from db.models import ProcessJob

    job_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        job = ProcessJob(
            id=job_id,
            ingest_id=ingest_id,
            trim_start=0,
            trim_end=None,
            output_path=output_path,
            status=status,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(job)
        session.commit()
    return job_id


def _create_metadata_draft(process_id: str, status: str = "ready") -> str:
    from db.models import MetadataDraft

    draft_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        draft = MetadataDraft(
            id=draft_id,
            process_id=process_id,
            status=status,
            niche="tech",
            title="Test Video",
            description="A short test video.",
            hashtags="test,shorts",
            keywords="test",
            category="Education",
            ai_generated=False,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(draft)
        session.commit()
    return draft_id


def _count_uploads(metadata_id: str) -> int:
    from db.models import Upload

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        return session.query(Upload).filter(Upload.metadata_id == metadata_id).count()


def _get_upload(upload_id: str):
    from db.models import Upload

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        return session.get(Upload, upload_id)


# ── Env var contract ──────────────────────────────────────────────────────────


class TestFMod004EnvVars:
    """Required environment variables are registered."""

    def test_f_mod_004_google_client_id_in_required_env(self) -> None:
        """GOOGLE_CLIENT_ID is present in REQUIRED_ENV."""
        from config.env_check import REQUIRED_ENV

        assert "GOOGLE_CLIENT_ID" in REQUIRED_ENV

    def test_f_mod_004_google_client_secret_in_required_env(self) -> None:
        """GOOGLE_CLIENT_SECRET is present in REQUIRED_ENV."""
        from config.env_check import REQUIRED_ENV

        assert "GOOGLE_CLIENT_SECRET" in REQUIRED_ENV

    def test_f_mod_004_oauth_token_file_in_required_env(self) -> None:
        """OAUTH_TOKEN_FILE is present in REQUIRED_ENV."""
        from config.env_check import REQUIRED_ENV

        assert "OAUTH_TOKEN_FILE" in REQUIRED_ENV

    def test_f_mod_004_frontend_url_in_required_env(self) -> None:
        """FRONTEND_URL is present in REQUIRED_ENV."""
        from config.env_check import REQUIRED_ENV

        assert "FRONTEND_URL" in REQUIRED_ENV


# ── GET /api/auth/youtube ─────────────────────────────────────────────────────


class TestFMod004InitiateOAuth:
    """GET /api/auth/youtube contract."""

    def test_f_mod_004_initiate_oauth_returns_200(self, client: TestClient) -> None:
        """GET /api/auth/youtube returns HTTP 200."""
        response = client.get("/api/auth/youtube")
        assert response.status_code == 200

    def test_f_mod_004_initiate_oauth_response_has_redirect_url(self, client: TestClient) -> None:
        """Response body contains redirect_url field."""
        response = client.get("/api/auth/youtube")
        data = response.json()
        assert "redirect_url" in data
        assert isinstance(data["redirect_url"], str)
        assert len(data["redirect_url"]) > 0

    def test_f_mod_004_initiate_oauth_redirect_url_starts_with_google(
        self, client: TestClient
    ) -> None:
        """redirect_url begins with Google's OAuth endpoint."""
        response = client.get("/api/auth/youtube")
        url = response.json()["redirect_url"]
        assert url.startswith("https://accounts.google.com/o/oauth2/"), (
            f"Expected URL to start with Google OAuth endpoint, got: {url}"
        )


# ── GET /api/auth/youtube/callback ────────────────────────────────────────────


class TestFMod004OAuthCallback:
    """GET /api/auth/youtube/callback contract."""

    def test_f_mod_004_callback_missing_code_returns_400(self, client: TestClient) -> None:
        """Callback with no code query parameter returns HTTP 400."""
        response = client.get("/api/auth/youtube/callback", follow_redirects=False)
        assert response.status_code == 400

    def test_f_mod_004_callback_missing_code_error_shape(self, client: TestClient) -> None:
        """400 body follows ErrorResponse shape {error, message}."""
        response = client.get("/api/auth/youtube/callback", follow_redirects=False)
        data = response.json()
        assert "error" in data
        assert "message" in data


# ── GET /api/auth/youtube/status ──────────────────────────────────────────────


class TestFMod004OAuthStatus:
    """GET /api/auth/youtube/status contract."""

    def test_f_mod_004_status_no_token_file_returns_connected_false(
        self, client: TestClient
    ) -> None:
        """No token file → response has connected=false."""
        _delete_token_file()
        response = client.get("/api/auth/youtube/status")
        assert response.status_code == 200
        assert response.json()["connected"] is False

    def test_f_mod_004_status_no_token_file_response_shape(self, client: TestClient) -> None:
        """Status response always has connected field."""
        _delete_token_file()
        data = client.get("/api/auth/youtube/status").json()
        assert "connected" in data

    def test_f_mod_004_status_with_token_file_returns_connected_true(
        self, client: TestClient
    ) -> None:
        """Encrypted token file present → connected=true."""
        _write_fake_token(email="user@example.com")
        try:
            response = client.get("/api/auth/youtube/status")
            assert response.status_code == 200
            assert response.json()["connected"] is True
        finally:
            _delete_token_file()

    def test_f_mod_004_status_with_token_file_returns_email(self, client: TestClient) -> None:
        """Encrypted token file present → email field matches stored value."""
        _write_fake_token(email="user@example.com")
        try:
            data = client.get("/api/auth/youtube/status").json()
            # email is the independent known value we stored
            assert data.get("email") == "user@example.com"
        finally:
            _delete_token_file()


# ── DELETE /api/auth/youtube ──────────────────────────────────────────────────


class TestFMod004Disconnect:
    """DELETE /api/auth/youtube contract."""

    def test_f_mod_004_disconnect_no_file_returns_connected_false(self, client: TestClient) -> None:
        """DELETE with no token file returns {connected: false}."""
        _delete_token_file()
        response = client.delete("/api/auth/youtube")
        assert response.status_code == 200
        assert response.json()["connected"] is False

    def test_f_mod_004_disconnect_with_file_returns_connected_false(
        self, client: TestClient
    ) -> None:
        """DELETE with token file present returns {connected: false}."""
        _write_fake_token()
        response = client.delete("/api/auth/youtube")
        assert response.json()["connected"] is False

    def test_f_mod_004_disconnect_deletes_token_file(self, client: TestClient) -> None:
        """DELETE removes the token file from the filesystem."""
        _write_fake_token()
        token_path = _token_file_path()
        assert token_path.exists(), "Token file should exist before delete"
        client.delete("/api/auth/youtube")
        assert not token_path.exists(), "Token file should be gone after delete"


# ── POST /api/upload ──────────────────────────────────────────────────────────


class TestFMod004StartUpload:
    """POST /api/upload contract."""

    def test_f_mod_004_upload_no_token_returns_400(self, client: TestClient) -> None:
        """POST /api/upload without a token file returns HTTP 400."""
        _delete_token_file()
        response = client.post(
            "/api/upload",
            json={"metadata_id": str(uuid.uuid4())},
        )
        assert response.status_code == 400

    def test_f_mod_004_upload_no_token_error_shape(self, client: TestClient) -> None:
        """400 response follows ErrorResponse shape."""
        _delete_token_file()
        data = client.post("/api/upload", json={"metadata_id": str(uuid.uuid4())}).json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_004_upload_invalid_metadata_returns_400(self, client: TestClient) -> None:
        """POST /api/upload with unknown metadata_id returns 400."""
        _write_fake_token()
        try:
            response = client.post(
                "/api/upload",
                json={"metadata_id": str(uuid.uuid4())},
            )
            assert response.status_code == 400
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_valid_returns_202(self, client: TestClient) -> None:
        """POST /api/upload with valid metadata_id and token returns 202."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            response = client.post("/api/upload", json={"metadata_id": metadata_id})
            assert response.status_code == 202
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_response_has_id(self, client: TestClient) -> None:
        """202 response contains upload job id."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            assert "id" in data
            assert len(data["id"]) > 0
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_response_has_status(self, client: TestClient) -> None:
        """202 response contains status field."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            assert "status" in data
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_creates_db_row(self, client: TestClient) -> None:
        """POST /api/upload inserts an uploads row in the database."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            count_before = _count_uploads(metadata_id)
            client.post("/api/upload", json={"metadata_id": metadata_id})
            count_after = _count_uploads(metadata_id)

            assert count_after == count_before + 1
        finally:
            _delete_token_file()


# ── GET /api/upload/{upload_id}/status ────────────────────────────────────────


class TestFMod004UploadStatus:
    """GET /api/upload/{upload_id}/status contract."""

    def test_f_mod_004_upload_status_unknown_id_returns_404(self, client: TestClient) -> None:
        """Unknown upload_id returns HTTP 404."""
        response = client.get(f"/api/upload/{uuid.uuid4()}/status")
        assert response.status_code == 404

    def test_f_mod_004_upload_status_unknown_id_error_shape(self, client: TestClient) -> None:
        """404 body follows ErrorResponse shape."""
        data = client.get(f"/api/upload/{uuid.uuid4()}/status").json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_004_upload_status_known_id_returns_200(self, client: TestClient) -> None:
        """Known upload_id returns HTTP 200."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post_data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            upload_id = post_data["id"]

            response = client.get(f"/api/upload/{upload_id}/status")
            assert response.status_code == 200
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_status_response_has_required_fields(self, client: TestClient) -> None:
        """Status response has id, status, metadata_id fields."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post_data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            upload_id = post_data["id"]

            data = client.get(f"/api/upload/{upload_id}/status").json()
            for field in ("id", "status", "metadata_id"):
                assert field in data, f"Missing required field: {field}"
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_status_id_matches(self, client: TestClient) -> None:
        """Status response id matches the upload job id from POST."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post_data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            upload_id = post_data["id"]

            data = client.get(f"/api/upload/{upload_id}/status").json()
            assert data["id"] == upload_id
        finally:
            _delete_token_file()

    def test_f_mod_004_upload_status_failed_has_error_message(self, client: TestClient) -> None:
        """After background task fails (placeholder creds), status=failed with error_message."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post_data = client.post("/api/upload", json={"metadata_id": metadata_id}).json()
            upload_id = post_data["id"]

            # Background task ran synchronously in TestClient; with placeholder creds it fails
            data = client.get(f"/api/upload/{upload_id}/status").json()
            assert data["status"] == "failed"
            assert "error_message" in data
            assert data["error_message"]  # non-empty
        finally:
            _delete_token_file()


# ── Retry creates a new row ───────────────────────────────────────────────────


class TestFMod004UploadRetry:
    """Retry after failure creates a new row; old row is retained."""

    def test_f_mod_004_upload_retry_creates_new_row(self, client: TestClient) -> None:
        """Two POST calls for the same metadata_id create two upload rows."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post1 = client.post("/api/upload", json={"metadata_id": metadata_id})
            post2 = client.post("/api/upload", json={"metadata_id": metadata_id})

            assert post1.status_code == 202
            assert post2.status_code == 202

            id1 = post1.json()["id"]
            id2 = post2.json()["id"]
            assert id1 != id2  # two distinct rows

        finally:
            _delete_token_file()

    def test_f_mod_004_upload_retry_retains_failed_row(self, client: TestClient) -> None:
        """After retry, the previous failed upload row is still in the DB."""
        _write_fake_token()
        try:
            ingest_id = _create_ingest_job()
            process_id = _create_process_job(ingest_id)
            metadata_id = _create_metadata_draft(process_id)

            post1 = client.post("/api/upload", json={"metadata_id": metadata_id})
            upload_id_1 = post1.json()["id"]

            # Second upload (retry)
            client.post("/api/upload", json={"metadata_id": metadata_id})

            # First row is still there
            row = _get_upload(upload_id_1)
            assert row is not None
        finally:
            _delete_token_file()
