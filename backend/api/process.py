"""Video Processing API — MOD-002.

Two endpoints (schema: schema/MOD-002-api-schema.yaml):

  POST /api/process/{ingest_id}
      Validate trim params, check source file, create a process_jobs row with
      status=converting, and kick off the FFmpeg pipeline as a background task.
      Returns HTTP 202 immediately with ProcessJobResponse.

  GET  /api/process/{process_id}/status
      Return the current ProcessJobResponse for a known process_jobs row.
      404 for unknown IDs.

  GET  /api/process/{process_id}/thumbnail
      Serve the thumbnail JPEG for a completed process job.
      404 when no thumbnail exists.

Status transitions:
  (created as) converting → done | error
"""
from __future__ import annotations

import datetime
import logging
import os
import subprocess
import tempfile
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import IngestJob, ProcessJob
from db.session import get_db
from services.ffmpeg_service import extract_thumbnail, run_ffmpeg_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/process", tags=["process"])

# ── Pydantic schemas (mirrors schema/MOD-002-api-schema.yaml) ─────────────────


class ProcessRequest(BaseModel):
    """Optional body for POST /api/process/{ingest_id}."""

    trim_start: int | None = None  # defaults to 0 if absent
    trim_end: int | None = None


class ProcessJobResponse(BaseModel):
    """Response body for both endpoints."""

    id: str
    ingest_id: str
    status: str
    output_path: str | None = None
    thumbnail_url: str | None = None
    error_message: str | None = None
    trim_start: int = 0
    trim_end: int | None = None


# ── Internal helpers ──────────────────────────────────────────────────────────


def _error_response(error_code: str, message: str, http_status: int = 422) -> JSONResponse:
    """Return a JSON error response following ErrorResponse schema."""
    return JSONResponse(
        status_code=http_status,
        content={"error": error_code, "message": message},
    )


