"""FFmpeg video processing service — MOD-002.

Provides two functions used by the process API:

  run_ffmpeg_pipeline(input_path, output_path, trim_start, trim_end)
    Apply trim, scale to 9:16 with a blurred-background pillarbox, encode H.264
    1080×1920 at ~8 Mbps. Raises subprocess.CalledProcessError on failure.

  extract_thumbnail(video_path, thumbnail_path, at_seconds=1.0)
    Extract a single frame at ``at_seconds`` from ``video_path`` to
    ``thumbnail_path``.  Non-fatal in the pipeline — caller treats failure as a
    warning, not a status=error transition.

Both functions raise FileNotFoundError if ffmpeg/ffprobe are absent from PATH.
See architecture-overview.md: FFmpeg is bundled in the Docker image; on a local
dev machine ffmpeg must be on PATH or tests that exercise the pipeline are
skipped via pytest.mark.skipif(shutil.which("ffmpeg") is None, ...).
"""

from __future__ import annotations

import logging
import subprocess

logger = logging.getLogger(__name__)

# ── Pipeline constants ────────────────────────────────────────────────────────

_OUTPUT_WIDTH = 1080
_OUTPUT_HEIGHT = 1920
_VIDEO_BITRATE = "8M"
_VIDEO_CODEC = "libx264"
_AUDIO_CODEC = "aac"

# Blurred-background pillarbox filter:
#   split the decoded video into two paths —
#   [bg] scale+crop to fill 1080×1920 fully, then apply Gaussian blur
#   [fg] scale to fit within 1080×1920 (letterbox/pillarbox, no crop)
#   overlay [fg] centered on [bg]
_FILTER_COMPLEX = (
    f"[0:v]split=2[fg_in][bg_in];"
    f"[bg_in]scale={_OUTPUT_WIDTH}:{_OUTPUT_HEIGHT}:"
    f"force_original_aspect_ratio=increase,"
    f"crop={_OUTPUT_WIDTH}:{_OUTPUT_HEIGHT},"
    f"boxblur=20:5[bg];"
    f"[fg_in]scale={_OUTPUT_WIDTH}:{_OUTPUT_HEIGHT}:"
    f"force_original_aspect_ratio=decrease[fg];"
    f"[bg][fg]overlay=(W-w)/2:(H-h)/2[out]"
)


def run_ffmpeg_pipeline(
    input_path: str,
    output_path: str,
    trim_start: int = 0,
    trim_end: int | None = None,
) -> None:
    """Convert ``input_path`` to a 9:16 blurred-pillarbox 1080×1920 H.264 MP4.

    Parameters
    ----------
    input_path:
        Absolute path of the source video file (must exist).
    output_path:
        Absolute path where the output MP4 should be written.
    trim_start:
        Seek to this offset (seconds) before decoding.  Default 0 (no offset).
    trim_end:
        Stop decoding at this offset (seconds).  ``None`` means decode to end.

    Raises
    ------
    subprocess.CalledProcessError
        When the ffmpeg process exits with a non-zero return code.
    FileNotFoundError
        When ffmpeg is not on PATH.
    """
    # Build input seek/trim options placed BEFORE -i for fast seeking
    seek_args: list[str] = []
    if trim_start:
        seek_args += ["-ss", str(trim_start)]
    if trim_end is not None:
        seek_args += ["-to", str(trim_end)]

    cmd = [
        "ffmpeg",
        "-y",  # overwrite without prompting
        *seek_args,
        "-i",
        input_path,
        "-filter_complex",
        _FILTER_COMPLEX,
        "-map",
        "[out]",
        "-map",
        "0:a?",  # copy audio if present (optional stream)
        "-c:v",
        _VIDEO_CODEC,
        "-b:v",
        _VIDEO_BITRATE,
        "-c:a",
        _AUDIO_CODEC,
        "-movflags",
        "+faststart",
        output_path,
    ]

    logger.info("Running FFmpeg pipeline: %s → %s", input_path, output_path)
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        logger.error(
            "FFmpeg pipeline failed (exit %d):\nstdout: %s\nstderr: %s",
            result.returncode,
            result.stdout,
            result.stderr,
        )
        raise subprocess.CalledProcessError(
            result.returncode,
            cmd,
            output=result.stdout,
            stderr=result.stderr,
        )

    logger.info("FFmpeg pipeline completed: %s", output_path)


def extract_thumbnail(
    video_path: str,
    thumbnail_path: str,
    at_seconds: float = 1.0,
) -> None:
    """Write a single JPEG frame at ``at_seconds`` from ``video_path``.

    Parameters
    ----------
    video_path:
        Path to the source video (typically the output of ``run_ffmpeg_pipeline``).
    thumbnail_path:
        Destination path for the JPEG thumbnail.
    at_seconds:
        Seek position in seconds.  Default 1.0 (spec: "Extract thumbnail at 1s").

    Raises
    ------
    subprocess.CalledProcessError
        When ffmpeg exits non-zero (e.g., video too short to seek to ``at_seconds``).
    FileNotFoundError
        When ffmpeg is not on PATH.

    Note: failures are intentionally non-fatal — the caller logs at WARNING level
    but does NOT transition process_jobs.status to error.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(at_seconds),
        "-i",
        video_path,
        "-vframes",
        "1",
        "-f",
        "image2",
        thumbnail_path,
    ]

    logger.info(
        "Extracting thumbnail from %s at %.1fs → %s", video_path, at_seconds, thumbnail_path
    )
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        logger.warning(
            "Thumbnail extraction failed (exit %d) — continuing without thumbnail:\n%s",
            result.returncode,
            result.stderr,
        )
        raise subprocess.CalledProcessError(
            result.returncode,
            cmd,
            output=result.stdout,
            stderr=result.stderr,
        )
