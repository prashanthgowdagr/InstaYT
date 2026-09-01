"""Pytest configuration for InstaYT backend tests.

Sets up sys.path so that both backend modules and the project-root
``config`` package are importable, then seeds the minimum required
environment variables BEFORE any module-level code runs (critical because
main.py calls check_env() at import time).
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# ── Path setup ────────────────────────────────────────────────────────────────
# Backend root (backend/) — makes `config`, `services`, `db`, etc. importable.
BACKEND_DIR = Path(__file__).resolve().parent.parent
# Project root — makes root-level `config.env_check` importable (test assertions).
PROJECT_ROOT = BACKEND_DIR.parent

# Insert backend first so `config.env_check` resolves to backend/config/env_check.py.
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(1, str(PROJECT_ROOT))

# ── Test database ─────────────────────────────────────────────────────────────
# Create a shared temp DB file for the test session; env.py will read it.
_db_fd, _db_path = tempfile.mkstemp(suffix=".db", prefix="instayt_test_")
os.close(_db_fd)

# ── Environment seed ──────────────────────────────────────────────────────────
# DATABASE_URL is force-set to an isolated temp file — tests must be isolated
# and must not write into the source tree.  All other vars use setdefault so
# a developer who sets them externally (e.g. for integration work) keeps
# their values.
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
os.environ.setdefault("OAUTH_TOKEN_FILE", str(PROJECT_ROOT / ".oauth_test_token.json"))
os.environ.setdefault("FRONTEND_URL", "http://localhost:5173")
os.environ.setdefault("ENCRYPTION_KEY_SALT", "test-salt-value-for-f-mod-000")