def _new_session() -> Session:
    """Create a one-off SQLAlchemy Session for use in background tasks."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as _Session

    engine = create_engine(os.environ["DATABASE_URL"])
    return _Session(engine)


def _build_thumbnail_url(process_id: str, thumbnail_path: str | None) -> str | None:
    """Derive the thumbnail URL from the stored thumbnail_path."""
    if thumbnail_path and os.path.exists(thumbnail_path):
        return f"/api/process/{process_id}/thumbnail"
    return None


def _job_to_response(job: ProcessJob) -> dict:
    """Serialize a ProcessJob ORM object to a JSON-serialisable dict."""
    return {
        "id": job.id,
        "ingest_id": job.ingest_id,
        "status": job.status,
        "output_path": job.output_path,
        "thumbnail_url": _build_thumbnail_url(job.id, job.thumbnail_path),
        "error_message": job.error_message,
        "trim_start": job.trim_start,
        "trim_end": job.trim_end,
    }


# ── Background task: FFmpeg pipeline ─────────────────────────────────────────


def _bg_run_pipeline(
    process_id: str,
    input_path: str,
    output_dir: str,
    trim_start: int,
    trim_end: int | None,
) -> None:
    """Background task: run FFmpeg pipeline and update process_jobs status.

    Status transitions: converting → done | error
    """
    output_path = os.path.join(output_dir, f"{process_id}_output.mp4")
    thumbnail_path = os.path.join(output_dir, f"{process_id}_thumb.jpg")

    with _new_session() as db:
        job: ProcessJob | None = db.get(ProcessJob, process_id)
        if job is None:
            logger.error("Background task: process job %s not found", process_id)
            return

        try:
            run_ffmpeg_pipeline(
                input_path=input_path,
                output_path=output_path,
                trim_start=trim_start,
                trim_end=trim_end,
            )

            # Pipeline succeeded — attempt thumbnail extraction (non-fatal)
            extracted_thumbnail: str | None = None
            try:
                extract_thumbnail(video_path=output_path, thumbnail_path=thumbnail_path)
                extracted_thumbnail = thumbnail_path
            except (subprocess.CalledProcessError, FileNotFoundError) as exc:
                logger.warning(
                    "Thumbnail extraction skipped for %s: %s", process_id, exc
                )

            job.status = "done"
            job.output_path = output_path
            job.thumbnail_path = extracted_thumbnail
            db.commit()
            logger.info("Process job %s completed successfully", process_id)

        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            stderr_text = ""
            if isinstance(exc, subprocess.CalledProcessError):
                stderr_text = exc.stderr or str(exc)
            else:
                stderr_text = str(exc)

            logger.error(
                "FFmpeg pipeline failed for process job %s: %s", process_id, stderr_text
            )
            job.status = "error"
            job.error_message = stderr_text
            db.commit()


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post("/{ingest_id}", status_code=202)
async def start_processing(
    ingest_id: str,
    background_tasks: BackgroundTasks,
    body: ProcessRequest | None = None,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Accept a video processing request for an ingested video.

    Validates trim parameters and source file existence synchronously, then
    creates a process_jobs row with status=converting and dispatches the FFmpeg
    pipeline as a background task.  Returns HTTP 202 immediately.
    """
    # ── 1. Resolve trim params ────────────────────────────────────────────────
    trim_start: int = (body.trim_start if body and body.trim_start is not None else 0)
    trim_end: int | None = (body.trim_end if body else None)

    # ── 2. Validate trim window ───────────────────────────────────────────────
    if trim_end is not None:
        if trim_end <= trim_start:
            return _error_response(
                "INVALID_TRIM",
                "trim_end must be greater than trim_start",
            )
        if trim_end - trim_start > 60:
            return _error_response(
                "TRIM_TOO_LONG",
                "Trim window must be 60 seconds or less",
            )

    # ── 3. Look up ingest job ─────────────────────────────────────────────────
    ingest_job: IngestJob | None = db.get(IngestJob, ingest_id)
    if ingest_job is None:
        return _error_response(
            "NOT_FOUND",
            f"Ingest job '{ingest_id}' not found",
            http_status=404,
        )

    if ingest_job.status != "ready":
        return _error_response(
            "INGEST_NOT_READY",
            f"Ingest job is not ready (current status: {ingest_job.status}). "
            "Wait for status=ready before processing.",
            http_status=404,
        )

    # ── 4. Verify source file exists ──────────────────────────────────────────
    if not os.path.exists(ingest_job.file_path):
        return _error_response(
            "SOURCE_NOT_FOUND",
            "Source video not found — please re-ingest",
            http_status=404,
        )

    # ── 5. Create process_jobs row with status=converting ────────────────────
    process_id = str(uuid.uuid4())
    output_dir = tempfile.mkdtemp(prefix=f"instayt_proc_{process_id}_")

    job = ProcessJob(
        id=process_id,
        ingest_id=ingest_id,
        trim_start=trim_start,
        trim_end=trim_end,
        status="converting",
        created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # ── 6. Dispatch background task ───────────────────────────────────────────
    background_tasks.add_task(
        _bg_run_pipeline,
        process_id=process_id,
        input_path=ingest_job.file_path,
        output_dir=output_dir,
        trim_start=trim_start,
        trim_end=trim_end,
    )

    return JSONResponse(
        status_code=202,
        content=_job_to_response(job),
    )


@router.get("/{process_id}/status")
async def get_process_status(
    process_id: str,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Poll process job status.

    Returns HTTP 200 with ProcessJobResponse when the job exists,
    HTTP 404 with ErrorResponse when it does not.
    """
    job: ProcessJob | None = db.get(ProcessJob, process_id)
    if job is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"Process job '{process_id}' not found",
            },
        )

    return JSONResponse(status_code=200, content=_job_to_response(job))


@router.get("/{process_id}/thumbnail")
async def get_thumbnail(
    process_id: str,
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve the thumbnail JPEG for a completed process job.

    Returns HTTP 200 with the JPEG file, or HTTP 404 when no thumbnail exists.
    """
    job: ProcessJob | None = db.get(ProcessJob, process_id)
    if job is None or not job.thumbnail_path or not os.path.exists(job.thumbnail_path):
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"No thumbnail available for process job '{process_id}'",
            },
        )

    return FileResponse(job.thumbnail_path, media_type="image/jpeg")
