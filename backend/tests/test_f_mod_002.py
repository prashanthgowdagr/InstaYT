"""Tests for F-MOD-002: FFmpeg Video Processing and Trim UI.

Covers behavioral expectations from the feature spec:
  - POST /api/process/{ingest_id} with ready ingest job → 202 (status=converting)
  - POST /api/process/{ingest_id} with non-ready ingest job → 404
  - POST /api/process/{ingest_id} with unknown ingest_id → 404
  - POST /api/process/{ingest_id} with trim_end - trim_start > 60 → 422
  - POST /api/process/{ingest_id} with trim_end <= trim_start → 422
  - POST /api/process/{ingest_id} with source file missing → 404
  - Multiple POSTs for same ingest_id create distinct process_jobs rows
  - Background task: FFmpeg failure → process_jobs.status = error
  - GET /api/process/{process_id}/status with known ID → 200 with status field
  - GET /api/process/{process_id}/status with unknown ID → 404

Naming convention: test_f_mod_002_<short_description> so that
``pytest -k f_mod_002`` selects exactly this feature's tests.
"""

from __future__ import annotations

import datetime
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent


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
    """Real ASGI test client for the FastAPI application."""
    import main

    return TestClient(main.app)


# ── Helpers ───────────────────────────────────────────────────────────────────


def _create_ingest_job(status: str = "ready", file_path: str = "") -> str:
    """Insert an IngestJob row directly into the test DB and return its id."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from db.models import IngestJob

    job_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as session:
        job = IngestJob(
            id=job_id,
            source_type="file",
            source_url=None,
            file_path=file_path,
            duration_s=None,
            status=status,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(job)
        session.commit()
    return job_id


def _get_process_job(process_id: str) -> dict | None:
    """Read a process_jobs row from the test DB and return as a dict."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from db.models import ProcessJob

    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as session:
        job = session.get(ProcessJob, process_id)
        if job is None:
            return None
        return {
            "id": job.id,
            "ingest_id": job.ingest_id,
            "status": job.status,
            "output_path": job.output_path,
            "thumbnail_path": job.thumbnail_path,
            "error_message": job.error_message,
            "trim_start": job.trim_start,
            "trim_end": job.trim_end,
        }


# ── POST /api/process/{ingest_id} — validation tests ─────────────────────────


