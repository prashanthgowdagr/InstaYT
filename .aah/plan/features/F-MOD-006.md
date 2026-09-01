## Id
F-MOD-006

## Title
Settings Page and Gemini API Key Storage

## Module Ref
MOD-006

## Description

MOD-006 delivers the Settings page and the two backend API endpoints that securely store and retrieve the Gemini API key. The backend is implemented in `backend/api/settings.py` (FastAPI router) using SQLAlchemy ORM against the `app_settings` SQLite table. The frontend is `frontend/src/pages/SettingsPage.tsx` (React 18 + TypeScript, Tailwind CSS + shadcn/ui). All encryption and decryption of the Gemini API key delegates to the `encryption_service.py` utility introduced by MOD-000 — see `architecture-overview.md §5 Cross-Cutting Concerns` and `data-model.md §2 MOD-006`.

**Backend — `backend/api/settings.py`** registers two routes:

- `GET /api/settings` — reads the `app_settings` row with `key='gemini_api_key'` from SQLite. Returns `gemini_key_set: false` when absent, or `gemini_key_set: true` with `gemini_key_masked` (format `...XXXX`, last 4 chars of the plaintext key) when present. The raw ciphertext is never returned.
- `PUT /api/settings/gemini-key` — validates that the submitted plaintext key begins with `AIzaSy` (returns HTTP 422 `ErrorResponse` otherwise), encrypts it via `encryption_service.encrypt()`, and UPSERTs the `app_settings` row (`key='gemini_api_key'`). Returns the same `SettingsResponse` shape on success.

Both endpoints obtain the SQLAlchemy session via `DATABASE_URL`. The encryption utility derives the machine-bound AES key from `ENCRYPTION_KEY_SALT`. Both env vars must be registered in `config/env_check.py`'s required list and declared in `.env.example` — see `CLAUDE.md §Environment Configuration`.

**Database** — MOD-006 adds one Alembic migration creating the `app_settings` table: `key TEXT PK`, `value_encrypted TEXT`, `created_at DATETIME`, `updated_at DATETIME`. Full schema in `data-model.md §2 MOD-006`. This is a standalone key-value store (no FK relationships). The only key written by this module is `gemini_api_key`.

**Frontend — `frontend/src/pages/SettingsPage.tsx`** implements screen `06-settings` from `.aah/architecture/applications_wireframes/06-settings.html` and satisfies all regions defined in `.aah/architecture/design-spec.yaml` (screen id `06-settings`). The visual source of truth for card styling, two-column grid layout, and token usage is `.aah/architecture/design/direction.html`. The design system is `frontend-design` (`install: none`); resolve `guidance.ref` (`frontend_guidance.md`) from `design-spec.yaml` for component conventions.

Regions:

- **[F] TopNav** — persistent top nav bar with Settings link active. Shared chrome from MOD-000 scaffold; no data call.
- **[A] hero — Gemini API key card (left column)** — on mount calls `GET /api/settings`. In `not-set` state: placeholder input and a hint banner prompting the user to add a key before generating metadata. In `set` state: password-type input displaying the masked key value, a Show/Hide toggle switching input `type` between `password` and `text`, a key-saved status indicator ("API key saved · encrypted in SQLite"), and a Save Key button. In `editing` state: user is actively typing a new key. In `saving` state: Save Key button shows a loading indicator and the input is disabled while `PUT /api/settings/gemini-key` is in flight. Data: `GET /api/settings` · `PUT /api/settings/gemini-key`.
- **[B] Google account card (right column)** — on mount calls `GET /api/auth/youtube/status` (MOD-004). In `connected` state: shows account email and a Disconnect button (calls `DELETE /api/auth/youtube` from MOD-004). In `not-connected` state: shows a Connect Google Account button (calls `GET /api/auth/youtube` from MOD-004 to retrieve the OAuth redirect URL and opens it). Data: `GET /api/auth/youtube/status` · `DELETE /api/auth/youtube` · `GET /api/auth/youtube`.
- **[C] App info card (right column, below [B])** — static rows for version, stack (FastAPI + React/Docker), database (SQLite local), encryption (machine-derived key). No backend call; always visible.

**Behavioral expectations:**

