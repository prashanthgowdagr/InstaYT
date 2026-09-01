"""InstaYT backend — FastAPI application entrypoint.

Boot order (non-negotiable):
  1. config/env_check.py validates ALL required env vars → fail fast with
     ERR_CDR_78_EX_CONFIG before any framework or ORM code runs.
  2. FastAPI app is created and middleware registered.
  3. Routes are included.
  4. SQLAlchemy engine is created lazily on first request.

See architecture-overview.md §3 Backend/Frontend Split.
"""

from __future__ import annotations

import logging
import os

from config.env_check import check_env

# Validate environment BEFORE any other module reads configuration.
check_env()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from api.auth import router as auth_router
from api.history import router as history_router
from api.ingest import router as ingest_router
from api.metadata import router as metadata_router
from api.process import router as process_router
from api.settings import router as settings_router
from api.upload import router as upload_router

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ── Application ──────────────────────────────────────────────────────────────

app = FastAPI(
    title="InstaYT",
    version="0.1.0",
    description="Local tool to convert Instagram Reels to YouTube Shorts.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ.get("FRONTEND_URL", "http://localhost:5173")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Health check schema ───────────────────────────────────────────────────────


class HealthResponse(BaseModel):
    """Response schema for GET /health — see schema/MOD-000-api-schema.yaml."""

    status: str
    version: str
    db: str


# ── Routes ────────────────────────────────────────────────────────────────────

app.include_router(auth_router)
app.include_router(history_router)
app.include_router(ingest_router)
app.include_router(process_router)
app.include_router(settings_router)
app.include_router(metadata_router)
app.include_router(upload_router)


@app.get("/health", response_model=HealthResponse, tags=["health"])
async def health() -> HealthResponse:
    """Health check — confirms the backend is running and the DB is reachable.

    Returns HTTP 200 with::

        {"status": "ok", "version": "...", "db": "connected"}

    when healthy.  Any database error is surfaced in the ``db`` field rather
    than causing a 5xx, so callers can distinguish network problems from app
    start failures.
    """
    db_status = "connected"
    try:
        engine = create_engine(os.environ["DATABASE_URL"])
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.warning("Health check DB probe failed: %s", exc)
        db_status = str(exc)

    return HealthResponse(status="ok", version="0.1.0", db=db_status)
