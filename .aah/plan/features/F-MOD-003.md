## Id
F-MOD-003

## Title
AI Metadata Generation and Editing

## Module Ref
MOD-003

## Description
MOD-003 implements the AI metadata generation and editing step of the InstaYT workflow. It runs on the FastAPI backend (`backend/api/metadata.py`, `backend/services/gemini_service.py`) with a React 18/TypeScript page (`frontend/src/pages/MetadataPage.tsx`) styled with Tailwind CSS and shadcn/ui.

**End-to-end flow** (full sequence in `.aah/architecture/application-flow.md §MOD-003`):

1. The user arrives at the `03-metadata-editor` screen after video processing completes. They optionally type a niche hint, then click Generate Metadata.
2. `POST /api/metadata/generate` accepts `{process_id, niche_hint}` and immediately returns 202 with `{metadata_id, status: "generating"}`. The backend then runs generation asynchronously.
3. The backend looks up the `process_jobs` record to obtain `output_path` (see `.aah/architecture/data-model.md §2 MOD-002`), then reads the Gemini API key from `app_settings.gemini_api_key` and decrypts it using `services/encryption_service.py` (the MOD-006 encryption utility). No `GEMINI_API_KEY` environment variable exists or is read.
4. FFmpeg extracts thumbnail frames from the processed video. The frames and optional niche hint are submitted to the Google Gemini API (free tier, Google AI Studio) via the `google-generativeai` SDK. Gemini returns niche, title, description, hashtags, keywords, and category.
5. On success the backend inserts a `metadata_drafts` row with `ai_generated=true` and all fields populated. On any Gemini failure (key absent, HTTP error, malformed response) it inserts an empty draft with `ai_generated=false`.
6. The React page polls `GET /api/metadata/{metadata_id}` until `status != "generating"`, then renders the pre-filled editable form. When `ai_generated=false`, a warning banner [C] is shown and the form is empty for manual entry.
7. The user edits fields and clicks Confirm Metadata → Upload [I]. The form values are saved via `PUT /api/metadata/{metadata_id}` before the app advances to the `04-upload-result` step.

**Data model:** see `.aah/architecture/data-model.md §2 MOD-003` — `metadata_drafts` table (id UUID PK, process_id UUID FK → process_jobs, niche/title/description/hashtags/keywords/category TEXT, ai_generated BOOLEAN, created_at DATETIME).

**UI wireframe:** `.aah/architecture/applications_wireframes/03-metadata-editor.html` defines regions A–I. Region [A] (hero, 3fr left panel) hosts the metadata edit form and AI toolbar. Region [B] is the Generate/Regenerate button toolbar. Region [C] is the AI failure warning banner. Region [D] is the niche/topic field (AI pre-filled, user-editable). Region [G] (2fr right panel) shows the 9:16 video thumbnail and specs. Region [H] is the AI status indicator (UI-only). Region [I] is the Confirm Metadata → Upload action button.

**Design contract:** `.aah/architecture/design-spec.yaml` screen id `03-metadata-editor`. The resolved design system is `frontend-design`; visual direction follows `direction.rules` ("Two-column grid layout 3fr/2fr", "Tab-strip stepper below topnav", "Electric green accent #22C55E on interactive chrome", "Comfortable density"). The visual source of truth for layout and color is the direction comp at `.aah/architecture/applications_wireframes/_direction-B.html`. Guidance is in `frontend_guidance.md` (ref slot). No install step is required (`install: none`).

**Behavioral expectations:**

