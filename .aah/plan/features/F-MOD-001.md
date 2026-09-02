## Id
F-MOD-001

## Title
Video Ingestion from URL or File Upload

## Module Ref
MOD-001

## Description
MOD-001 implements the Video Ingestion module for InstaYT. It accepts a public Instagram Reel URL (downloaded via yt-dlp) or a directly uploaded local video file, validates format and duration, stores the video to a temp directory, writes an `ingest_jobs` record to SQLite, and returns an ingest job ID with status. The React frontend polls for status and auto-advances the 4-step stepper on completion.

**Stack:** FastAPI (Python 3.11), SQLAlchemy, Alembic, yt-dlp, python-magic (backend); React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui (frontend). See `architecture-overview.md` §3 (Backend/Frontend Split) and §7 (Folder Structure) for the repo layout and canonical file paths (`backend/api/ingest.py`, `backend/services/yt_dlp_service.py`, `frontend/src/pages/IngestPage.tsx`).

**API layer** (`backend/api/ingest.py`): Three endpoints defined in `schema/MOD-001-api-schema.yaml` — `POST /api/ingest/url` (yt-dlp download, public instagram.com URLs only), `POST /api/ingest/upload` (multipart file, MP4/MOV/AVI, max 500 MB), and `GET /api/ingest/{id}/status` (polling). URL validation rejects non-instagram.com domains with HTTP 422. yt-dlp is invoked as an async subprocess with a 120-second timeout. After download or upload, MIME type (via python-magic) and duration are validated before transitioning `ingest_jobs.status` to `ready`. Status transitions are: `pending → downloading → validating → ready | error`. All errors are returned as `ErrorResponse` (`{error, message, details}`). The full step-by-step flow and error cases are in `application-flow.md §MOD-001`.

**DB layer** (`backend/db/models.py` + Alembic migration): Adds the `ingest_jobs` table — the root anchor of the linear FK chain (`ingest_jobs → process_jobs → metadata_drafts → uploads`). Full schema and access patterns are in `data-model.md §2 MOD-001`. Fields: `id` (UUID PK), `source_type` (ENUM: url, file), `source_url` (TEXT nullable), `file_path` (TEXT), `duration_s` (INTEGER nullable), `status` (ENUM: pending, downloading, validating, ready, error), `error_message` (TEXT nullable), `created_at` (DATETIME).

**UI layer** (`frontend/src/pages/IngestPage.tsx`): Implements screen `01-ingest` per wireframe `.aah/architecture/applications_wireframes/01-ingest.html` (the authoritative layout reference) and the design contract at `.aah/architecture/design-spec.yaml` (ui_system: `frontend-design`, direction label: "The Split", mode: dark). The visual source of truth for the direction is `.aah/architecture/design/direction.html`. The screen has five named regions:

- **[F] TopNav** — logo left, "History" and "Settings" nav links right; no backend call.
- **[E] Stepper** — 4-step tab-strip directly below the TopNav (full-width, not floating); traffic-light color progression: active step has yellow step-number badge + electric green `#22C55E` underline, completed steps have green badge, future/not-started steps have red badge. States: `active`, `future`, `complete`.
- **[A] URL Input** (hero, left panel, 1fr) — URL paste input (`placeholder: https://www.instagram.com/reel/…`) + "Download Reel" primary CTA; calls `POST /api/ingest/url`. States: `empty`, `filled`, `submitting`, `error`.
- **[C] Upload Zone** (right panel, 1fr) — drag-and-drop dropzone + "Browse Files" secondary button; accepts MP4/MOV/AVI up to 500 MB; calls `POST /api/ingest/upload`. States: `idle`, `drag-over`, `uploading`, `error`.
- **[D] Status Bar** (full-width row below the split grid) — polls `GET /api/ingest/{id}/status`; auto-advances the stepper on `status=ready`. States: `hidden`, `downloading`, `validating`, `ready`, `error`.

Design tokens are sourced exclusively from `design-spec.yaml`: ink `#080D08`, surface `#0E170E`, card `#162416`, accent `#22C55E`, accent-bright `#86EFAC`, text `#ECFCE5`, text-muted `#6EE7B7`, border `#1A3020`; page-padding 40px, section-gap 20–28px, panel-internal 24–28px, card-radius 12px, inner-radius 8px.

**Behavioral expectations:**

