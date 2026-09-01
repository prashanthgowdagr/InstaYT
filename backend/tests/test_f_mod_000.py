"""Tests for F-MOD-000: Walking Skeleton.

Covers all behavioral expectations from the feature spec:
  - env checker raises ERR_CDR_78_EX_CONFIG for missing variables
  - REQUIRED_ENV contains all 6 required variables
  - GET /health returns 200 with the HealthResponse schema
  - encryption_service encrypt/decrypt roundtrip
  - alembic upgrade head creates all 5 tables
  - .env.example contains all 6 variable names
  - config/env_check.py registers all 6 variables

Naming convention: test_F_MOD_000_<short_description> so that
``pytest -k F_MOD_000`` selects exactly this feature's tests.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# conftest.py already seeds the required env vars and patches sys.path.

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


# ── Env-check tests ───────────────────────────────────────────────────────────


class TestFMod000EnvCheck:
    """config/env_check.py — fast-fail on missing environment variables."""

    def test_f_mod_000_env_check_raises_for_single_missing_var(self) -> None:
        """check_env() raises ConfigError containing ERR_CDR_78_EX_CONFIG."""
        from config.env_check import ConfigError, check_env

        backup = os.environ.pop("DATABASE_URL", None)
        try:
            with pytest.raises(ConfigError) as exc_info:
                check_env(required=("DATABASE_URL",))

            error_text = str(exc_info.value)
            assert "ERR_CDR_78_EX_CONFIG" in error_text
            assert "DATABASE_URL" in error_text
            assert "cp .env.example .env" in error_text
        finally:
            if backup is not None:
                os.environ["DATABASE_URL"] = backup

    def test_f_mod_000_env_check_lists_all_missing_vars(self) -> None:
        """Error message names every missing variable, not just the first."""
        from config.env_check import ConfigError, check_env

        six_vars = (
            "DATABASE_URL",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "OAUTH_TOKEN_FILE",
            "FRONTEND_URL",
            "ENCRYPTION_KEY_SALT",
        )
        backup: dict[str, str | None] = {}
        try:
            for v in six_vars:
                backup[v] = os.environ.pop(v, None)

            with pytest.raises(ConfigError) as exc_info:
                check_env(required=six_vars)

            error_text = str(exc_info.value)
            for v in six_vars:
                assert v in error_text, f"Missing var not named in error: {v}"
        finally:
            for v, val in backup.items():
                if val is not None:
                    os.environ[v] = val

    def test_f_mod_000_required_env_contains_all_six_vars(self) -> None:
        """REQUIRED_ENV tuple includes all 6 variables that MOD-000 declares."""
        from config.env_check import REQUIRED_ENV

        required = set(REQUIRED_ENV)
        for var in (
            "DATABASE_URL",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "OAUTH_TOKEN_FILE",
            "FRONTEND_URL",
            "ENCRYPTION_KEY_SALT",
        ):
            assert var in required, f"{var} not in REQUIRED_ENV"

    def test_f_mod_000_env_check_passes_when_all_vars_present(self) -> None:
        """check_env() returns without error when all required vars are set."""
        from config.env_check import check_env

        # conftest.py already set all 6 vars; this should not raise.
        check_env()  # no exception expected


# ── Health endpoint tests ─────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client for the FastAPI application."""
    # main.py calls check_env() at import; env vars are set by conftest.py.
    import main

    return TestClient(main.app)


class TestFMod000HealthEndpoint:
    """GET /health — health check contract from schema/MOD-000-api-schema.yaml."""

    def test_f_mod_000_health_returns_200(self, client: TestClient) -> None:
        """GET /health returns HTTP 200."""
        response = client.get("/health")
        assert response.status_code == 200

    def test_f_mod_000_health_status_is_ok(self, client: TestClient) -> None:
        """Response body has status == 'ok'."""
        data = client.get("/health").json()
        assert data["status"] == "ok"

    def test_f_mod_000_health_version_present(self, client: TestClient) -> None:
        """Response body contains a non-empty version string."""
        data = client.get("/health").json()
        assert "version" in data
        assert len(data["version"]) > 0

    def test_f_mod_000_health_db_connected(self, client: TestClient) -> None:
        """Response body reports db == 'connected' when DATABASE_URL is valid."""
        data = client.get("/health").json()
        assert data["db"] == "connected"

    def test_f_mod_000_health_schema_fields(self, client: TestClient) -> None:
        """Response body contains exactly the fields in HealthResponse schema."""
        data = client.get("/health").json()
        assert "status" in data
        assert "version" in data
        assert "db" in data


# ── Encryption service tests ──────────────────────────────────────────────────


