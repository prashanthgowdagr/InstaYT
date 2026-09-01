## Id
F-MOD-002

## Title
FFmpeg Video Processing and Trim UI

## Module Ref
MOD-002

## Description
MOD-002 implements the FFmpeg conversion pipeline and the React trim control that converts an ingested video into a YouTube Shorts-spec MP4. The backend (FastAPI, Python 3.11, SQLAlchemy, Alembic, FFmpeg via subprocess) exposes two endpoints — `POST /api/process/{ingest_id}` and `GET /api/process/{process_id}/status` — and persists state in the `process_jobs` table. The frontend (React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui) renders the 02-processing screen.

Read the following authoritative documents before implementing:

- `.aah/architecture/architecture-overview.md` — system boundaries, FFmpeg bundled in Docker image, folder layout (`backend/api/process.py`, `backend/services/ffmpeg_service.py`)
- `.aah/architecture/data-model.md §2 MOD-002` — `process_jobs` schema and FK chain to `ingest_jobs`
- `.aah/architecture/application-flow.md §MOD-002` — step-by-step flow, sequence diagram, error and edge cases
- `.aah/architecture/applications_wireframes/02-processing.html` — screen 02-processing: regions [F] TopNav, [E] Stepper, [A] hero (source info card + trim control + Process button), [B] conditional trim sliders, [C] output preview panel, [D] progress bar
- `.aah/architecture/design-spec.yaml` — ui_system `frontend-design`, direction label "The Split" (`direction.comp: design/direction.html`), screen id `02-processing`, token palette (color, type, spacing, radius); guidance ref `frontend_guidance.md` must be read by the implementer before writing any component
- `.aah/architecture/design/direction.html` — visual source of truth for "The Split" two-column layout (3fr left / 2fr right), tab-strip stepper, electric green accent (#22C55E) on active chrome

**FFmpeg pipeline specification (from `application-flow.md §MOD-002` step 5):** apply trim → scale to 9:16 with a blurred-background pillarbox (scale source to fit 9:16 canvas, Gaussian-blur a scaled copy as background layer, overlay original centered) → encode H.264 1080×1920 ~8 Mbps → write output MP4. Extract thumbnail at 1s after pipeline completes (non-fatal on failure).

**Behavioral expectations**

API layer:

- Given an ingest job exists with status=ready, when `POST /api/process/{ingest_id}` is called (with or without `trim_start`/`trim_end`), then a 202 response is returned with a `ProcessJobResponse` and a `process_jobs` row is created with status=converting.
- Given an ingest job exists with status != ready (e.g. pending, error), when `POST /api/process/{ingest_id}` is called, then a 404 response is returned.
- Given `trim_start` and `trim_end` are provided where `trim_end - trim_start > 60`, when `POST /api/process/{ingest_id}` is called, then a 422 response is returned with message "Trim window must be 60 seconds or less".
- Given `trim_end <= trim_start`, when `POST /api/process/{ingest_id}` is called, then a 422 response is returned.
- Given the `file_path` from the parent `ingest_jobs` record does not exist on disk, when `POST /api/process/{ingest_id}` is called, then a 404 response is returned with message "Source video not found — please re-ingest".
- Given the FFmpeg subprocess exits with code 0, when `POST /api/process/{ingest_id}` has been accepted, then `process_jobs.status` transitions to done, `output_path` is set to the output MP4 absolute path, and `thumbnail_path` / `thumbnail_url` are set if thumbnail extraction succeeds (absence of thumbnail does not set status=error).
- Given the FFmpeg subprocess exits with a non-zero code, when converting, then `process_jobs.status` transitions to error and `process_jobs.error_message` contains the captured stderr text.
- Given a valid `process_id`, when `GET /api/process/{process_id}/status` is called, then a 200 response returns `ProcessJobResponse` with the current status field (pending/converting/done/error) and, when status=done, non-null `output_path` and `thumbnail_url`.
- Given an unknown `process_id`, when `GET /api/process/{process_id}/status` is called, then a 404 response is returned.
- Given any source video aspect ratio, when the FFmpeg pipeline completes successfully, then the output file is 1080×1920, encoded H.264, with a 9:16 blurred-background pillarbox, and duration ≤ 60s.

DB layer:

- Given the MOD-002 Alembic migration runs, then the `process_jobs` table exists with columns: `id` (UUID PK), `ingest_id` (UUID FK → `ingest_jobs.id`), `trim_start` (INTEGER NOT NULL DEFAULT 0), `trim_end` (INTEGER nullable), `output_path` (TEXT nullable), `thumbnail_path` (TEXT nullable), `status` (TEXT NOT NULL DEFAULT 'pending'), `created_at` (DATETIME NOT NULL).
- Given multiple `POST /api/process/{ingest_id}` calls for the same `ingest_id`, then each call creates a distinct `process_jobs` row (no upsert; duplicate submissions are safe).

UI layer (screen 02-processing — `.aah/architecture/applications_wireframes/02-processing.html`):

- Given the 02-processing screen loads with a source video of duration ≤ 60s, when the ProcessingPage renders, then region [B] (trim control) is not visible and the Convert Video button in region [A] is enabled.
- Given the 02-processing screen loads with a source video of duration > 60s, when the ProcessingPage renders, then region [B] appears inside region [A] with a timeline range control, start and end thumb handles, typed timestamp inputs (Start / End), and a note displaying the selected segment length vs. the 60s limit.
- Given the trim control [B] is visible and the user adjusts sliders or types timestamps to a window ≤ 60s, when the Convert Video button is clicked, then `POST /api/process/{ingest_id}` is dispatched with `trim_start` and `trim_end` taken from the control's current values.
- Given converting is in progress (status=converting), when the [D] progress bar region renders, then it is visible, displays "Converting…", and polls `GET /api/process/{id}/status` until status transitions out of converting.
- Given `GET /api/process/{id}/status` returns status=done with `thumbnail_url` set, when region [C] (output preview) re-renders, then it switches from empty state to ready state showing the 9:16 aspect-ratio thumbnail and the output specs table (format: 1080×1920 H.264, aspect ratio: 9:16 blurred pillarbox, duration: ≤ 60s, bitrate: ~8 Mbps, status: done).
- Given `GET /api/process/{id}/status` returns status=error, when the page updates, then region [A] renders the error state and displays the `error_message` from the response.
- Given region [E] (stepper) renders on the 02-processing screen, then Step 1 (Ingest) shows as done with a checkmark indicator and Step 2 (Process) shows as active with the electric green (#22C55E) 2px underline accent at the bottom of the step tab, per `design-spec.yaml direction.rules`.

Theme-conformance:

- Given the resolved design system in `design-spec.yaml` (ui_system: frontend-design, direction rules: "The Split") and the screen states specified for screen `02-processing` (region [A] states: idle/converting/done/error; region [B] states: hidden/visible; region [C] states: empty/ready; region [D] states: hidden/active/done/error), when each state renders, then only tokens from the `design-spec.yaml` resolved token set are used (color: ink #080D08, surface #0E170E, card #162416, accent #22C55E, accent_bright #86EFAC, accent_glow rgba(34,197,94,0.2), text #ECFCE5, text_muted #6EE7B7, text_dim #4B6F5A, border #1A3020; type: system-ui/-apple-system/sans-serif and ui-monospace/monospace; spacing: page-padding 40px, section-gap 20–28px, panel-internal 24–28px, field-gap 14–16px; radius: card 12px, inner 8px, pill 999px) — no ad hoc hex values or hardcoded pixel sizes outside this set.

Environment:

- Given `DATABASE_URL` is absent from the environment, when the FastAPI application starts, then `config/env_check.py` raises `ERR_CDR_78_EX_CONFIG` naming `DATABASE_URL` as missing and instructs the user to run `cp .env.example .env`; `DATABASE_URL` must be present in `.env.example` with a safe placeholder (e.g. `sqlite:///./instayt.db`).

## Layers
- api
- db
- ui

## Dependencies
- F-MOD-001

## API Contracts
```yaml
produces:
  - operation_id: start_processing
    schema_file: schema/MOD-002-api-schema.yaml
    request_schema: ProcessRequest
    response_schema: ProcessJobResponse
  - operation_id: get_process_status
    schema_file: schema/MOD-002-api-schema.yaml
    request_schema: ~
    response_schema: ProcessJobResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_002.py -v
- test_paths:
  - backend/tests/test_f_mod_002.py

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
implementing
