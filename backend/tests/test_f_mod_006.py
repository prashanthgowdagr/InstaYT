"""Tests for F-MOD-006: Settings Page and Gemini API Key Storage.

Covers behavioral expectations from the feature spec:
  - GET /api/settings with no key saved → 200 {"gemini_key_set": false}
  - GET /api/settings after key saved → 200 {"gemini_key_set": true, "gemini_key_masked": "...XXXX"}
  - gemini_key_masked format is "...XXXX" where XXXX is the last 4 chars of plaintext
  - Raw ciphertext is never returned
  - PUT /api/settings/gemini-key with valid AIzaSy key → 200 SettingsResponse
  - PUT /api/settings/gemini-key accepts any Google key format (AIzaSy…, AQ.…)
  - PUT /api/settings/gemini-key rejects malformed keys (empty, spaces, too short/long) → 422
  - Invalid key does not write to app_settings
  - Saving a key twice UPSERTs (no duplicate rows)
  - Updating key updates masked suffix in GET response

Naming convention: test_f_mod_006_<short_description> so that
``pytest -k f_mod_006`` selects exactly this feature's tests.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as _Session

BACKEND_DIR = Path(__file__).resolve().parent.parent


# ── Helpers ───────────────────────────────────────────────────────────────────


def _clear_gemini_key() -> None:
    """Remove the gemini_api_key row from app_settings (test isolation)."""
    from db.models import AppSettings

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as db:
        db.query(AppSettings).filter(AppSettings.key == "gemini_api_key").delete()
        db.commit()


def _count_gemini_rows() -> int:
    """Return the number of app_settings rows with key='gemini_api_key'."""
    from db.models import AppSettings

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as db:
        return db.query(AppSettings).filter(AppSettings.key == "gemini_api_key").count()


def _get_gemini_row():  # type: ignore[return]
    """Return the AppSettings row for gemini_api_key, or None."""
    from db.models import AppSettings

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as db:
        return db.query(AppSettings).filter(AppSettings.key == "gemini_api_key").first()


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module", autouse=True)
def ensure_tables() -> None:
    """Create all ORM tables in the test database before any test in this module."""
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client for the FastAPI application.

    main.py calls check_env() at import time; env vars are set by conftest.py.
    """
    import main

    return TestClient(main.app)


# ── GET /api/settings ─────────────────────────────────────────────────────────


class TestFMod006GetSettings:
    """GET /api/settings contract."""

    def test_f_mod_006_get_no_key_returns_200(self, client: TestClient) -> None:
        """GET /api/settings with no key saved returns HTTP 200."""
        _clear_gemini_key()
        response = client.get("/api/settings")
        assert response.status_code == 200

    def test_f_mod_006_get_no_key_gemini_key_set_false(self, client: TestClient) -> None:
        """GET /api/settings with no key saved: gemini_key_set is false."""
        _clear_gemini_key()
        response = client.get("/api/settings")
        data = response.json()
        assert data["gemini_key_set"] is False

    def test_f_mod_006_get_no_key_no_masked_field(self, client: TestClient) -> None:
        """GET /api/settings with no key: gemini_key_masked is absent from response."""
        _clear_gemini_key()
        response = client.get("/api/settings")
        data = response.json()
        assert "gemini_key_masked" not in data

    def test_f_mod_006_get_with_key_gemini_key_set_true(self, client: TestClient) -> None:
        """GET /api/settings after a key is saved: gemini_key_set is true."""
        _clear_gemini_key()
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyGetTest0001"})
        response = client.get("/api/settings")
        data = response.json()
        assert data["gemini_key_set"] is True

    def test_f_mod_006_get_with_key_masked_format(self, client: TestClient) -> None:
        """gemini_key_masked is '...XXXX' where XXXX is the last 4 chars of the plaintext."""
        _clear_gemini_key()
        # Use a key whose last 4 chars are known: "AIzaSyTestKey5678" → "5678"
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyTestKey5678"})
        response = client.get("/api/settings")
        data = response.json()
        # The masked value must be exactly "...5678"
        assert data["gemini_key_masked"] == "...5678"

    def test_f_mod_006_get_no_raw_ciphertext_in_response(self, client: TestClient) -> None:
        """The response never exposes value_encrypted or ciphertext fields."""
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyNoCipherXX"})
        response = client.get("/api/settings")
        data = response.json()
        assert "value_encrypted" not in data
        assert "ciphertext" not in data