- Given a valid public instagram.com Reel URL, when the user submits it, then `POST /api/ingest/url` returns HTTP 202 with `{id, status: "pending"}` and the backend begins the yt-dlp download.
- Given a URL whose domain is not instagram.com, when submitted, then `POST /api/ingest/url` returns HTTP 422 with an `ErrorResponse` whose `message` is "URL must be a public instagram.com Reel".
- Given a yt-dlp subprocess exits with a non-zero code (private or deleted Reel), when the error is detected, then `ingest_jobs.status` is set to `"error"` and `error_message` is populated from yt-dlp stderr.
- Given a yt-dlp download runs for more than 120 seconds, when the subprocess timeout fires, then `ingest_jobs.status` is set to `"error"` with `error_message` "Download timed out — check your connection".
- Given a valid local video file (MP4, MOV, or AVI) whose size does not exceed 500 MB, when uploaded via `POST /api/ingest/upload`, then the API returns HTTP 202 with an `IngestJobResponse` containing the job `id` and initial `status`.
- Given a file whose size exceeds 500 MB, when submitted, then `POST /api/ingest/upload` returns HTTP 422 with `message` "File exceeds 500MB limit".
- Given a file whose MIME type is not `video/*`, when uploaded, then `POST /api/ingest/upload` returns HTTP 422 with `message` "Downloaded file is not a supported video format".
- Given a successful download or upload, when MIME type and duration validation pass, then `ingest_jobs.status` transitions `pending → downloading → validating → ready` and `duration_s` is populated with the integer second count.
- Given a valid ingest job UUID, when `GET /api/ingest/{id}/status` is called, then it returns the current `IngestJobResponse`; given an unknown UUID, it returns HTTP 404 with an `ErrorResponse`.
- Given `DATABASE_URL` is set in the environment, when the backend starts, then the `ingest_jobs` table exists in SQLite as created by the Alembic migration added in this module.
- Given `DATABASE_URL` is absent from the environment, when the backend starts, then `config/env_check.py` halts with `ERR_CDR_78_EX_CONFIG` naming `DATABASE_URL` and directs the user to run `cp .env.example .env`; `DATABASE_URL` is listed in `.env.example` with a safe placeholder value.
- Given the 01-ingest screen loads, when region [F] (TopNav) renders, then the InstaYT logo appears on the left and "History" and "Settings" links appear on the right, with no backend calls made.
- Given the 01-ingest screen loads, when region [E] (Stepper) renders, then Step 1 (Ingest) displays the active state (yellow step-number badge + electric green underline) and Steps 2–4 display the future state (red step-number badge, dimmed label text); given any step has been completed (the user advanced past it), then that step displays the complete state (green step-number badge).
- Given region [A] (URL Input), when the input field is empty the submit button is in the `empty` state; when the user enters a URL and clicks "Download Reel" the panel transitions to `submitting`; when the API returns an error the panel enters the `error` state with an inline error message visible.
- Given region [C] (Upload Zone), when a file is dragged over the dropzone then it enters `drag-over` state; when a valid file is dropped it enters `uploading` state and calls `POST /api/ingest/upload`; when the file fails format or size validation it enters `error` state with a descriptive message.
- Given a submitted ingest job, when region [D] (Status Bar) polls `GET /api/ingest/{id}/status`, then it cycles through states `downloading → validating → ready`; on `status=ready` the stepper auto-advances to Step 2 (Process); on `status=error` the status bar shows the `error_message` from the ingest job.
- Given the design system defined in `design-spec.yaml` (ui_system: `frontend-design`, direction: "The Split", mode: dark) and the direction rules therein, when each required state from screen `01-ingest`'s region spec (`empty`/`filled`/`submitting`/`error` for [A]; `idle`/`drag-over`/`uploading`/`error` for [C]; `hidden`/`downloading`/`validating`/`ready`/`error` for [D]) renders, then only tokens from the resolved palette, type, spacing, and radius defined in `design-spec.yaml` are applied — no ad hoc hex values or pixel sizes outside the token set.

## Layers
- api
- db
- ui

## Dependencies
- F-MOD-000

## API Contracts
```yaml
produces:
  - operation_id: ingest_from_url
    schema_file: schema/MOD-001-api-schema.yaml
    request_schema: IngestUrlRequest
    response_schema: IngestJobResponse
  - operation_id: ingest_from_upload
    schema_file: schema/MOD-001-api-schema.yaml
    request_schema: IngestUploadRequest
    response_schema: IngestJobResponse
  - operation_id: get_ingest_status
    schema_file: schema/MOD-001-api-schema.yaml
    request_schema: null
    response_schema: IngestJobResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_001.py -v
- test_paths:
  - backend/tests/test_f_mod_001.py

## Constraints

## Applicable Standards
- Total rules: 33
- Critical:
  - PY-SEC-001
  - PY-SEC-002
  - PY-SEC-003
  - TS-SEC-001
  - TS-SEC-002
  - FA-SEC-001
  - FA-SEC-002
  - RX-SEC-001
  - RX-SEC-002
- High:
  - PY-SEC-004
  - PY-TEST-001
  - PY-ERR-001
  - TS-TYPE-001
  - TS-TYPE-002
  - TS-TEST-001
  - TS-ERR-001
  - FA-ARCH-001
  - FA-ARCH-002
  - RX-ARCH-001
  - RX-ARCH-002
  - RX-A11Y-001
- Medium:
  - PY-ERR-002
  - PY-PERF-001
  - PY-PERF-002
  - TS-TYPE-003
  - FA-PERF-001
  - FA-PERF-002
  - RX-A11Y-002
  - RX-PERF-001
- Low:
  - PY-CONV-001
  - PY-CONV-002
  - PY-CONV-003
  - TS-CONV-001

## Status
done