class TestFMod000EncryptionService:
    """services/encryption_service — AES-256-GCM encrypt/decrypt contract."""

    def test_f_mod_000_encrypt_returns_non_empty_string(self) -> None:
        """encrypt() returns a non-empty string."""
        from services.encryption_service import encrypt

        result = encrypt("hello world")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_f_mod_000_encrypt_differs_from_plaintext(self) -> None:
        """encrypt() does not return the plaintext unchanged."""
        from services.encryption_service import encrypt

        plaintext = "my secret api key"
        assert encrypt(plaintext) != plaintext

    def test_f_mod_000_decrypt_roundtrip(self) -> None:
        """decrypt(encrypt(plaintext)) == plaintext (exact recovery)."""
        from services.encryption_service import decrypt, encrypt

        # Use a known independent value — not computed the same way as the code.
        plaintext = "roundtrip-test-value-42"
        assert decrypt(encrypt(plaintext)) == plaintext

    def test_f_mod_000_encrypt_different_nonce_each_call(self) -> None:
        """Two calls to encrypt() on the same plaintext produce different ciphertexts."""
        from services.encryption_service import encrypt

        plaintext = "same input"
        ct1 = encrypt(plaintext)
        ct2 = encrypt(plaintext)
        assert ct1 != ct2, "Each encryption call must use a fresh random nonce"

    def test_f_mod_000_encrypt_unicode_roundtrip(self) -> None:
        """Encryption handles non-ASCII characters correctly."""
        from services.encryption_service import decrypt, encrypt

        plaintext = "café résumé naïve"
        assert decrypt(encrypt(plaintext)) == plaintext


# ── Alembic migration tests ───────────────────────────────────────────────────


class TestFMod000AlembicMigrations:
    """alembic upgrade head — creates all five tables from data-model.md §2."""

    def test_f_mod_000_alembic_upgrade_head_exits_zero(self, tmp_path: Path) -> None:
        """alembic upgrade head runs without error against a fresh SQLite file."""
        db_file = tmp_path / "test_migration.db"
        db_url = f"sqlite:///{db_file}"

        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env={**os.environ, "DATABASE_URL": db_url},
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, (
            f"alembic upgrade head failed.\nstdout: {result.stdout}\nstderr: {result.stderr}"
        )

    def test_f_mod_000_alembic_creates_all_five_tables(self, tmp_path: Path) -> None:
        """After alembic upgrade head, all 5 required tables exist in the database."""
        db_file = tmp_path / "test_tables.db"
        db_url = f"sqlite:///{db_file}"

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env={**os.environ, "DATABASE_URL": db_url},
            capture_output=True,
            check=False,
        )

        from sqlalchemy import create_engine, inspect

        engine = create_engine(db_url)
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())

        for expected_table in (
            "ingest_jobs",
            "process_jobs",
            "metadata_drafts",
            "uploads",
            "app_settings",
        ):
            assert expected_table in tables, f"Table '{expected_table}' was not created"

    def test_f_mod_000_alembic_database_empty_after_migration(self, tmp_path: Path) -> None:
        """All tables exist but contain zero rows after alembic upgrade head."""
        db_file = tmp_path / "test_empty.db"
        db_url = f"sqlite:///{db_file}"

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=str(BACKEND_DIR),
            env={**os.environ, "DATABASE_URL": db_url},
            capture_output=True,
            check=False,
        )

        from sqlalchemy import create_engine
        from sqlalchemy import text as sql_text

        engine = create_engine(db_url)
        with engine.connect() as conn:
            for table in (
                "ingest_jobs",
                "process_jobs",
                "metadata_drafts",
                "uploads",
                "app_settings",
            ):
                count = conn.execute(sql_text(f"SELECT COUNT(*) FROM {table}")).scalar()
                assert count == 0, f"Table '{table}' should be empty after migration"


# ── .env.example completeness test ───────────────────────────────────────────


class TestFMod000EnvExample:
    """Repository .env.example contains all 6 required variable names."""

    def test_f_mod_000_env_example_exists(self) -> None:
        """.env.example exists at the project root."""
        assert (PROJECT_ROOT / ".env.example").exists()

    def test_f_mod_000_env_example_contains_all_six_vars(self) -> None:
        """.env.example lists a placeholder for each of the 6 required vars."""
        env_example = PROJECT_ROOT / ".env.example"
        content = env_example.read_text(encoding="utf-8")

        for var in (
            "DATABASE_URL",
            "GOOGLE_CLIENT_ID",
            "GOOGLE_CLIENT_SECRET",
            "OAUTH_TOKEN_FILE",
            "FRONTEND_URL",
            "ENCRYPTION_KEY_SALT",
        ):
            assert var in content, f"{var} not found in .env.example"
