"""Settings API — MOD-006.

Two endpoints (schema: schema/MOD-006-api-schema.yaml):

  GET  /api/settings                — reads gemini_api_key from app_settings.
                                      Returns {"gemini_key_set": false} when absent,
                                      or {"gemini_key_set": true, "gemini_key_masked": "...XXXX"}
                                      (last 4 chars of plaintext) when present.
                                      Raw ciphertext is never returned.
  PUT  /api/settings/gemini-key     — validates key shape (no prefix enforced; 422 otherwise),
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
# Google issues API keys in more than one format (e.g. "AIzaSy…" and newer
# "AQ.…" keys), so only sanity-check the shape; Google itself validates the key.
_GEMINI_KEY_MIN_LEN = 8
_GEMINI_KEY_MAX_LEN = 512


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

    Surrounding whitespace is trimmed. The key is rejected with HTTP 422
    (``INVALID_GEMINI_KEY``) only if it is empty/too short, too long, or contains
    whitespace. No prefix is enforced because Google issues keys in several formats.

    On success, the ``app_settings`` row for ``key='gemini_api_key'`` is upserted
    (INSERT on first call, UPDATE on subsequent calls — no duplicate rows) and
    ``SettingsResponse`` is returned with ``gemini_key_set: true`` and the correct
    masked suffix.
    """
    key = body.key.strip()
    if not (_GEMINI_KEY_MIN_LEN <= len(key) <= _GEMINI_KEY_MAX_LEN) or any(
        ch.isspace() for ch in key
    ):
        return _error_response(
            "INVALID_GEMINI_KEY",
            "API key looks invalid: it must be a single token without spaces",
        )

    ciphertext = encryption_service.encrypt(key)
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
        content={"gemini_key_set": True, "gemini_key_masked": _mask_key(key)},
    )
