"""Tests for F-MOD-003: AI Metadata Generation and Editing.

Covers behavioral expectations from the feature spec:
  - POST /api/metadata/generate with unknown process_id → 404 ErrorResponse
  - POST /api/metadata/generate with valid done process_id → 202 {metadata_id, status: "generating"}
  - GET /api/metadata/{unknown_id} → 404 ErrorResponse
  - GET /api/metadata/{known_id} returns 200 with MetadataDraftResponse shape
  - Background task completes synchronously in TestClient: GET resolves to status=ready
  - Gemini key absent in app_settings → ai_generated=False, status=ready (no client error)
  - Multiple POST calls for same process_id → separate metadata_drafts rows
  - PUT /api/metadata/{unknown_id} → 404 ErrorResponse
  - PUT /api/metadata/{known_id} with partial body → only supplied fields updated
  - PUT returns full MetadataDraftResponse with HTTP 200
  - Gemini key is read from app_settings via encryption_service (not from env)

Naming convention: test_f_mod_003_<short_description> so that
``pytest -k f_mod_003`` selects exactly this feature's tests.
"""

from __future__ import annotations

import datetime
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as _Session

BACKEND_DIR = Path(__file__).resolve().parent.parent


# ── Module-level fixtures ─────────────────────────────────────────────────────


