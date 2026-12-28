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
# setuptools/wheel are build-time tools the app never imports at runtime, and
# the base image bundles versions with known CVEs (flagged by Trivy, including
# copies vendored inside them). Remove them once dependencies are installed;
# pip is kept and upgraded.
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y setuptools wheel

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