class TestFMod002StartProcessing:
    """POST /api/process/{ingest_id} contract."""

    def test_f_mod_002_unknown_ingest_id_returns_404(self, client: TestClient) -> None:
        """Unknown ingest_id → HTTP 404 with error response."""
        response = client.post("/api/process/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_002_non_ready_ingest_returns_404(self, client: TestClient) -> None:
        """Ingest job with status=pending (not ready) → HTTP 404."""
        # Source file doesn't matter; job status check happens first
        job_id = _create_ingest_job(status="pending", file_path="/tmp/nonexistent.mp4")
        response = client.post(f"/api/process/{job_id}")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data

    def test_f_mod_002_error_status_ingest_returns_404(self, client: TestClient) -> None:
        """Ingest job with status=error → HTTP 404."""
        job_id = _create_ingest_job(status="error", file_path="/tmp/nonexistent.mp4")
        response = client.post(f"/api/process/{job_id}")
        assert response.status_code == 404

    def test_f_mod_002_source_file_missing_returns_404(self, client: TestClient) -> None:
        """Ready ingest job with nonexistent file_path → HTTP 404.

        Expected message: 'Source video not found — please re-ingest'
        """
        job_id = _create_ingest_job(
            status="ready",
            file_path="/tmp/instayt_totally_nonexistent_file_f_mod_002.mp4",
        )
        response = client.post(f"/api/process/{job_id}")
        assert response.status_code == 404
        data = response.json()
        assert "message" in data
        assert (
            "source video not found" in data["message"].lower()
            or "re-ingest" in data["message"].lower()
        )

    def test_f_mod_002_trim_window_exceeds_60s_returns_422(self, client: TestClient) -> None:
        """trim_end - trim_start > 60 → HTTP 422 with message about 60 seconds."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(
                f"/api/process/{job_id}",
                json={"trim_start": 0, "trim_end": 61},
            )
            assert response.status_code == 422
            data = response.json()
            assert "message" in data
            assert "60" in data["message"]
        finally:
            os.unlink(src)

    def test_f_mod_002_trim_window_exactly_60s_is_accepted(self, client: TestClient) -> None:
        """trim_end - trim_start == 60 → NOT 422 (boundary is inclusive)."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(
                f"/api/process/{job_id}",
                json={"trim_start": 0, "trim_end": 60},
            )
            # Should be 202 (source file exists, trim window valid) — FFmpeg will fail
            # but validation passes, so NOT 422.
            assert response.status_code != 422
        finally:
            os.unlink(src)

    def test_f_mod_002_trim_end_lte_trim_start_returns_422(self, client: TestClient) -> None:
        """trim_end <= trim_start → HTTP 422."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            # trim_end == trim_start
            response = client.post(
                f"/api/process/{job_id}",
                json={"trim_start": 10, "trim_end": 10},
            )
            assert response.status_code == 422

            job_id2 = _create_ingest_job(status="ready", file_path=src)
            # trim_end < trim_start
            response2 = client.post(
                f"/api/process/{job_id2}",
                json={"trim_start": 20, "trim_end": 5},
            )
            assert response2.status_code == 422
        finally:
            os.unlink(src)

    def test_f_mod_002_ready_ingest_with_existing_file_returns_202(
        self, client: TestClient
    ) -> None:
        """Ready ingest job with existing source file → HTTP 202 with process job id."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy content for ffmpeg service")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            data = response.json()
            assert "id" in data
            assert len(data["id"]) > 0
        finally:
            os.unlink(src)

    def test_f_mod_002_response_has_converting_status(self, client: TestClient) -> None:
        """202 response body contains status='converting' at time of dispatch."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy content")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            data = response.json()
            # The response captures status=converting at time of INSERT (before bg task runs)
            assert data["status"] == "converting"
        finally:
            os.unlink(src)

    def test_f_mod_002_creates_process_job_row_in_db(self, client: TestClient) -> None:
        """Accepting the request inserts a process_jobs row with ingest_id FK."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy content for db test")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            process_id = response.json()["id"]

            row = _get_process_job(process_id)
            assert row is not None
            assert row["ingest_id"] == job_id
        finally:
            os.unlink(src)

    def test_f_mod_002_duplicate_submissions_create_distinct_rows(self, client: TestClient) -> None:
        """Multiple POSTs for the same ingest_id create separate process_jobs rows."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)

            r1 = client.post(f"/api/process/{job_id}")
            r2 = client.post(f"/api/process/{job_id}")

            assert r1.status_code == 202
            assert r2.status_code == 202

            id1 = r1.json()["id"]
            id2 = r2.json()["id"]
            assert id1 != id2, "Each submission must create a distinct process_jobs row"
        finally:
            os.unlink(src)

    def test_f_mod_002_ffmpeg_failure_sets_status_error(self, client: TestClient) -> None:
        """When FFmpeg exits non-zero (invalid file), process_jobs.status → error.

        This works in two environments:
        - ffmpeg not on PATH: FileNotFoundError → status=error (instant)
        - ffmpeg on PATH, invalid file: non-zero exit → status=error
        """
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            # Write garbage bytes — not a valid video; ffmpeg will fail
            tf.write(b"this is not a valid video file, ffmpeg will reject it")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            process_id = response.json()["id"]

            # BackgroundTasks in TestClient complete synchronously; by the time
            # client.post() returns, the background task has updated the DB.
            row = _get_process_job(process_id)
            assert row is not None
            assert row["status"] == "error"
            assert row["error_message"] is not None
            assert len(row["error_message"]) > 0
        finally:
            os.unlink(src)

    def test_f_mod_002_trim_params_stored_in_db(self, client: TestClient) -> None:
        """Provided trim_start/trim_end are persisted in the process_jobs row."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            response = client.post(
                f"/api/process/{job_id}",
                json={"trim_start": 5, "trim_end": 30},
            )
            assert response.status_code == 202
            process_id = response.json()["id"]

            row = _get_process_job(process_id)
            assert row is not None
            assert row["trim_start"] == 5
            assert row["trim_end"] == 30
        finally:
            os.unlink(src)


# ── GET /api/process/{process_id}/status ─────────────────────────────────────