- Given `DATABASE_URL` or `ENCRYPTION_KEY_SALT` is absent from the environment, when the FastAPI app boots, then `config/env_check.py` raises `ERR_CDR_78_EX_CONFIG` naming every missing variable and pointing to `cp .env.example .env`; the application does not start.
- Given both `DATABASE_URL` and `ENCRYPTION_KEY_SALT` are present and declared in `.env.example`, when the app boots, then no `ERR_CDR_78_EX_CONFIG` is raised.
- Given no Gemini API key has been saved, when `GET /api/settings` is called, then the response is `{"gemini_key_set": false}` with HTTP 200 and no `gemini_key_masked` field.
- Given a Gemini API key has previously been saved, when `GET /api/settings` is called, then the response is `{"gemini_key_set": true, "gemini_key_masked": "...XXXX"}` where `XXXX` is the last 4 characters of the original plaintext key, with HTTP 200.
- Given a plaintext key that starts with `AIzaSy`, when `PUT /api/settings/gemini-key` is called with `{"key": "<plaintext>"}`, then `encryption_service.encrypt()` is called on the plaintext, the `app_settings` row for `key='gemini_api_key'` is upserted (INSERT or UPDATE — no duplicate rows), and the response is `SettingsResponse` with `gemini_key_set: true` and the correct masked suffix, HTTP 200.
- Given a key was previously saved, when `PUT /api/settings/gemini-key` is called with a new valid key, then the existing row is updated and the new masked suffix is reflected in the response; the old row is not retained.
- Given a submitted key that does not start with `AIzaSy`, when `PUT /api/settings/gemini-key` is called, then HTTP 422 `ErrorResponse` is returned with a `message` that includes "API key must start with AIzaSy"; no write to `app_settings` occurs.
- Given the `06-settings` page loads and `GET /api/settings` returns `gemini_key_set: false`, when region [A] renders, then the `not-set` state is shown: the input displays placeholder text and a hint banner is visible prompting the user to save a key before generating metadata.
- Given `GET /api/settings` returns `gemini_key_set: true`, when region [A] renders, then the `set` state is shown: the input renders in `password` type displaying the masked key; clicking Show switches it to `text` type; clicking Hide reverts it to `password` type.
- Given the user types a valid key in region [A] and clicks Save Key, when `PUT /api/settings/gemini-key` returns HTTP 200, then region [A] transitions to the `set` state and the displayed masked key updates to reflect the new key's last 4 characters.
- Given `GET /api/auth/youtube/status` returns `{"connected": true, "email": "user@example.com"}`, when region [B] renders, then the `connected` state shows the email address and a Disconnect button.
- Given region [B] is in the `connected` state and the user clicks Disconnect, when `DELETE /api/auth/youtube` returns success, then region [B] transitions to the `not-connected` state showing a Connect Google Account button.
- Given region [B] is in the `not-connected` state and the user clicks Connect Google Account, when `GET /api/auth/youtube` is called and returns `{"redirect_url": "..."}`, then the browser navigates to that URL to initiate the OAuth flow.
- Given `GET /api/auth/youtube/status` returns `{"connected": false}`, when region [B] renders, then the `not-connected` state is shown with the Connect Google Account button and no email or Disconnect button.
- Given region [C] renders under any API state, then the App info card is always visible with static text for version, stack, database, and encryption; no backend call is made for this region.
- Given the `frontend-design` system with "The Split" direction rules and dark mode as defined in `.aah/architecture/design-spec.yaml`, when each required state from screen `06-settings` renders (`not-set`, `set`, `editing`, `saving` for region [A]; `connected`, `not-connected` for region [B]), then only tokens from the resolved dark palette (`ink`, `surface`, `card`, `accent`, `text_muted`, `border`), type scale (`display`, `body`, `mono`), spacing (`page-padding: 40px`, `section-gap: 20–28px`, `panel-internal: 24–28px`, `field-gap: 14–16px`), and radius (`card: 12px`, `inner: 8px`, `pill: 999px`) are used — no ad hoc hex or pixel values outside that token set.

## Layers
- api
- db
- ui

## Dependencies
- F-MOD-000

## API Contracts

```yaml
produces:
  - operation_id: get_settings
    schema_file: schema/MOD-006-api-schema.yaml
    request_schema: null
    response_schema: SettingsResponse

  - operation_id: save_gemini_key
    schema_file: schema/MOD-006-api-schema.yaml
    request_schema: SaveGeminiKeyRequest
    response_schema: SettingsResponse

consumes:
  - operation_id: get_youtube_auth_status
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthStatusResponse

  - operation_id: disconnect_youtube
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthStatusResponse

  - operation_id: initiate_youtube_oauth
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthInitiateResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string
- ENCRYPTION_KEY_SALT — Salt for machine-derived AES encryption key

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_006.py -v
- test_paths:
  - backend/tests/test_f_mod_006.py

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
