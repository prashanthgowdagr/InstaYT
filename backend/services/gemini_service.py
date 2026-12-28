"""Gemini AI metadata generation service — MOD-003.

Reads the Gemini API key exclusively from ``app_settings`` (encrypted via
``services/encryption_service.py``).  No ``GEMINI_API_KEY`` environment
variable is read.

On ANY failure (key absent, import error, HTTP error, malformed response),
:func:`generate_metadata` returns ``None`` so the caller inserts an empty
draft with ``ai_generated=False``.

See architecture-overview.md §3 Backend services and data-model.md §2 MOD-003.
"""

from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)

_GEMINI_KEY_SETTING = "gemini_api_key"


def _get_gemini_key() -> str | None:
    """Read and decrypt the Gemini API key from ``app_settings``.

    Returns ``None`` when the key is absent or decryption fails.
    Never reads ``GEMINI_API_KEY`` from the environment.
    """
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session

        from db.models import AppSettings
        from services import encryption_service

        engine = create_engine(os.environ["DATABASE_URL"])
        with Session(engine) as db:
            row: AppSettings | None = db.get(AppSettings, _GEMINI_KEY_SETTING)
            if row is None:
                logger.info("Gemini API key not set in app_settings — skipping AI generation")
                return None
            return encryption_service.decrypt(row.value_encrypted)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to read Gemini API key from app_settings: %s", exc)
        return None


def generate_metadata(output_path: str | None, niche_hint: str | None) -> dict | None:
    """Generate YouTube Shorts metadata using Google Gemini.

    Extracts a thumbnail frame from the processed video at ``output_path``
    (if available), then submits the frame and optional ``niche_hint`` to
    the Gemini 1.5 Flash model.

    Returns a ``dict`` with keys ``niche``, ``title``, ``description``,
    ``hashtags``, ``keywords``, ``category`` on success, or ``None`` on any
    failure so the caller can fall back to an empty draft.
    """
    api_key = _get_gemini_key()
    if api_key is None:
        return None

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)

        hint_section = f"\nContent niche hint from user: {niche_hint}" if niche_hint else ""
        prompt = (
            "You are a YouTube Shorts metadata expert. Generate metadata for a short vertical "
            f"video suitable for YouTube Shorts.{hint_section}\n\n"
            "Return ONLY a valid JSON object (no markdown code blocks, no extra text) with "
            "these exact keys:\n"
            "  niche: the content niche or topic (e.g. 'fitness', 'cooking', 'comedy')\n"
            "  title: catchy YouTube title under 60 characters\n"
            "  description: 2-3 sentence engaging description\n"
            "  hashtags: comma-separated hashtag words without # symbol (5-8 tags)\n"
            "  keywords: comma-separated SEO keywords (5-10 keywords)\n"
            "  category: YouTube category (e.g. 'Entertainment', 'Education', 'Sports')"
        )

        # Attempt to include a thumbnail frame if the video file exists
        image_parts: list[object] = []
        if output_path and os.path.isfile(output_path):
            image_parts = _extract_frame(output_path)

        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content([prompt, *image_parts])

        text = response.text.strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            lines = text.splitlines()
            # Drop first line (```json or ```) and last line (```)
            text = "\n".join(lines[1:-1])

        result = json.loads(text)

        required_fields = ("niche", "title", "description", "hashtags", "keywords", "category")
        missing = [f for f in required_fields if f not in result]
        if missing:
            logger.warning("Gemini response missing fields: %s", missing)
            return None

        return {
            "niche": str(result["niche"]),
            "title": str(result["title"]),
            "description": str(result["description"]),
            "hashtags": str(result["hashtags"]),
            "keywords": str(result["keywords"]),
            "category": str(result["category"]),
        }

    except Exception as exc:  # noqa: BLE001
        logger.warning("Gemini generation failed: %s", exc)
        return None


def _extract_frame(video_path: str) -> list[object]:
    """Extract a single thumbnail frame from a video file for Gemini vision input.

    Returns a list containing a Gemini ``Part`` object on success, or an empty
    list on any error (FFmpeg unavailable, file unreadable, etc.).
    """
    import subprocess
    import tempfile

    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            frame_path = tmp.name

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                video_path,
                "-vframes",
                "1",
                "-q:v",
                "2",
                frame_path,
            ],
            capture_output=True,
            timeout=10,
            check=True,
        )

        with open(frame_path, "rb") as f:
            frame_bytes = f.read()

        os.unlink(frame_path)
        return [{"mime_type": "image/jpeg", "data": frame_bytes}]

    except Exception as exc:  # noqa: BLE001
        logger.debug("Frame extraction skipped: %s", exc)
        return []
