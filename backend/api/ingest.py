"""Video Ingestion API — MOD-001.

Three endpoints (schema: schema/MOD-001-api-schema.yaml):

  POST /api/ingest/url          — validate instagram.com URL, kick off yt-dlp
                                   download as a background task, return 202.
  POST /api/ingest/upload       — accept multipart video upload, validate size
                                   and MIME type synchronously, run background
                                   processing, return 202.
  GET  /api/ingest/{ingest_id}/status
                                — poll current job status; 200 or 404.

Status transitions:
  pending → downloading → validating → ready | error
"""

from __future__ import annotations

import datetime
import logging
import os
import tempfile
import uuid
from urllib.parse import urlparse

import filetype
from fastapi import APIRouter, BackgroundTasks, Depends, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import IngestJob
from db.session import get_db
from services.yt_dlp_service import download_reel, extract_duration

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ingest", tags=["ingest"])

MAX_UPLOAD_BYTES: int = 500 * 1024 * 1024  # 500 MB


# ── Pydantic schemas (mirrors schema/MOD-001-api-schema.yaml) ─────────────────


class IngestUrlRequest(BaseModel):
    """Request body for POST /api/ingest/url."""

    url: str


class IngestJobResponse(BaseModel):
    """Response body shared by all three endpoints."""

    id: str
    source_type: str | None = None
    status: str
    duration_s: int | None = None
    error_message: str | None = None


# ── Internal helpers ──────────────────────────────────────────────────────────


def _error_response(error_code: str, message: str, http_status: int = 422) -> JSONResponse:
    """Return a JSON error response following ErrorResponse schema."""
    return JSONResponse(
        status_code=http_status,
        content={"error": error_code, "message": message},
    )


def _is_instagram_url(url: str) -> bool:
    """Return True iff the URL's hostname is instagram.com (with/without www.)."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False
        host = parsed.netloc.lower()
        # Strip optional 'www.' prefix for comparison
        host = host.removeprefix("www.")
        return host == "instagram.com" or host.endswith(".instagram.com")
    except (ValueError, AttributeError):
        return False


def _new_session() -> Session:
    """Create a one-off SQLAlchemy Session for use in background tasks."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as _Session

    engine = create_engine(os.environ["DATABASE_URL"])
    return _Session(engine)


# ── Background task: URL download ─────────────────────────────────────────────


def _bg_url_download(job_id: str, url: str, output_dir: str) -> None:
    """Background task: drive yt-dlp download and update job status in DB.

    Status transitions: pending → downloading → (validating →) ready | error
    """
    with _new_session() as db:
        job: IngestJob | None = db.get(IngestJob, job_id)
        if job is None:
            logger.error("Background task: job %s not found", job_id)
            return

        # → downloading
        job.status = "downloading"
        db.commit()

        try:
            file_path, duration_s = download_reel(url, output_dir)

            # → validating
            job.status = "validating"
            db.commit()

            job.file_path = file_path
            job.duration_s = duration_s
            job.status = "ready"
            db.commit()

        except Exception as exc:  # noqa: BLE001
            logger.error("URL download failed for job %s: %s", job_id, exc)
            job.status = "error"
            job.error_message = str(exc)
            db.commit()


# ── Background task: file upload processing ───────────────────────────────────


def _bg_upload_processing(job_id: str, file_bytes: bytes, dest_path: str) -> None:
    """Background task: persist uploaded bytes, extract duration, update status.

    Status transitions: pending → downloading → validating → ready | error
    """
    with _new_session() as db:
        job: IngestJob | None = db.get(IngestJob, job_id)
        if job is None:
            logger.error("Background task: upload job %s not found", job_id)
            return

        # → downloading (write phase)
        job.status = "downloading"
        db.commit()

        try:
            with open(dest_path, "wb") as fh:
                fh.write(file_bytes)

            job.file_path = dest_path

            # → validating
            job.status = "validating"
            db.commit()

            duration_s = extract_duration(dest_path)
            job.duration_s = duration_s
            job.status = "ready"
            db.commit()

        except Exception as exc:  # noqa: BLE001
            logger.error("Upload processing failed for job %s: %s", job_id, exc)
            job.status = "error"
            job.error_message = str(exc)
            db.commit()


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post("/url", status_code=202)
async def ingest_from_url(
    body: IngestUrlRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Download a public Instagram Reel by URL via yt-dlp.

    Validates the URL domain synchronously; the yt-dlp download runs as a
    background task.  Returns HTTP 202 immediately with status='pending'.
    """
    if not _is_instagram_url(body.url):
        return _error_response("INVALID_URL", "URL must be a public instagram.com Reel")

    job_id = str(uuid.uuid4())
    output_dir = tempfile.mkdtemp(prefix=f"instayt_{job_id}_")

    job = IngestJob(
        id=job_id,
        source_type="url",
        source_url=body.url,
        file_path="",  # populated by background task after download
        status="pending",
        created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
    )
    db.add(job)
    db.commit()

    background_tasks.add_task(_bg_url_download, job_id, body.url, output_dir)

    return JSONResponse(
        status_code=202,
        content={"id": job_id, "source_type": "url", "status": "pending"},
    )


@router.post("/upload", status_code=202)
async def ingest_from_upload(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
) -> JSONResponse:
    """Accept a local video file upload.

    Validates file size and MIME type synchronously (returning 422 on failure),
    then saves the file and extracts duration in a background task.
    """
    file_bytes = await file.read()

    # ── Synchronous guards (return 422 before creating a job record) ──────────

    if len(file_bytes) > MAX_UPLOAD_BYTES:
        return _error_response("FILE_TOO_LARGE", "File exceeds 500MB limit")

    kind = filetype.guess(file_bytes)
    if kind is None or not kind.mime.startswith("video/"):
        return _error_response(
            "UNSUPPORTED_FORMAT",
            "Downloaded file is not a supported video format",
        )

    # ── Create job record and hand off to background task ────────────────────

    job_id = str(uuid.uuid4())
    tmp_dir = tempfile.mkdtemp(prefix=f"instayt_{job_id}_")
    dest_path = os.path.join(tmp_dir, file.filename or "upload.mp4")

    job = IngestJob(
        id=job_id,
        source_type="file",
        source_url=None,
        file_path="",  # populated by background task
        status="pending",
        created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
    )
    db.add(job)
    db.commit()

    background_tasks.add_task(_bg_upload_processing, job_id, file_bytes, dest_path)

    return JSONResponse(
        status_code=202,
        content={"id": job_id, "source_type": "file", "status": "pending"},
    )


@router.get("/{ingest_id}/status")
async def get_ingest_status(
    ingest_id: str,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Poll ingestion job status.

    Returns HTTP 200 with IngestJobResponse when the job exists,
    HTTP 404 with ErrorResponse when it does not.
    """
    job: IngestJob | None = db.get(IngestJob, ingest_id)
    if job is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"Ingest job '{ingest_id}' not found",
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "id": job.id,
            "source_type": job.source_type,
            "status": job.status,
            "duration_s": job.duration_s,
            "error_message": job.error_message,
        },
    )