- Given a valid `process_id` for a `process_jobs` record with `status=done`, when `POST /api/metadata/generate` is called (with or without `niche_hint`), then the API returns 202 with `{metadata_id: <uuid>, status: "generating"}` and begins background generation.
- Given the Gemini API key is present in `app_settings` and Gemini is reachable, when background generation completes, then `GET /api/metadata/{metadata_id}` resolves to `{status: "ready", ai_generated: true}` with non-empty niche, title, description, hashtags, keywords, and category fields.
- Given the Gemini API key is absent from `app_settings`, when `POST /api/metadata/generate` is called, then the backend inserts a `metadata_drafts` row with `ai_generated=false` and all text fields empty; polling `GET /api/metadata/{metadata_id}` resolves to `{status: "ready", ai_generated: false}` without returning an error to the client.
- Given Gemini returns an HTTP error (4xx/5xx) or an unparseable response, when the background job fails, then the backend falls back to inserting an empty draft (`ai_generated=false`); polling resolves to `{status: "ready", ai_generated: false}`.
- Given the Gemini API key exists in `app_settings`, when `gemini_service.py` reads it, then the key is obtained exclusively by calling `services/encryption_service.py` decrypt helper (the MOD-006 utility); no `GEMINI_API_KEY` env var is read.
- Given `process_id` does not exist in `process_jobs`, when `POST /api/metadata/generate` is called, then the API returns 404 with an `ErrorResponse` of shape `{error, message, details}` per `.aah/architecture/architecture-overview.md §5`.
- Given a `metadata_id` that does not exist, when `GET /api/metadata/{metadata_id}` or `PUT /api/metadata/{metadata_id}` is called, then the API returns 404 ErrorResponse.
- Given a `metadata_drafts` record exists, when `PUT /api/metadata/{metadata_id}` is called with a partial `UpdateMetadataRequest`, then only the supplied fields are updated and the response is a full `MetadataDraftResponse` with `status 200`.
- Given the backend starts, then the Alembic migration for `metadata_drafts` creates the table with the schema in `.aah/architecture/data-model.md §2 MOD-003` (including process_id FK → process_jobs, ai_generated BOOLEAN, created_at DATETIME).
- Given `POST /api/metadata/generate` is called multiple times for the same `process_id`, when each call completes, then each creates a new `metadata_drafts` row; previous rows are retained and the latest `metadata_id` is the one the UI uses.
- Given the `03-metadata-editor` screen loads for a completed process job in idle state (no generation run yet), then: region [A] renders the metadata form with all fields empty and in idle state; region [B] shows the Generate Metadata button in idle state; region [C] (AI failure banner) is hidden; region [D] (Niche field) is empty; region [G] (right panel) displays the 9:16 thumbnail loaded via `GET /api/process/{id}/status`; region [H] (AI status) shows idle; region [I] (Confirm button) is disabled.
- Given the user clicks Generate Metadata [B], when the 202 response is received and polling is active, then: region [B] transitions to generating state; region [A] transitions to generating state (form inputs disabled); region [H] shows generating.
- Given Gemini generation succeeds and polling resolves `status=ready` with `ai_generated=true`, then: region [A] transitions to filled state with all form fields populated; region [D] transitions to ai-filled state (badge shows "AI detected"); region [H] shows success; region [I] (Confirm button) becomes enabled.
- Given generation resolves with `ai_generated=false`, when polling returns `status=ready`, then: region [C] (AI failure banner) becomes visible above the form; all form fields remain empty and editable for manual entry; region [H] shows failed; region [I] (Confirm button) becomes enabled so the user can confirm after manually filling fields.
- Given the user edits the niche field [D] after AI generation, when the field value changes, then region [D] transitions from ai-filled to user-edited state.
- Given the user clicks Confirm Metadata → Upload [I], when clicked, then the current form values are submitted via `PUT /api/metadata/{metadata_id}` and, on 200 response, the app advances to the `04-upload-result` step.
- Given the resolved design system (`frontend-design`) and `direction.rules` from `.aah/architecture/design-spec.yaml`, when any required state for screen `03-metadata-editor` renders — idle/generating/filled/error for region [A]; hidden/visible for [C]; empty/ai-filled/user-edited for [D]; loading/ready for [G]; idle/generating/success/failed for [H]; disabled/enabled for [I] — then only tokens from the `tokens` block of `design-spec.yaml` (color, type, spacing, radius) are used; no ad hoc hex values or px values outside the defined token set appear in the component styles.
- Given `DATABASE_URL` is required by this module's SQLAlchemy operations, then `DATABASE_URL` is listed in `.env.example` with a safe placeholder and registered in `config/env_check.py`'s required list; if the variable is absent at startup, `config/env_check.py` raises `ERR_CDR_78_EX_CONFIG` naming `DATABASE_URL`.

## Layers
- api
- db
- ui

## Dependencies
- F-MOD-002
- F-MOD-006

## API Contracts
```yaml
produces:
  - operation_id: generate_metadata
    schema_file: schema/MOD-003-api-schema.yaml
    request_schema: GenerateMetadataRequest
    response_schema: MetadataJobAccepted

  - operation_id: get_metadata
    schema_file: schema/MOD-003-api-schema.yaml
    request_schema: null
    response_schema: MetadataDraftResponse

  - operation_id: update_metadata
    schema_file: schema/MOD-003-api-schema.yaml
    request_schema: UpdateMetadataRequest
    response_schema: MetadataDraftResponse

consumes:
  - operation_id: get_process_status
    schema_file: schema/MOD-002-api-schema.yaml
    request_schema: null
    response_schema: ProcessJobResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string used by SQLAlchemy to read process_jobs and write metadata_drafts
- GEMINI_MODEL — (optional, not required at startup) pins the Gemini model; when unset the model is discovered from the API and the newest stable Flash model is used

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_003.py -v
- test_paths:
  - backend/tests/test_f_mod_003.py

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
