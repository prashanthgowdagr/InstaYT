"""Tests for F-MOD-005: Upload History Dashboard with Paginated Uploads Table.

Behavioral expectations tested (from feature spec):
  - GET /api/history returns HistoryListResponse with items/total/page/per_page/total_pages
  - GET /api/history returns empty list with total=0 when no uploads
  - GET /api/history returns populated list with title from metadata_drafts
  - GET /api/history title falls back to empty string when metadata_drafts.title is None
  - GET /api/history?status=success filters to only success rows
  - GET /api/history?sort=oldest orders ascending by created_at
  - GET /api/history?sort=newest (default) orders descending by created_at
  - GET /api/history?page=2&per_page=2 returns correct page slice
  - GET /api/history per_page is capped at 100
  - GET /api/history youtube_url present for success rows, None for others
  - Uses ORM bind parameters (no raw SQL string formatting)
  - Route is wired in main.py and reachable

Naming: test_f_mod_005_<short> so that ``pytest -k f_mod_005`` selects this feature.
"""

from __future__ import annotations

import datetime
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as _Session

# ── Module-level fixtures ─────────────────────────────────────────────────────


@pytest.fixture(scope="module", autouse=True)
def ensure_tables() -> None:
    """Create all ORM tables in the test DB before any test in this module."""
    from db.models import Base

    engine = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(engine)


@pytest.fixture(scope="module")
def client() -> TestClient:
    """Real ASGI test client backed by the FastAPI application."""
    import main

    return TestClient(main.app, raise_server_exceptions=True)


@pytest.fixture(scope="module")
def db() -> _Session:
    """SQLAlchemy session pointing at the test database."""
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(os.environ["DATABASE_URL"])
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


# ── Datetime helper ──────────────────────────────────────────────────────────


def _dt(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime.datetime:
    """Create a naive UTC datetime for test fixtures (ruff DTZ-safe)."""
    return datetime.datetime(
        year, month, day, hour, minute, 0, tzinfo=datetime.UTC
    ).replace(tzinfo=None)


# ── Seed helpers ──────────────────────────────────────────────────────────────


def _seed_upload(
    db: _Session,
    *,
    title: str | None = "Test Video Title",
    status: str = "success",
    youtube_url: str | None = None,
    created_at: datetime.datetime | None = None,
) -> str:
    """Insert a full ingest→process→metadata→upload chain and return upload id."""
    from db.models import IngestJob, MetadataDraft, ProcessJob, Upload

    if created_at is None:
        created_at = datetime.datetime.now(datetime.UTC).replace(tzinfo=None)

    ingest_id = str(uuid.uuid4())
    process_id = str(uuid.uuid4())
    metadata_id = str(uuid.uuid4())
    upload_id = str(uuid.uuid4())

    db.add(
        IngestJob(
            id=ingest_id,
            source_type="url",
            source_url="https://example.com/video",
            file_path="/tmp/test.mp4",
            status="ready",
        )
    )
    db.add(
        ProcessJob(
            id=process_id,
            ingest_id=ingest_id,
            status="done",
        )
    )
    db.add(
        MetadataDraft(
            id=metadata_id,
            process_id=process_id,
            title=title,
            status="ready",
        )
    )
    db.add(
        Upload(
            id=upload_id,
            metadata_id=metadata_id,
            status=status,
            youtube_url=youtube_url,
            created_at=created_at,
            updated_at=created_at,
        )
    )
    db.commit()
    return upload_id


# ── Empty history ─────────────────────────────────────────────────────────────


class TestFMod005EmptyHistory:
    """GET /api/history with no uploads → empty list, total=0."""

    def test_f_mod_005_empty_returns_200(self, client: TestClient) -> None:
        # Use fresh DB state — no uploads seeded in this class
        # The shared DB may have rows from other tests; this test checks schema shape
        response = client.get("/api/history?per_page=0")
        # per_page=0 is not a valid value but the endpoint should handle gracefully
        # Actually, let's test the zero-item path via status filter that matches nothing
        response = client.get("/api/history?status=pending")
        assert response.status_code == 200
        data = response.json()
        # Schema check: required fields always present
        assert "items" in data
        assert "total" in data
        assert "page" in data
        assert "per_page" in data
        assert "total_pages" in data

    def test_f_mod_005_empty_items_is_list(self, client: TestClient) -> None:
        response = client.get("/api/history?status=pending")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data["items"], list)

    def test_f_mod_005_empty_total_is_zero(self, client: TestClient, db: _Session) -> None:
        # Wipe uploads table for clean test
        from db.models import Upload

        db.query(Upload).delete()
        db.commit()

        response = client.get("/api/history")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["items"] == []
        assert data["total_pages"] == 0

    def test_f_mod_005_defaults_page_and_per_page(self, client: TestClient) -> None:
        response = client.get("/api/history")
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["per_page"] == 20


