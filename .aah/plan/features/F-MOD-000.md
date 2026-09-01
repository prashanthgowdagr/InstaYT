## Id
- F-MOD-000

## Title
- Walking Skeleton: Docker Compose + FastAPI + React Bootstrap

## Module Ref
- MOD-000

## Description
MOD-000 establishes the entire runnable baseline for InstaYT: a Docker Compose scaffold that boots a FastAPI backend and a React/Vite frontend from a single `docker compose up`, with no business logic. Every capability defined in the `infra`, `api`, `ui`, and `security` layers of `.aah/architecture/module-map.yaml` (entry `id: MOD-000`) must be in place before any downstream module can be built.

**Stack:** Python 3.11 / FastAPI / SQLAlchemy / Alembic / SQLite (backend); React 18 / TypeScript / Vite / Tailwind CSS / shadcn/ui / React Router (frontend). Both runtimes run inside Docker containers; FFmpeg is bundled into the backend image (no host install). See `.aah/architecture/architecture-overview.md` §3 Backend/Frontend Split and §7 Folder Structure for the canonical layout.

**Infra layer** — `docker-compose.yml` defines two services: `backend` (FastAPI, port 8000) and `frontend` (nginx serving the compiled Vite SPA, port 5173). The backend `Dockerfile` installs FFmpeg inside the image. The frontend `Dockerfile` builds the Vite app and serves it via nginx. Both Dockerfiles live at `backend/Dockerfile` and `frontend/Dockerfile` respectively.

**API layer** — `backend/main.py` bootstraps the FastAPI application. `config/env_check.py` is called from the entrypoint before any other module reads configuration; it validates every required environment variable at boot and raises `ERR_CDR_78_EX_CONFIG` naming all missing variables and directing the user to `cp .env.example .env`. A single `GET /health` endpoint returns `{"status": "ok", "version": "...", "db": "connected"}` (schema: `HealthResponse` in `.aah/architecture/schema/MOD-000-api-schema.yaml`). Alembic migrations scaffold is initialised in `backend/db/migrations/`; the initial migration creates all five tables (`ingest_jobs`, `process_jobs`, `metadata_drafts`, `uploads`, `app_settings`) as specified in `.aah/architecture/data-model.md` §2 Per-Module Extensions. A seed/fixture step runs `alembic upgrade head` against a fresh SQLite database so subsequent modules can execute tests without re-migrating.

**UI layer** — The React app is bootstrapped with Vite + TypeScript in `frontend/`. React Router is configured with named route placeholders for `/` (ingest), `/processing`, `/metadata`, `/upload`, `/history`, and `/settings`. Tailwind CSS and shadcn/ui are installed and configured. A top-level layout component wraps all routes and renders the persistent chrome: a TopNav bar (logo left, History and Settings links right) and the 4-step tab-strip stepper directly below it — matching the `[F]` chrome and `[E]` stepper regions shown in `.aah/architecture/applications_wireframes/_direction-B.html` and governed by the `direction.rules` in `.aah/architecture/design-spec.yaml`. The visual identity is `frontend-design` (dark mode, token_source: generated); implement using the resolved palette, type, spacing, and radius tokens from `design-spec.yaml` — the `direction.comp` reference file is `.aah/architecture/design/direction.html`.

**Security layer** — `backend/services/encryption_service.py` exposes `encrypt(plaintext: str) -> str` and `decrypt(ciphertext: str) -> str`. The AES key is derived deterministically from the machine's hardware ID combined with the `ENCRYPTION_KEY_SALT` environment variable. This module is a shared utility consumed by MOD-004 (OAuth refresh token) and MOD-006 (Gemini API key). See `.aah/architecture/architecture-overview.md` §5 Cross-Cutting Concerns (Encryption row).

**Environment configuration** — MOD-000 seeds both `.env.example` (with safe placeholder values, committed) and the `config/env_check.py` required list with all six variables that the full application needs. See `.aah/architecture/data-model.md` §2 MOD-004 (OAUTH_TOKEN_FILE) for the token file path convention.

**Behavioral expectations:**

