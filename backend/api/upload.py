"""YouTube Upload API — MOD-004.

Two endpoints:

  POST /api/upload                   — Start a YouTube resumable upload job.
  GET  /api/upload/{upload_id}/status — Poll upload job status.

Upload flow:
  1. Verify OAuth token file exists.
  2. Resolve processed video path via metadata_drafts → process_jobs.
  3. Insert an uploads row (status=uploading).
  4. Launch background task that decrypts the refresh token, refreshes the
     access token, and streams the video to YouTube Data API v3.
  5. On success: uploads row updated to status=success with youtube_video_id.
  6. On failure: uploads row updated to status=failed with error_message.

See data-model.md §2 MOD-004 and application-flow.md §MOD-004.
"""

from __future__ import annotations

import datetime
import io
import json
import logging
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.orm import Session as _Session

from db.models import MetadataDraft, Upload
from db.session import get_db
from services import encryption_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/upload", tags=["upload"])

# YouTube video category IDs (Data API v3)
_CATEGORY_MAP: dict[str, str] = {
    "Education": "27",
    "Entertainment": "24",
    "Gaming": "20",
    "Science & Technology": "28",
    "Sports": "17",
    "Travel & Events": "19",
    "Howto & Style": "26",
    "People & Blogs": "22",
    "Music": "10",
    "News & Politics": "25",
    "Film & Animation": "1",
}
_DEFAULT_CATEGORY_ID = "22"  # People & Blogs


# ── Pydantic schemas ──────────────────────────────────────────────────────────


class UploadRequest(BaseModel):
    """Request body for POST /api/upload — see schema/MOD-004-api-schema.yaml."""

    metadata_id: str


# ── Internal helpers ──────────────────────────────────────────────────────────


def _category_id(category: str | None) -> str:
    if not category:
        return _DEFAULT_CATEGORY_ID
    return _CATEGORY_MAP.get(category, _DEFAULT_CATEGORY_ID)


def _token_path() -> Path:
    return Path(os.environ["OAUTH_TOKEN_FILE"])


def _get_credentials() -> Credentials:
    """Decrypt the stored refresh token and return refreshed Google credentials."""
    token_path = _token_path()
    encrypted = token_path.read_text(encoding="utf-8")
    decrypted = encryption_service.decrypt(encrypted)
    token_data = json.loads(decrypted)
    refresh_token = token_data["refresh_token"]

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    # Refresh access token from the stored refresh token
    creds.refresh(Request())
    return creds


def _new_db_session() -> _Session:
    """Create a one-off SQLAlchemy Session for use in background tasks."""
    engine = create_engine(os.environ["DATABASE_URL"])
    return _Session(engine)


# ── Background task ───────────────────────────────────────────────────────────


def _bg_youtube_upload(upload_id: str, metadata_id: str) -> None:
    """Background task: perform YouTube resumable upload and update row status.

    Status transitions: uploading → success | failed
    """
    with _new_db_session() as db:
        upload: Upload | None = db.get(Upload, upload_id)
        if upload is None:
            logger.error("Background task: upload %s not found", upload_id)
            return

        try:
            # Resolve metadata → process job → video file
            draft: MetadataDraft | None = db.get(MetadataDraft, metadata_id)
            if draft is None:
                raise ValueError(f"Metadata draft {metadata_id!r} not found")

            process_job = draft.process_job
            if process_job is None or not process_job.output_path:
                raise ValueError("No processed video file is available for this metadata draft")

            video_path = Path(process_job.output_path)
            if not video_path.exists():
                raise FileNotFoundError(f"Processed video file not found: {video_path}")

            # Build video description with #Shorts tag appended
            tags = [t.strip() for t in (draft.hashtags or "").split(",") if t.strip()]
            description = (draft.description or "").strip()
            if "#Shorts" not in description:
                description = (description + "\n#Shorts").strip()

            # Authenticate and build YouTube API client
            creds = _get_credentials()
            youtube = build("youtube", "v3", credentials=creds)

            insert_request = youtube.videos().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": draft.title or "",
                        "description": description,
                        "tags": tags,
                        "categoryId": _category_id(draft.category),
                    },
                    "status": {
                        "privacyStatus": "public",
                    },
                },
                media_body=MediaIoBaseUpload(
                    io.FileIO(str(video_path)),
                    mimetype="video/*",
                    chunksize=-1,
                    resumable=True,
                ),
            )

            response = None
            while response is None:
                chunk_status, response = insert_request.next_chunk()
                if chunk_status:
                    pct = int(chunk_status.progress() * 100)
                    upload.progress_pct = pct
                    upload.updated_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
                    db.commit()

            video_id: str = response["id"]
            upload.youtube_video_id = video_id
            upload.youtube_url = f"https://www.youtube.com/shorts/{video_id}"
            upload.status = "success"
            upload.progress_pct = 100
            upload.updated_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
            db.commit()
            logger.info(
                "Upload %s succeeded: https://www.youtube.com/shorts/%s",
                upload_id,
                video_id,
            )

        except Exception as exc:  # noqa: BLE001
            logger.error("YouTube upload failed for job %s: %s", upload_id, exc)
            upload.status = "failed"
            upload.error_message = str(exc)
            upload.updated_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
            db.commit()


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post("", status_code=202)
async def start_upload(
    body: UploadRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Start a YouTube upload for the confirmed metadata draft.

    Preconditions:
      - OAuth token file must exist (connected=true).
      - metadata_id must reference an existing metadata_drafts row.

    Returns HTTP 202 immediately with UploadJobResponse (status=uploading).
    The actual YouTube API upload runs in a background task.
    """
    # Guard: OAuth must be connected
    if not _token_path().exists():
        return JSONResponse(
            status_code=400,
            content={
                "error": "NOT_CONNECTED",
                "message": (
                    "YouTube account is not connected. "
                    "Call GET /api/auth/youtube to obtain the authorization URL."
                ),
            },
        )

    # Guard: metadata draft must exist
    draft: MetadataDraft | None = db.get(MetadataDraft, body.metadata_id)
    if draft is None:
        return JSONResponse(
            status_code=400,
            content={
                "error": "METADATA_NOT_FOUND",
                "message": f"Metadata draft '{body.metadata_id}' not found",
            },
        )

    upload_id = str(uuid.uuid4())
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    upload = Upload(
        id=upload_id,
        metadata_id=body.metadata_id,
        status="uploading",
        progress_pct=0,
        created_at=now,
        updated_at=now,
    )
    db.add(upload)
    db.commit()

    background_tasks.add_task(_bg_youtube_upload, upload_id, body.metadata_id)

    return JSONResponse(
        status_code=202,
        content={
            "id": upload_id,
            "metadata_id": body.metadata_id,
            "status": "uploading",
            "progress_pct": 0,
        },
    )


@router.get("/{upload_id}/status")
async def get_upload_status(
    upload_id: str,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Poll the status of a YouTube upload job.

    Returns HTTP 200 with UploadJobResponse when found, HTTP 404 otherwise.
    """
    upload: Upload | None = db.get(Upload, upload_id)
    if upload is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"Upload job '{upload_id}' not found",
            },
        )

    content: dict = {
        "id": upload.id,
        "metadata_id": upload.metadata_id,
        "status": upload.status,
        "progress_pct": upload.progress_pct if upload.progress_pct is not None else 0,
    }
    if upload.youtube_video_id:
        content["youtube_video_id"] = upload.youtube_video_id
    if upload.youtube_url:
        content["youtube_url"] = upload.youtube_url
    if upload.error_message:
        content["error_message"] = upload.error_message

    return JSONResponse(content=content)