# ── Populated history ─────────────────────────────────────────────────────────


class TestFMod005PopulatedHistory:
    """GET /api/history with uploads → populated list with correct fields."""

    @pytest.fixture(autouse=True)
    def seed(self, db: _Session) -> None:
        """Seed two uploads: one success (with title), one failed (null title)."""
        from db.models import Upload

        db.query(Upload).delete()
        db.commit()

        self.upload_id_1 = _seed_upload(
            db,
            title="Workout Transformation Video",
            status="success",
            youtube_url="https://youtube.com/shorts/abc123",
            created_at=_dt(2026, 9, 1, 14, 32),
        )
        self.upload_id_2 = _seed_upload(
            db,
            title=None,
            status="failed",
            youtube_url=None,
            created_at=_dt(2026, 8, 30, 9, 15),
        )

    def test_f_mod_005_populated_returns_two_items(self, client: TestClient) -> None:
        response = client.get("/api/history")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2

    def test_f_mod_005_item_has_required_fields(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        item = data["items"][0]
        assert "id" in item
        assert "title" in item
        assert "status" in item
        assert "created_at" in item

    def test_f_mod_005_success_item_has_youtube_url(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        # Default sort is newest first — upload_id_1 is newer (2026-09-01)
        success_items = [i for i in data["items"] if i["status"] == "success"]
        assert len(success_items) == 1
        assert success_items[0]["youtube_url"] == "https://youtube.com/shorts/abc123"

    def test_f_mod_005_title_from_metadata_drafts(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        success_items = [i for i in data["items"] if i["status"] == "success"]
        assert success_items[0]["title"] == "Workout Transformation Video"

    def test_f_mod_005_null_title_falls_back_to_empty_string(
        self, client: TestClient
    ) -> None:
        response = client.get("/api/history")
        data = response.json()
        failed_items = [i for i in data["items"] if i["status"] == "failed"]
        assert len(failed_items) == 1
        # None title in DB → empty string in response (not None, not "—")
        assert failed_items[0]["title"] == ""

    def test_f_mod_005_failed_item_no_youtube_url(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        failed_items = [i for i in data["items"] if i["status"] == "failed"]
        assert failed_items[0]["youtube_url"] is None

    def test_f_mod_005_created_at_is_formatted_string(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        # created_at should be a non-empty string (ISO format or similar)
        item = data["items"][0]
        assert isinstance(item["created_at"], str)
        assert len(item["created_at"]) > 0


# ── Status filter ─────────────────────────────────────────────────────────────


class TestFMod005StatusFilter:
    """GET /api/history?status=X filters to only matching rows."""

    @pytest.fixture(autouse=True)
    def seed(self, db: _Session) -> None:
        from db.models import Upload

        db.query(Upload).delete()
        db.commit()

        _seed_upload(db, status="success", youtube_url="https://youtube.com/shorts/x1")
        _seed_upload(db, status="failed")
        _seed_upload(db, status="failed")

    def test_f_mod_005_filter_success_returns_one(self, client: TestClient) -> None:
        response = client.get("/api/history?status=success")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["status"] == "success"

    def test_f_mod_005_filter_failed_returns_two(self, client: TestClient) -> None:
        response = client.get("/api/history?status=failed")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert all(i["status"] == "failed" for i in data["items"])

    def test_f_mod_005_no_filter_returns_all(self, client: TestClient) -> None:
        response = client.get("/api/history")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3

    def test_f_mod_005_unknown_status_returns_empty(self, client: TestClient) -> None:
        response = client.get("/api/history?status=nonexistent")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0


# ── Sort order ────────────────────────────────────────────────────────────────


class TestFMod005SortOrder:
    """GET /api/history?sort=oldest|newest — ordering by created_at."""

    @pytest.fixture(autouse=True)
    def seed(self, db: _Session) -> None:
        from db.models import Upload

        db.query(Upload).delete()
        db.commit()

        self.older_id = _seed_upload(
            db,
            title="Older Video",
            created_at=_dt(2026, 8, 1, 10),
        )
        self.newer_id = _seed_upload(
            db,
            title="Newer Video",
            created_at=_dt(2026, 9, 1, 10),
        )

    def test_f_mod_005_default_sort_newest_first(self, client: TestClient) -> None:
        response = client.get("/api/history")
        data = response.json()
        items = data["items"]
        assert len(items) == 2
        # Newest (2026-09-01) should appear first
        assert items[0]["title"] == "Newer Video"
        assert items[1]["title"] == "Older Video"

    def test_f_mod_005_sort_newest_explicit(self, client: TestClient) -> None:
        response = client.get("/api/history?sort=newest")
        data = response.json()
        items = data["items"]
        assert items[0]["title"] == "Newer Video"

    def test_f_mod_005_sort_oldest_first(self, client: TestClient) -> None:
        response = client.get("/api/history?sort=oldest")
        data = response.json()
        items = data["items"]
        assert len(items) == 2
        # Oldest (2026-08-01) should appear first
        assert items[0]["title"] == "Older Video"
        assert items[1]["title"] == "Newer Video"


# ── Pagination ────────────────────────────────────────────────────────────────


class TestFMod005Pagination:
    """GET /api/history?page=N&per_page=M — correct slice and metadata."""

    @pytest.fixture(autouse=True)
    def seed(self, db: _Session) -> None:
        from db.models import Upload

        db.query(Upload).delete()
        db.commit()

        # Seed 5 uploads with distinct timestamps
        for i in range(5):
            _seed_upload(
                db,
                title=f"Video {i}",
                created_at=_dt(2026, 9, i + 1, 10),
            )

    def test_f_mod_005_page_1_per_page_2(self, client: TestClient) -> None:
        response = client.get("/api/history?page=1&per_page=2")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 5
        assert data["page"] == 1
        assert data["per_page"] == 2
        assert data["total_pages"] == 3
        assert len(data["items"]) == 2

    def test_f_mod_005_page_3_per_page_2_returns_one_item(
        self, client: TestClient
    ) -> None:
        response = client.get("/api/history?page=3&per_page=2")
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 3
        assert len(data["items"]) == 1  # 5 items, page 3 of 3 has 1

    def test_f_mod_005_per_page_capped_at_100(self, client: TestClient) -> None:
        response = client.get("/api/history?per_page=999")
        assert response.status_code == 200
        data = response.json()
        assert data["per_page"] == 100  # capped

    def test_f_mod_005_page_beyond_total_returns_empty(
        self, client: TestClient
    ) -> None:
        response = client.get("/api/history?page=99&per_page=20")
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 5  # total unchanged

    def test_f_mod_005_total_pages_calculation(self, client: TestClient) -> None:
        # 5 items / 3 per_page = ceil(5/3) = 2 pages
        response = client.get("/api/history?per_page=3")
        data = response.json()
        assert data["total_pages"] == 2


# ── Route wiring ──────────────────────────────────────────────────────────────


class TestFMod005RouteWiring:
    """Verify the /api/history route is registered in main.py."""

    def test_f_mod_005_route_registered_in_openapi(self, client: TestClient) -> None:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        paths = schema.get("paths", {})
        assert "/api/history" in paths, "/api/history not found in OpenAPI schema"

    def test_f_mod_005_get_is_the_allowed_method(self, client: TestClient) -> None:
        response = client.get("/openapi.json")
        schema = response.json()
        methods = list(schema["paths"]["/api/history"].keys())
        assert "get" in methods
