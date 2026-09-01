"""Settings API — MOD-006.

Two endpoints (schema: schema/MOD-006-api-schema.yaml):

  GET  /api/settings                — reads gemini_api_key from app_settings.
                                      Returns {"gemini_key_set": false} when absent,
                                      or {"gemini_key_set": true, "gemini_key_masked": "...XXXX"}
                                      (last 4 chars of plaintext) when present.
                                      Raw ciphertext is never returned.
  PUT  /api/settings/gemini-key     — validates key starts with "AIzaSy" (422 otherwise),
                                      encrypts via encryption_service.encrypt(), and UPSERTs
                                      the app_settings row for key='gemini_api_key'.
                                      Returns SettingsResponse on success.

See architecture-overview.md §5 Cross-Cutting Concerns and data-model.md §2 MOD-006.
"""

from __future__ import annotations

import datetime
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from db.models import AppSettings
from db.session import get_db
from services import encryption_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/settings", tags=["settings"])

_GEMINI_KEY_SETTING = "gemini_api_key"
_GEMINI_KEY_PREFIX = "AIzaSy"


# ── Pydantic schemas (mirrors schema/MOD-006-api-schema.yaml) ─────────────────


class SettingsResponse(BaseModel):
    """Response body for GET /api/settings and PUT /api/settings/gemini-key."""

    gemini_key_set: bool
    gemini_key_masked: str | None = None


class SaveGeminiKeyRequest(BaseModel):
    """Request body for PUT /api/settings/gemini-key."""

    key: str


# ── Internal helpers ──────────────────────────────────────────────────────────


def _error_response(error_code: str, message: str, http_status: int = 422) -> JSONResponse:
    """Return a JSON error response following ErrorResponse schema."""
    return JSONResponse(
        status_code=http_status,
        content={"error": error_code, "message": message},
    )


def _mask_key(plaintext: str) -> str:
    """Return the masked key representation: '...' + last 4 characters."""
    return f"...{plaintext[-4:]}"


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.get("", response_model=SettingsResponse)
async def get_settings(db: Session = Depends(get_db)) -> JSONResponse:
    """Return the current Gemini API key state.

    - No key stored: ``{"gemini_key_set": false}``
    - Key stored:    ``{"gemini_key_set": true, "gemini_key_masked": "...XXXX"}``

    The raw ciphertext is never returned.
    """
    row: AppSettings | None = db.get(AppSettings, _GEMINI_KEY_SETTING)
    if row is None:
        return JSONResponse(status_code=200, content={"gemini_key_set": False})

    plaintext = encryption_service.decrypt(row.value_encrypted)
    return JSONResponse(
        status_code=200,
        content={"gemini_key_set": True, "gemini_key_masked": _mask_key(plaintext)},
    )


@router.put("/gemini-key", response_model=SettingsResponse)
async def save_gemini_key(
    body: SaveGeminiKeyRequest,
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Validate, encrypt, and upsert the Gemini API key.

    The submitted key must begin with ``AIzaSy``; otherwise HTTP 422 is returned
    with ``ErrorResponse`` containing ``"API key must start with AIzaSy"``.

    On success, the ``app_settings`` row for ``key='gemini_api_key'`` is upserted
    (INSERT on first call, UPDATE on subsequent calls — no duplicate rows) and
    ``SettingsResponse`` is returned with ``gemini_key_set: true`` and the correct
    masked suffix.
    """
    if not body.key.startswith(_GEMINI_KEY_PREFIX):
        return _error_response(
            "INVALID_GEMINI_KEY",
            "API key must start with AIzaSy",
        )

    ciphertext = encryption_service.encrypt(body.key)
    now = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

    row: AppSettings | None = db.get(AppSettings, _GEMINI_KEY_SETTING)
    if row is None:
        row = AppSettings(
            key=_GEMINI_KEY_SETTING,
            value_encrypted=ciphertext,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.value_encrypted = ciphertext
        row.updated_at = now

    db.commit()

    return JSONResponse(
        status_code=200,
        content={"gemini_key_set": True, "gemini_key_masked": _mask_key(body.key)},
    )