- Given `docker compose up` is run from the repository root with a valid `.env` file present, when both containers start, then both reach a healthy state with no startup errors; `GET http://localhost:8000/health` returns HTTP 200 and `GET http://localhost:5173` returns HTTP 200.
- Given the backend `Dockerfile`, when the image is built, then `ffmpeg -version` executes successfully inside the container, confirming FFmpeg is bundled.
- Given the FastAPI app entrypoint (`backend/main.py`), when the backend container starts, then `config/env_check.py` is invoked before any route handler or ORM session is initialised.
- Given any single required env variable (`DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_TOKEN_FILE`, `FRONTEND_URL`, or `ENCRYPTION_KEY_SALT`) is absent from the environment, when the backend starts, then startup is halted with exit code non-zero, the error output contains the literal string `ERR_CDR_78_EX_CONFIG`, every missing variable name is listed, and the message instructs the user to run `cp .env.example .env`.
- Given all six required env variables are present and the SQLite database file is accessible, when `GET /health` is called, then the response is HTTP 200 with a JSON body matching the `HealthResponse` schema in `schema/MOD-000-api-schema.yaml` (`status: "ok"`, `db: "connected"`).
- Given the Alembic migrations scaffold, when `alembic upgrade head` is run against a fresh SQLite file, then all five tables (`ingest_jobs`, `process_jobs`, `metadata_drafts`, `uploads`, `app_settings`) are created without error and their columns match the schemas in `.aah/architecture/data-model.md` §2.
- Given the seed/fixture step is run after `alembic upgrade head`, then a SQLite database file exists at the path specified by `DATABASE_URL` with all tables present and empty, ready for downstream module tests.
- Given the `frontend` container starts (or `npm run dev` runs in `frontend/`), when the app loads in a browser, then the React SPA is served at `http://localhost:5173` with no JavaScript console errors on initial load.
- Given React Router is configured, when the app loads, then routes `/`, `/processing`, `/metadata`, `/upload`, `/history`, and `/settings` are registered and each renders without a runtime error (pages may be empty stubs at this stage).
- Given the top-level layout component, when any route renders, then the DOM contains the TopNav bar (logo text, History link, Settings link) and the 4-step stepper immediately below it, matching the `[F]` and `[E]` region structure defined in `.aah/architecture/applications_wireframes/_direction-B.html`.
- Given shadcn/ui is configured, when a component file imports from `@/components/ui`, then the import resolves without a module-not-found error at both dev and build time.
- Given `ENCRYPTION_KEY_SALT` is set in the environment, when `encryption_service.encrypt(plaintext)` is called with any non-empty string, then it returns a non-empty ciphertext string that is not equal to the plaintext.
- Given a ciphertext produced by `encryption_service.encrypt(plaintext)` on the same machine with the same `ENCRYPTION_KEY_SALT`, when `encryption_service.decrypt(ciphertext)` is called, then it returns the original plaintext exactly.
- Given `.env.example` in the repository root, then it contains a safe placeholder entry (no real secret value) for each of the six variables: `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_TOKEN_FILE`, `FRONTEND_URL`, and `ENCRYPTION_KEY_SALT`; and `config/env_check.py` includes each of these six names in its required variable list.
- Given the resolved design system (`frontend-design`, dark mode) and `direction.rules` from `.aah/architecture/design-spec.yaml`, when the top-level layout component renders any of its named states (e.g. active step underline, focused nav link), then only tokens from the palette, type, spacing, and radius scales defined in `design-spec.yaml` are applied — no ad hoc hex colour values or raw pixel values outside those token definitions are present in the component's styles.

## Layers
- infra
- api
- ui
- security

## Dependencies

## API Contracts
```yaml
produces:
  - operation_id: get_health
    schema_file: schema/MOD-000-api-schema.yaml
    request_schema: ~
    response_schema: HealthResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string for the application database
- GOOGLE_CLIENT_ID — Google OAuth 2.0 client ID for YouTube authentication
- GOOGLE_CLIENT_SECRET — Google OAuth 2.0 client secret for YouTube authentication
- OAUTH_TOKEN_FILE — Filesystem path where the encrypted OAuth refresh token is stored
- FRONTEND_URL — React SPA base URL used as OAuth callback redirect target
- ENCRYPTION_KEY_SALT — Salt combined with hardware ID to derive the machine-specific AES encryption key

## Lint Config
Before writing any application code, for each root below: create its manifest first, then run
`aah run core.scaffold.project ensure-lint-config --project-path "$PROJECT_DIR" --package-root <root> --install`
— it reads the manifest to pick the linter, writes the config, adds the linter to dev dependencies
and installs it, and never clobbers an existing config. Where a source path is given, copy that file
into the root first, then run the same command. Commit the configs with this module.

- backend — default
- frontend — default

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/ -v
- test_paths:
  - backend/tests/test_f_mod_000.py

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