@pytest.fixture(scope="module", autouse=True)
def ensure_tables() -> None:
    """Create all ORM tables in the test database before any test in this module."""
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client backed by the FastAPI application.

    main.py calls check_env() at import time; env vars are set by conftest.py.
    """
    import main

    return TestClient(main.app)


# ── DB helpers ────────────────────────────────────────────────────────────────


def _create_ingest_job(status: str = "ready", file_path: str = "/tmp/fake.mp4") -> str:
    """Insert an IngestJob row directly into the test DB and return its id."""
    from db.models import IngestJob

    job_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        job = IngestJob(
            id=job_id,
            source_type="file",
            source_url=None,
            file_path=file_path,
            duration_s=30,
            status=status,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(job)
        session.commit()
    return job_id


def _create_process_job(
    ingest_id: str, status: str = "done", output_path: str | None = None
) -> str:
    """Insert a ProcessJob row into the test DB and return its id."""
    from db.models import ProcessJob

    job_id = str(uuid.uuid4())
    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        job = ProcessJob(
            id=job_id,
            ingest_id=ingest_id,
            trim_start=0,
            trim_end=None,
            output_path=output_path,
            status=status,
            created_at=datetime.datetime.now(datetime.UTC).replace(tzinfo=None),
        )
        session.add(job)
        session.commit()
    return job_id


def _count_metadata_drafts(process_id: str) -> int:
    """Return the number of metadata_drafts rows for a given process_id."""
    from db.models import MetadataDraft

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        return session.query(MetadataDraft).filter(MetadataDraft.process_id == process_id).count()


def _get_draft(metadata_id: str):  # type: ignore[return]
    """Return the MetadataDraft row for a given id, or None."""
    from db.models import MetadataDraft

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        return session.get(MetadataDraft, metadata_id)


def _save_gemini_key(plaintext: str) -> None:
    """Insert or update the gemini_api_key in app_settings (for key-present tests)."""
    import datetime as _dt

    from db.models import AppSettings
    from services import encryption_service

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        ciphertext = encryption_service.encrypt(plaintext)
        now = _dt.datetime.now(_dt.UTC).replace(tzinfo=None)
        row = session.get(AppSettings, "gemini_api_key")
        if row is None:
            row = AppSettings(
                key="gemini_api_key",
                value_encrypted=ciphertext,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
        else:
            row.value_encrypted = ciphertext
            row.updated_at = now
        session.commit()


def _clear_gemini_key() -> None:
    """Remove the gemini_api_key row from app_settings."""
    from db.models import AppSettings

    engine = create_engine(os.environ["DATABASE_URL"])
    with _Session(engine) as session:
        session.query(AppSettings).filter(AppSettings.key == "gemini_api_key").delete()
        session.commit()


# ── POST /api/metadata/generate ───────────────────────────────────────────────


class TestFMod003GenerateEndpoint:
    """POST /api/metadata/generate contract."""

    def test_f_mod_003_generate_unknown_process_id_returns_404(self, client: TestClient) -> None:
        """Unknown process_id returns HTTP 404."""
        response = client.post(
            "/api/metadata/generate",
            json={"process_id": str(uuid.uuid4())},
        )
        assert response.status_code == 404

    def test_f_mod_003_generate_unknown_process_id_error_response_shape(
        self, client: TestClient
    ) -> None:
        """404 body follows ErrorResponse shape {error, message}."""
        response = client.post(
            "/api/metadata/generate",
            json={"process_id": str(uuid.uuid4())},
        )
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_003_generate_valid_process_id_returns_202(self, client: TestClient) -> None:
        """Valid process_id for a done process job returns HTTP 202."""
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        response = client.post(
            "/api/metadata/generate",
            json={"process_id": process_id},
        )
        assert response.status_code == 202

    def test_f_mod_003_generate_returns_metadata_id(self, client: TestClient) -> None:
        """202 response contains a non-empty metadata_id."""
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        response = client.post(
            "/api/metadata/generate",
            json={"process_id": process_id},
        )
        data = response.json()
        assert "metadata_id" in data
        assert len(data["metadata_id"]) > 0

    def test_f_mod_003_generate_returns_generating_status(self, client: TestClient) -> None:
        """202 response body has status: 'generating' (captured before background task)."""
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        response = client.post(
            "/api/metadata/generate",
            json={"process_id": process_id},
        )
        # The response body is set before the background task runs
        assert response.json()["status"] == "generating"

    def test_f_mod_003_generate_with_niche_hint_returns_202(self, client: TestClient) -> None:
        """POST with optional niche_hint still returns 202."""
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        response = client.post(
            "/api/metadata/generate",
            json={"process_id": process_id, "niche_hint": "fitness"},
        )
        assert response.status_code == 202


# ── Background task / fallback behaviour ─────────────────────────────────────


class TestFMod003BackgroundGeneration:
    """Background generation task and Gemini fallback contract."""

    def test_f_mod_003_gemini_key_absent_status_resolves_to_ready(self, client: TestClient) -> None:
        """When Gemini key is absent, GET resolves to status=ready (no client error)."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        # TestClient runs background tasks synchronously before returning
        get = client.get(f"/api/metadata/{metadata_id}")
        assert get.status_code == 200
        assert get.json()["status"] == "ready"

    def test_f_mod_003_gemini_key_absent_ai_generated_false(self, client: TestClient) -> None:
        """When Gemini key is absent, ai_generated is False in the resolved draft."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        get = client.get(f"/api/metadata/{metadata_id}")
        assert get.json()["ai_generated"] is False

    def test_f_mod_003_gemini_key_absent_text_fields_empty(self, client: TestClient) -> None:
        """When Gemini key is absent, all text fields are null in the resolved draft."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        get = client.get(f"/api/metadata/{metadata_id}")
        data = get.json()
        for field in ("niche", "title", "description", "hashtags", "keywords", "category"):
            assert data[field] is None, f"Expected {field} to be null, got: {data[field]}"

    def test_f_mod_003_gemini_key_read_from_app_settings_not_env(self) -> None:
        """Gemini key is obtained from app_settings via encryption_service, not from env.

        If GEMINI_API_KEY env var is set, it should have no effect on the service.
        The service reads exclusively from app_settings table.
        """
        # Verify GEMINI_API_KEY is not in env (the service must not use it)
        assert "GEMINI_API_KEY" not in os.environ, (
            "GEMINI_API_KEY env var must not be set — gemini_service reads from app_settings only"
        )

        # If app_settings has no gemini_api_key, generate_metadata returns None
        _clear_gemini_key()
        from services.gemini_service import generate_metadata

        result = generate_metadata(output_path=None, niche_hint=None)
        assert result is None

    def test_f_mod_003_multiple_generates_create_separate_rows(self, client: TestClient) -> None:
        """Multiple POST calls for the same process_id create separate metadata_drafts rows."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post1 = client.post("/api/metadata/generate", json={"process_id": process_id})
        post2 = client.post("/api/metadata/generate", json={"process_id": process_id})

        assert post1.status_code == 202
        assert post2.status_code == 202

        id1 = post1.json()["metadata_id"]
        id2 = post2.json()["metadata_id"]
        assert id1 != id2  # distinct rows

        count = _count_metadata_drafts(process_id)
        assert count >= 2  # at least two rows for this process_id


# ── GET /api/metadata/{metadata_id} ──────────────────────────────────────────


class TestFMod003GetMetadata:
    """GET /api/metadata/{metadata_id} contract."""

    def test_f_mod_003_get_unknown_id_returns_404(self, client: TestClient) -> None:
        """Unknown metadata_id returns HTTP 404."""
        response = client.get(f"/api/metadata/{uuid.uuid4()}")
        assert response.status_code == 404

    def test_f_mod_003_get_unknown_id_error_response_shape(self, client: TestClient) -> None:
        """404 body follows ErrorResponse shape {error, message}."""
        response = client.get(f"/api/metadata/{uuid.uuid4()}")
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_003_get_known_id_returns_200(self, client: TestClient) -> None:
        """Known metadata_id returns HTTP 200."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        response = client.get(f"/api/metadata/{metadata_id}")
        assert response.status_code == 200

    def test_f_mod_003_get_response_contains_required_fields(self, client: TestClient) -> None:
        """GET response has all MetadataDraftResponse fields."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        data = client.get(f"/api/metadata/{metadata_id}").json()
        for field in ("id", "process_id", "status", "ai_generated"):
            assert field in data, f"Missing required field: {field}"

    def test_f_mod_003_get_returns_correct_process_id(self, client: TestClient) -> None:
        """GET response process_id matches the one used for generation."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        data = client.get(f"/api/metadata/{metadata_id}").json()
        assert data["process_id"] == process_id