# ── PUT /api/settings/gemini-key ──────────────────────────────────────────────


class TestFMod006PutGeminiKey:
    """PUT /api/settings/gemini-key contract."""

    def test_f_mod_006_put_valid_key_returns_200(self, client: TestClient) -> None:
        """PUT with a valid AIzaSy key returns HTTP 200."""
        response = client.put("/api/settings/gemini-key", json={"key": "AIzaSyValid00001"})
        assert response.status_code == 200

    def test_f_mod_006_put_valid_key_returns_gemini_key_set_true(self, client: TestClient) -> None:
        """PUT success response has gemini_key_set: true."""
        response = client.put("/api/settings/gemini-key", json={"key": "AIzaSyValid00002"})
        data = response.json()
        assert data["gemini_key_set"] is True

    def test_f_mod_006_put_valid_key_returns_correct_masked_suffix(
        self, client: TestClient
    ) -> None:
        """PUT response gemini_key_masked matches the last 4 chars of the submitted key."""
        # Key ends in "0002" — masked should be "...0002"
        response = client.put("/api/settings/gemini-key", json={"key": "AIzaSyValid00002"})
        data = response.json()
        assert data["gemini_key_masked"] == "...0002"

    def test_f_mod_006_put_accepts_new_aq_format_key(self, client: TestClient) -> None:
        """Keys in Google's newer 'AQ.' format are accepted (no prefix enforced)."""
        response = client.put(
            "/api/settings/gemini-key", json={"key": "AQ.Ab8RN6Jexample-key_0000WXYZ"}
        )
        assert response.status_code == 200
        assert response.json()["gemini_key_masked"] == "...WXYZ"

    def test_f_mod_006_put_trims_surrounding_whitespace(self, client: TestClient) -> None:
        """A pasted key with trailing newline/spaces is trimmed before storing."""
        response = client.put("/api/settings/gemini-key", json={"key": "  AQ.TrimMe00001234\n"})
        assert response.status_code == 200
        assert response.json()["gemini_key_masked"] == "...1234"

    def test_f_mod_006_put_malformed_key_returns_422(self, client: TestClient) -> None:
        """Empty, whitespace-only, too short, or space-containing keys return HTTP 422."""
        for bad in ("", "   ", "short", "has a space inside 1234567890"):
            response = client.put("/api/settings/gemini-key", json={"key": bad})
            assert response.status_code == 422, f"{bad!r} should be rejected"
            data = response.json()
            assert data["error"] == "INVALID_GEMINI_KEY"
            assert "message" in data

    def test_f_mod_006_put_overlong_key_returns_422(self, client: TestClient) -> None:
        """A key longer than 512 characters is rejected."""
        response = client.put("/api/settings/gemini-key", json={"key": "A" * 513})
        assert response.status_code == 422

    def test_f_mod_006_put_invalid_key_no_write_to_db(self, client: TestClient) -> None:
        """A rejected key does not write to app_settings (no row created)."""
        _clear_gemini_key()
        client.put("/api/settings/gemini-key", json={"key": "has a space inside 1234567890"})
        assert _count_gemini_rows() == 0

    def test_f_mod_006_put_upserts_no_duplicate_rows(self, client: TestClient) -> None:
        """Saving a key twice results in exactly one row in app_settings."""
        _clear_gemini_key()
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyFirstKey01"})
        client.put("/api/settings/gemini-key", json={"key": "AIzaSySecondKey0"})
        assert _count_gemini_rows() == 1

    def test_f_mod_006_put_update_new_key_reflects_in_response(self, client: TestClient) -> None:
        """Updating with a new key: PUT response masked suffix reflects the new key."""
        _clear_gemini_key()
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyFirstKey01"})
        response = client.put("/api/settings/gemini-key", json={"key": "AIzaSyNewKey9999"})
        data = response.json()
        assert data["gemini_key_masked"] == "...9999"

    def test_f_mod_006_put_update_new_key_reflects_in_get(self, client: TestClient) -> None:
        """After updating with a new key, GET /api/settings shows the new masked suffix."""
        _clear_gemini_key()
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyFirstKey01"})
        client.put("/api/settings/gemini-key", json={"key": "AIzaSyNewKey8888"})
        get_resp = client.get("/api/settings")
        data = get_resp.json()
        assert data["gemini_key_masked"] == "...8888"
