"""YouTube OAuth 2.0 API — MOD-004.

Three auth endpoints and one disconnect endpoint:

  GET    /api/auth/youtube           — Build and return Google OAuth consent URL.
  GET    /api/auth/youtube/callback  — Exchange auth code, store encrypted token, redirect.
  GET    /api/auth/youtube/status    — Check token file presence and return connected state.
  DELETE /api/auth/youtube           — Revoke token and delete token file.

Token storage: the refresh token is encrypted via encryption_service (MOD-000) and
written as a JSON payload to the path in OAUTH_TOKEN_FILE. Format::

    encryption_service.encrypt(json.dumps({"refresh_token": "...", "email": "..."}))

See architecture-overview.md §3 and data-model.md §2 MOD-004.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse, RedirectResponse
from google_auth_oauthlib.flow import Flow

from services import encryption_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

_YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "openid",
    "email",
]

# Redirect URI registered in Google Cloud Console and used during token exchange.
# Points at this callback endpoint on the backend.
_REDIRECT_URI = "http://localhost:8000/api/auth/youtube/callback"


# ── Internal helpers ──────────────────────────────────────────────────────────


def _build_flow() -> Flow:
    """Construct a google_auth_oauthlib Flow from env-sourced client config."""
    client_config = {
        "web": {
            "client_id": os.environ["GOOGLE_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [_REDIRECT_URI],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=_YOUTUBE_SCOPES)
    flow.redirect_uri = _REDIRECT_URI
    return flow


def _decode_id_token_email(id_token: str | None) -> str | None:
    """Extract email from a Google id_token JWT payload without verification.

    The id_token is a JWT; we only need the email from the payload section.
    We do not verify the signature here — the token was issued during a
    successful code exchange with Google's token endpoint.
    """
    if not id_token:
        return None
    try:
        parts = str(id_token).split(".")
        # A valid JWT has exactly 3 parts (header.payload.signature)
        if len(parts) != 3:
            return None
        # Add padding to make base64 length a multiple of 4
        padded = parts[1] + "=" * (4 - len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        return payload.get("email")
    except Exception:  # noqa: BLE001
        return None


def _token_path() -> Path:
    return Path(os.environ["OAUTH_TOKEN_FILE"])


def _read_token_data() -> dict | None:
    """Read and decrypt the token file, returning parsed JSON or None on failure."""
    path = _token_path()
    if not path.exists():
        return None
    try:
        encrypted = path.read_text(encoding="utf-8")
        decrypted = encryption_service.decrypt(encrypted)
        return json.loads(decrypted)
    except Exception:  # noqa: BLE001
        logger.warning("Failed to read/decrypt token file at %s", path)
        return None


def _revoke_token_sync(refresh_token: str) -> None:
    """Best-effort synchronous token revocation via Google's revoke endpoint."""
    try:
        httpx.post(
            "https://oauth2.googleapis.com/revoke",
            params={"token": refresh_token},
            timeout=5.0,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Token revocation failed; proceeding with local deletion")


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.get("/youtube")
async def initiate_youtube_oauth() -> JSONResponse:
    """Build and return the Google OAuth consent URL.

    Returns HTTP 200 with::

        {"redirect_url": "https://accounts.google.com/o/oauth2/..."}

    The React SPA opens the URL in a browser tab to initiate user consent.
    """
    flow = _build_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",  # force refresh_token issuance on every consent
    )
    return JSONResponse(content={"redirect_url": auth_url})


@router.get("/youtube/callback")
async def youtube_oauth_callback(code: str | None = None):
    """Exchange Google auth code for tokens, store encrypted, redirect to React SPA.

    Success: 302 redirect to {FRONTEND_URL}/auth/callback?status=connected
    Failure: 400 ErrorResponse
    """
    if not code:
        return JSONResponse(
            status_code=400,
            content={"error": "MISSING_CODE", "message": "Authorization code is required"},
        )

    try:
        flow = _build_flow()
        # Disable scope checking — Google may return a subset of requested scopes.
        os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
        flow.fetch_token(code=code)
        credentials = flow.credentials

        refresh_token = credentials.refresh_token
        if not refresh_token:
            return JSONResponse(
                status_code=400,
                content={
                    "error": "NO_REFRESH_TOKEN",
                    "message": (
                        "Google did not return a refresh token. "
                        "Try revoking access and reconnecting."
                    ),
                },
            )

        # Extract email from id_token payload (no network call needed)
        id_token = getattr(credentials, "id_token", None)
        email = _decode_id_token_email(id_token) or ""

        # Encrypt and persist the token data
        token_data = json.dumps({"refresh_token": refresh_token, "email": email})
        encrypted = encryption_service.encrypt(token_data)
        token_file = _token_path()
        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(encrypted, encoding="utf-8")

        frontend_url = os.environ["FRONTEND_URL"].rstrip("/")
        return RedirectResponse(
            url=f"{frontend_url}/auth/callback?status=connected",
            status_code=302,
        )

    except Exception as exc:  # noqa: BLE001
        logger.error("OAuth callback error: %s", exc)
        return JSONResponse(
            status_code=400,
            content={"error": "OAUTH_ERROR", "message": str(exc)},
        )


@router.get("/youtube/status")
async def get_youtube_auth_status() -> JSONResponse:
    """Return OAuth connection status.

    Returns HTTP 200 with::

        {"connected": true, "email": "user@example.com"}   # when token file exists
        {"connected": false}                                # when no token file
    """
    token_data = _read_token_data()
    if token_data is None:
        return JSONResponse(content={"connected": False})

    response: dict = {"connected": True}
    email = token_data.get("email", "")
    if email:
        response["email"] = email
    return JSONResponse(content=response)


@router.delete("/youtube")
async def disconnect_youtube() -> JSONResponse:
    """Revoke the stored OAuth token and delete the token file.

    Always returns HTTP 200 with ``{"connected": false}``.  Revocation errors
    are logged but do not prevent the file from being deleted.
    """
    token_data = _read_token_data()
    if token_data is not None:
        # Best-effort token revocation — failure does not block deletion
        refresh_token = token_data.get("refresh_token", "")
        if refresh_token:
            # Run revocation in a separate thread to avoid blocking the event loop
            import asyncio

            await asyncio.to_thread(_revoke_token_sync, refresh_token)

        path = _token_path()
        if path.exists():
            path.unlink()

    return JSONResponse(content={"connected": False})
