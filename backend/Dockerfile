# InstaYT backend Dockerfile
#
# Build context: project root (./)
# Run: docker compose up (see docker-compose.yml)
#
# FFmpeg is installed inside the image so no host install is required.
# The Python path is set to /app so both `config.*` and application modules
# are importable without sys.path manipulation.

FROM python:3.11-slim

# ── System dependencies: FFmpeg + curl ───────────────────────────────────────
# curl is required by the docker-compose healthcheck (GET /health).
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# ── Working directory ─────────────────────────────────────────────────────────
WORKDIR /app

# ── Python dependencies ───────────────────────────────────────────────────────
# pip, setuptools and wheel are install-time tools the app never uses at runtime
# (it only runs alembic and uvicorn). The base image bundles versions with known
# CVEs, and pip itself vendors setuptools 70.3.0 (CVE-2025-47273, reported by
# Trivy from pip's bundled SBOM). Remove them once dependencies are installed:
# smaller attack surface and no package manager in the runtime image.
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y pip setuptools wheel

# ── Application code ──────────────────────────────────────────────────────────
# Copy backend source tree (includes backend/config/env_check.py → /app/config/).
COPY backend/ /app/

# ── Environment ───────────────────────────────────────────────────────────────
# PYTHONPATH=/app ensures `from config.env_check import check_env` resolves
# to /app/config/env_check.py when running from any sub-directory.
ENV PYTHONPATH=/app

# ── Entrypoint ────────────────────────────────────────────────────────────────
# Run Alembic migrations then start the server.
# The `&&` ensures a migration failure prevents the server from starting.
CMD alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000
