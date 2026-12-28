"""AI Metadata Generation and Editing API — MOD-003.

Three endpoints (schema: schema/MOD-003-api-schema.yaml):

  POST /api/metadata/generate
      Accept {process_id, niche_hint}, create a metadata_drafts row with
      status=generating, dispatch background AI generation, and return 202
      immediately with {metadata_id, status: "generating"}.

  GET  /api/metadata/{metadata_id}
      Return the current MetadataDraftResponse for a known metadata_drafts row.
      Callers poll until status != "generating".  404 for unknown IDs.

  PUT  /api/metadata/{metadata_id}
      Apply a partial UpdateMetadataRequest (only present fields are updated)
      and return the updated MetadataDraftResponse with HTTP 200.
      404 for unknown IDs.

Background generation:
  The background task calls ``services.gemini_service.generate_metadata``.
  On ANY failure (key absent, HTTP error, bad response) it inserts an empty
  draft (ai_generated=False) — never returns an error to the client.

See architecture-overview.md §5 and data-model.md §2 MOD-003.
"""

from __future__ import annotations

import datetime
import logging
import os
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import MetadataDraft, ProcessJob
from db.session import get_db
from services import gemini_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/metadata", tags=["metadata"])


# ── Pydantic schemas (mirrors schema/MOD-003-api-schema.yaml) ─────────────────


class GenerateMetadataRequest(BaseModel):
    """Request body for POST /api/metadata/generate."""

    process_id: str
    niche_hint: str | None = None


class UpdateMetadataRequest(BaseModel):
    """Request body for PUT /api/metadata/{metadata_id} — all fields optional."""

    niche: str | None = None
    title: str | None = None
    description: str | None = None
    hashtags: str | None = None
    keywords: str | None = None
    category: str | None = None


class MetadataJobAccepted(BaseModel):
    """Response body for POST /api/metadata/generate (HTTP 202)."""

    metadata_id: str
    status: str


class MetadataDraftResponse(BaseModel):
    """Response body for GET and PUT endpoints."""

    id: str
    process_id: str
    status: str
    ai_generated: bool
    niche: str | None = None
    title: str | None = None
    description: str | None = None
    hashtags: str | None = None
    keywords: str | None = None
    category: str | None = None
    created_at: str | None = None


# ── Internal helpers ──────────────────────────────────────────────────────────


def _error_response(error_code: str, message: str, http_status: int = 422) -> JSONResponse:
    """Return a JSON error response following ErrorResponse schema."""
    return JSONResponse(
        status_code=http_status,
        content={"error": error_code, "message": message},
    )


def _draft_to_dict(draft: MetadataDraft) -> dict:
    """Serialize a MetadataDraft ORM object to a JSON-serialisable dict."""
    return {
        "id": draft.id,
        "process_id": draft.process_id,
        "status": draft.status,
        "ai_generated": draft.ai_generated,
        "niche": draft.niche,
        "title": draft.title,
        "description": draft.description,
        "hashtags": draft.hashtags,
        "keywords": draft.keywords,
        "category": draft.category,
        "created_at": draft.created_at.isoformat() if draft.created_at else None,
    }


def _new_session() -> Session:
    """Create a one-off SQLAlchemy Session for use in background tasks."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session as _Session

    engine = create_engine(os.environ["DATABASE_URL"])
    return _Session(engine)


# ── Background task: Gemini generation ───────────────────────────────────────


def _bg_generate(
    metadata_id: str,
    output_path: str | None,
    niche_hint: str | None,
) -> None:
    """Background task: run Gemini generation and update metadata_drafts status.

    On any failure (key absent, HTTP error, bad response): sets status=ready
    with ai_generated=False and empty text fields — never raises.

    Status transitions: generating → ready
    """
    with _new_session() as db:
        draft: MetadataDraft | None = db.get(MetadataDraft, metadata_id)
        if draft is None:
            logger.error("Background task: metadata draft %s not found", metadata_id)
            return

        result = gemini_service.generate_metadata(output_path, niche_hint)

        if result is not None:
            draft.niche = result["niche"]
            draft.title = result["title"]
            draft.description = result["description"]
            draft.hashtags = result["hashtags"]
            draft.keywords = result["keywords"]
            draft.category = result["category"]
            draft.ai_generated = True
            logger.info("Gemini generation succeeded for metadata %s", metadata_id)
        else:
            # Fallback: insert empty draft, never error to client
            logger.info(
                "Gemini generation failed for metadata %s — inserting empty draft", metadata_id
            )

        draft.status = "ready"
        db.commit()


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post("/generate", status_code=202)
async def generate_metadata(
    body: GenerateMetadataRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Accept a metadata generation request for a completed process job.

    Validates the process_id, creates a metadata_drafts row with
    status=generating, and dispatches the AI generation as a background task.
    Returns HTTP 202 immediately with {metadata_id, status: "generating"}.
    """
    # Validate process_id exists
    process_job: ProcessJob | None = db.get(ProcessJob, body.process_id)
    if process_job is None:
        return _error_response(
            "NOT_FOUND",
            f"Process job '{body.process_id}' not found",
            http_status=404,
        )

    # Create metadata_drafts row with status=generating
    metadata_id = str(uuid.uuid4())
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)
    draft = MetadataDraft(
        id=metadata_id,
        process_id=body.process_id,
        status="generating",
        ai_generated=False,
        created_at=now,
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)

    # Dispatch background generation
    background_tasks.add_task(
        _bg_generate,
        metadata_id=metadata_id,
        output_path=process_job.output_path,
        niche_hint=body.niche_hint,
    )

    return JSONResponse(
        status_code=202,
        content={"metadata_id": metadata_id, "status": "generating"},
    )


@router.get("/{metadata_id}")
async def get_metadata(
    metadata_id: str,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Poll metadata generation status.

    Returns HTTP 200 with MetadataDraftResponse when the row exists,
    HTTP 404 with ErrorResponse when it does not.
    Callers poll until status != "generating".
    """
    draft: MetadataDraft | None = db.get(MetadataDraft, metadata_id)
    if draft is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"Metadata '{metadata_id}' not found",
            },
        )

    return JSONResponse(status_code=200, content=_draft_to_dict(draft))


@router.put("/{metadata_id}")
async def update_metadata(
    metadata_id: str,
    body: UpdateMetadataRequest,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Apply a partial update to a metadata draft.

    Only the fields present in the request body are updated.
    Returns HTTP 200 with the full updated MetadataDraftResponse.
    HTTP 404 when the metadata_id does not exist.
    """
    draft: MetadataDraft | None = db.get(MetadataDraft, metadata_id)
    if draft is None:
        return JSONResponse(
            status_code=404,
            content={
                "error": "NOT_FOUND",
                "message": f"Metadata '{metadata_id}' not found",
            },
        )

    # Apply only the supplied fields (partial update)
    if body.niche is not None:
        draft.niche = body.niche
    if body.title is not None:
        draft.title = body.title
    if body.description is not None:
        draft.description = body.description
    if body.hashtags is not None:
        draft.hashtags = body.hashtags
    if body.keywords is not None:
        draft.keywords = body.keywords
    if body.category is not None:
        draft.category = body.category

    db.commit()
    db.refresh(draft)

    return JSONResponse(status_code=200, content=_draft_to_dict(draft))
