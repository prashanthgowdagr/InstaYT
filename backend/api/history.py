"""Upload History Dashboard API — MOD-005.

One read-only endpoint:

  GET /api/history  — Paginated, filterable, sortable upload history.

The handler performs a parameterized SELECT on the ``uploads`` table LEFT
JOINed with ``metadata_drafts`` to resolve the video title.  No new tables
are introduced by this module.

Query parameters:
  status    (optional) — filter by upload status: pending|uploading|success|failed
  sort      (optional) — newest (default) or oldest
  page      (int, default 1)    — 1-indexed page number
  per_page  (int, default 20, max 100) — items per page

Response schema: HistoryListResponse (see schema/MOD-005-api-schema.yaml).

See data-model.md §2 MOD-005 and architecture-overview.md §3.
"""

from __future__ import annotations

import logging
import math

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import MetadataDraft, Upload
from db.session import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/history", tags=["history"])


# ── Pydantic schemas (mirrors schema/MOD-005-api-schema.yaml) ─────────────────


class HistoryItem(BaseModel):
    """A single upload history record joined with its metadata draft title."""

    id: str
    title: str
    status: str
    youtube_url: str | None
    created_at: str


class HistoryListResponse(BaseModel):
    """Paginated list of upload history records."""

    items: list[HistoryItem]
    total: int
    page: int
    per_page: int
    total_pages: int


# ── Route ─────────────────────────────────────────────────────────────────────


@router.get("", response_model=HistoryListResponse)
def list_upload_history(
    status: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=20, ge=1),
    db: Session = Depends(get_db),
) -> HistoryListResponse:
    """Return a paginated, filterable, sortable history of all upload jobs.

    The title field is resolved via a LEFT JOIN with metadata_drafts.
    When no matching metadata title exists, an empty string is returned.
    """
    # Cap per_page at 100 (spec: "max 100")
    effective_per_page = min(per_page, 100)

    # Build base query — LEFT JOIN uploads with metadata_drafts for title
    query = db.query(Upload, MetadataDraft).outerjoin(
        MetadataDraft, Upload.metadata_id == MetadataDraft.id
    )

    # Apply status filter via bind parameter (PY-SEC-002 — no raw string formatting)
    if status is not None:
        query = query.filter(Upload.status == status)

    # Apply sort order
    if sort == "oldest":
        query = query.order_by(Upload.created_at.asc())
    else:
        # Default: newest first
        query = query.order_by(Upload.created_at.desc())

    # Total count before pagination
    total = query.count()

    # Calculate total pages
    total_pages = math.ceil(total / effective_per_page) if total > 0 else 0

    # Apply pagination
    offset = (page - 1) * effective_per_page
    rows = query.offset(offset).limit(effective_per_page).all()

    # Build response items
    items: list[HistoryItem] = []
    for upload, metadata in rows:
        title = ""
        if metadata is not None and metadata.title:
            title = metadata.title

        items.append(
            HistoryItem(
                id=upload.id,
                title=title,
                status=upload.status,
                youtube_url=upload.youtube_url,
                created_at=upload.created_at.isoformat() if upload.created_at else "",
            )
        )

    return HistoryListResponse(
        items=items,
        total=total,
        page=page,
        per_page=effective_per_page,
        total_pages=total_pages,
    )
