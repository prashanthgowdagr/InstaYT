"""yt-dlp download service for public Instagram Reels.

Wraps yt-dlp as a blocking subprocess with a configurable timeout.
Duration extraction uses ffprobe; returns None gracefully if ffprobe
is unavailable (duration_s column is nullable).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess

logger = logging.getLogger(__name__)

# Default 120-second limit; overridable via env for integration test scenarios.
YT_DLP_TIMEOUT_S: int = int(os.environ.get("YT_DLP_TIMEOUT_S", "120"))


def download_reel(url: str, output_dir: str) -> tuple[str, int | None]:
    """Download a public Instagram Reel using yt-dlp.

    Args:
        url: Public Instagram Reel URL (already validated by the caller).
        output_dir: Temporary directory to write the video file into.

    Returns:
        ``(file_path, duration_s)`` on success; ``duration_s`` may be ``None``
        when ffprobe is unavailable.

    Raises:
        TimeoutError: yt-dlp ran longer than ``YT_DLP_TIMEOUT_S`` seconds.
        RuntimeError: yt-dlp exited with a non-zero return code or no output
            file was created; ``str(exc)`` contains stderr detail.
    """
    output_template = os.path.join(output_dir, "%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "--no-warnings",
        "--socket-timeout",
        "30",
        "-o",
        output_template,
        url,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=YT_DLP_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise TimeoutError("Download timed out — check your connection")

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip() or "yt-dlp failed with non-zero exit code"
        )

    # Locate the downloaded file
    downloaded = [
        os.path.join(output_dir, fname)
        for fname in os.listdir(output_dir)
        if os.path.isfile(os.path.join(output_dir, fname))
    ]
    if not downloaded:
        raise RuntimeError("yt-dlp succeeded but produced no output file")

    file_path = downloaded[0]
    duration_s = extract_duration(file_path)
    return file_path, duration_s


def extract_duration(file_path: str) -> int | None:
    """Extract video duration in integer seconds using ffprobe.

    Returns ``None`` gracefully when ffprobe is absent or the file cannot be
    probed — the ``duration_s`` column is nullable and callers handle ``None``.
    """
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_entries",
                "format=duration",
                file_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode == 0:
            data = json.loads(result.stdout)
            raw = data.get("format", {}).get("duration", "0")
            return int(float(raw))
    except (
        subprocess.TimeoutExpired,
        FileNotFoundError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        logger.warning("Could not extract duration from %s: %s", file_path, exc)
    return None