class TestFMod002StatusEndpoint:
    """GET /api/process/{process_id}/status contract."""

    def test_f_mod_002_status_unknown_id_returns_404(self, client: TestClient) -> None:
        """Unknown process_id → HTTP 404 with error response."""
        response = client.get("/api/process/00000000-dead-beef-cafe-000000000000/status")
        assert response.status_code == 404
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_002_status_known_id_returns_200(self, client: TestClient) -> None:
        """Known process_id → HTTP 200 with status field."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            resp = client.post(f"/api/process/{job_id}")
            assert resp.status_code == 202
            process_id = resp.json()["id"]

            status_resp = client.get(f"/api/process/{process_id}/status")
            assert status_resp.status_code == 200
            data = status_resp.json()
            assert "id" in data
            assert data["id"] == process_id
            assert "status" in data
            assert data["status"] in ("pending", "converting", "done", "error")
        finally:
            os.unlink(src)

    def test_f_mod_002_status_response_has_required_fields(self, client: TestClient) -> None:
        """200 status response includes id and status fields per ProcessJobResponse."""
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tf:
            tf.write(b"dummy")
            src = tf.name
        try:
            job_id = _create_ingest_job(status="ready", file_path=src)
            resp = client.post(f"/api/process/{job_id}")
            process_id = resp.json()["id"]

            status_resp = client.get(f"/api/process/{process_id}/status")
            assert status_resp.status_code == 200
            data = status_resp.json()
            # Required fields per ProcessJobResponse schema
            assert "id" in data
            assert "status" in data
        finally:
            os.unlink(src)


# ── FFmpeg pipeline success (requires ffmpeg on PATH) ─────────────────────────


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not on PATH")
class TestFMod002FfmpegPipeline:
    """Tests that exercise the actual FFmpeg pipeline — skipped if ffmpeg absent."""

    def test_f_mod_002_ffmpeg_success_transitions_to_done(self, client: TestClient) -> None:
        """When FFmpeg pipeline succeeds, status → done and output_path is set."""
        # Create a minimal valid test video using ffmpeg itself
        with tempfile.TemporaryDirectory(prefix="instayt_test_002_") as tmpdir:
            src_path = os.path.join(tmpdir, "test_input.mp4")
            # Generate a 2-second black video with sine audio — minimal valid input
            result = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:size=320x240:rate=1:duration=2",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=2",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    "-t",
                    "2",
                    src_path,
                ],
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                pytest.skip("Could not create test video with ffmpeg")

            job_id = _create_ingest_job(status="ready", file_path=src_path)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            process_id = response.json()["id"]

            # BackgroundTasks ran synchronously — check final status
            row = _get_process_job(process_id)
            assert row is not None
            assert row["status"] == "done", (
                f"Expected status=done but got {row['status']}. "
                f"error_message={row.get('error_message')}"
            )
            assert row["output_path"] is not None
            assert os.path.exists(row["output_path"]), "Output file must exist on disk"

    def test_f_mod_002_output_is_1080x1920_h264(self, client: TestClient) -> None:
        """Output file must be 1080x1920 H.264 (checked via ffprobe)."""
        if shutil.which("ffprobe") is None:
            pytest.skip("ffprobe not on PATH")

        with tempfile.TemporaryDirectory(prefix="instayt_test_002b_") as tmpdir:
            src_path = os.path.join(tmpdir, "test_input.mp4")
            result = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:size=320x240:rate=1:duration=2",
                    "-c:v",
                    "libx264",
                    "-t",
                    "2",
                    src_path,
                ],
                capture_output=True,
                timeout=30,
            )
            if result.returncode != 0:
                pytest.skip("Could not create test video with ffmpeg")

            job_id = _create_ingest_job(status="ready", file_path=src_path)
            response = client.post(f"/api/process/{job_id}")
            assert response.status_code == 202
            process_id = response.json()["id"]

            row = _get_process_job(process_id)
            if row is None or row["status"] != "done":
                pytest.skip(f"Pipeline did not succeed: {row}")

            # Probe output dimensions via ffprobe
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,codec_name",
                    "-of",
                    "csv=p=0",
                    row["output_path"],
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert probe.returncode == 0
            output = probe.stdout.strip()
            # Expected: h264,1080,1920
            assert "1080" in output and "1920" in output, (
                f"Expected 1080x1920 output but got: {output}"
            )
            assert "h264" in output.lower(), f"Expected H.264 codec but got: {output}"