# ── PUT /api/metadata/{metadata_id} ──────────────────────────────────────────


class TestFMod003UpdateMetadata:
    """PUT /api/metadata/{metadata_id} contract."""

    def test_f_mod_003_put_unknown_id_returns_404(self, client: TestClient) -> None:
        """Unknown metadata_id returns HTTP 404."""
        response = client.put(
            f"/api/metadata/{uuid.uuid4()}",
            json={"title": "New Title"},
        )
        assert response.status_code == 404

    def test_f_mod_003_put_unknown_id_error_response_shape(self, client: TestClient) -> None:
        """404 body follows ErrorResponse shape {error, message}."""
        response = client.put(
            f"/api/metadata/{uuid.uuid4()}",
            json={"title": "New Title"},
        )
        data = response.json()
        assert "error" in data
        assert "message" in data

    def test_f_mod_003_put_known_id_returns_200(self, client: TestClient) -> None:
        """PUT with a valid metadata_id returns HTTP 200."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        response = client.put(
            f"/api/metadata/{metadata_id}",
            json={"title": "My Updated Title"},
        )
        assert response.status_code == 200

    def test_f_mod_003_put_updates_supplied_fields(self, client: TestClient) -> None:
        """PUT updates only the supplied fields; others remain unchanged."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        client.put(f"/api/metadata/{metadata_id}", json={"niche": "technology"})
        data = client.get(f"/api/metadata/{metadata_id}").json()

        # niche was updated
        assert data["niche"] == "technology"
        # title was not in the PUT body — remains as it was (None for a fallback draft)
        assert data["title"] is None

    def test_f_mod_003_put_updates_all_text_fields(self, client: TestClient) -> None:
        """PUT with all text fields supplied updates all of them."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        update_body = {
            "niche": "cooking",
            "title": "5 Minute Pasta",
            "description": "Quick pasta recipe for busy days.",
            "hashtags": "pasta,cooking,quickrecipe",
            "keywords": "pasta recipe,quick dinner,easy cooking",
            "category": "Education",
        }
        response = client.put(f"/api/metadata/{metadata_id}", json=update_body)
        assert response.status_code == 200

        data = response.json()
        # Each supplied value matches exactly what was sent
        assert data["niche"] == "cooking"
        assert data["title"] == "5 Minute Pasta"
        assert data["description"] == "Quick pasta recipe for busy days."
        assert data["hashtags"] == "pasta,cooking,quickrecipe"
        assert data["keywords"] == "pasta recipe,quick dinner,easy cooking"
        assert data["category"] == "Education"

    def test_f_mod_003_put_returns_full_response(self, client: TestClient) -> None:
        """PUT response is a full MetadataDraftResponse including id, process_id, status."""
        _clear_gemini_key()
        ingest_id = _create_ingest_job()
        process_id = _create_process_job(ingest_id)

        post = client.post("/api/metadata/generate", json={"process_id": process_id})
        metadata_id = post.json()["metadata_id"]

        response = client.put(
            f"/api/metadata/{metadata_id}",
            json={"title": "My Title"},
        )
        data = response.json()

        # Full response shape
        for field in ("id", "process_id", "status", "ai_generated"):
            assert field in data, f"Missing field in PUT response: {field}"

        # The id matches what was used in the URL
        assert data["id"] == metadata_id
        assert data["process_id"] == process_id


# ── Gemini model selection (pure function, no network) ────────────────────────


class TestFMod003GeminiModelRanking:
    """rank_models() picks the newest stable Flash model from the API's model list."""

    def test_f_mod_003_rank_models_prefers_newest_stable_flash(self) -> None:
        """Highest-version stable flash model comes first; numeric, not lexical, order."""
        from services.gemini_service import rank_models

        ranked = rank_models(
            ["models/gemini-2.5-flash", "models/gemini-10.1-flash", "models/gemini-3.5-flash"]
        )
        assert ranked == ["gemini-10.1-flash", "gemini-3.5-flash", "gemini-2.5-flash"]

    def test_f_mod_003_rank_models_ignores_non_stable_and_non_flash(self) -> None:
        """Preview, image, tts, pro and embedding models are never selected."""
        from services.gemini_service import rank_models

        ranked = rank_models(
            [
                "models/gemini-3.5-flash-preview-05-20",
                "models/gemini-3.5-flash-image",
                "models/gemini-2.5-flash-preview-tts",
                "models/gemini-2.5-pro",
                "models/text-embedding-004",
                "models/gemini-2.5-flash",
            ]
        )
        assert ranked == ["gemini-2.5-flash"]

    def test_f_mod_003_rank_models_alias_and_lite_come_after_stable_flash(self) -> None:
        """Order: stable flash, then gemini-flash-latest alias, then flash-lite."""
        from services.gemini_service import rank_models

        ranked = rank_models(
            [
                "gemini-3.5-flash-lite",
                "gemini-flash-latest",
                "gemini-2.5-flash",
                "gemini-2.5-flash-lite",
            ]
        )
        assert ranked == [
            "gemini-2.5-flash",
            "gemini-flash-latest",
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash-lite",
        ]

    def test_f_mod_003_rank_models_empty_when_nothing_usable(self) -> None:
        """No matching models yields an empty list (caller falls back to an empty draft)."""
        from services.gemini_service import rank_models

        assert rank_models(["models/gemini-2.5-pro", "models/embedding-001"]) == []
        assert rank_models([]) == []

    def test_f_mod_003_gemini_model_env_override_is_used_verbatim(self) -> None:
        """GEMINI_MODEL bypasses discovery entirely (no API call needed)."""
        import os

        from services.gemini_service import _candidate_models

        os.environ["GEMINI_MODEL"] = "models/my-custom-model"
        try:
            assert _candidate_models(genai=object()) == ["my-custom-model"]
        finally:
            del os.environ["GEMINI_MODEL"]
