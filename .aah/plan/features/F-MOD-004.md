## Id
F-MOD-004

## Title
YouTube OAuth Authorization and Video Upload

## Module Ref
MOD-004

## Description
MOD-004 implements the Google OAuth 2.0 browser-based authorization flow and YouTube Data API v3 resumable video upload for InstaYT. The module adds `backend/api/auth.py` (OAuth endpoints), `backend/api/upload.py` (upload endpoints), and `frontend/src/pages/UploadPage.tsx` (screen `04-upload-result`). It depends on the MOD-000 `encryption_service.py` for all token encryption/decryption.

**Stack:** Python 3.11 / FastAPI backend; `google-auth-oauthlib` for OAuth 2.0 authorization code flow; `google-api-python-client` for YouTube Data API v3 resumable uploads; React 18 / TypeScript / Tailwind CSS / shadcn/ui frontend; SQLite via SQLAlchemy/Alembic.

**Architecture references — read before implementing:**
- Module entry, layers, and demo criteria: `.aah/architecture/module-map.yaml` (id: MOD-004)
- System context and module DAG: `.aah/architecture/architecture-overview.md` §3–§4
- `uploads` table schema, OAuth token file storage contract: `.aah/architecture/data-model.md` §2 MOD-004
- Step-by-step OAuth and upload flow, sequence diagram, error cases, state transitions: `.aah/architecture/application-flow.md` §MOD-004
- API contracts: `.aah/architecture/schema/MOD-004-api-schema.yaml`
- Screen region layout and states: `.aah/architecture/applications_wireframes/04-upload-result.html`
- Design system tokens, direction rules, and screen spec: `.aah/architecture/design-spec.yaml` (screen `04-upload-result`); visual comp: `.aah/architecture/design/direction.html`; bespoke design guidance reference: `frontend_guidance.md` (referenced via `design-spec.yaml` `guidance.ref`)

**OAuth flow:** `GET /api/auth/youtube` returns `200` with `OAuthInitiateResponse` (`{redirect_url}`); the client opens `redirect_url` in the browser to initiate Google consent. After consent, Google calls `GET /api/auth/youtube/callback?code=<code>`, which exchanges the auth code for a refresh token via Google's token endpoint, encrypts the refresh token using `encryption_service.py` (MOD-000), and writes the ciphertext to the path in `OAUTH_TOKEN_FILE`. The callback response is a `302` redirect to `{FRONTEND_URL}/auth/callback?status=connected` — not a JSON 200. `GET /api/auth/youtube/status` checks for the presence and readability of the token file and returns `OAuthStatusResponse`. `DELETE /api/auth/youtube` revokes the token with Google and deletes the file.

**Upload flow:** `POST /api/upload` accepts `UploadRequest` (`{metadata_id}`), inserts an `uploads` row (`status=uploading`), decrypts the stored refresh token to obtain an access token, resolves the processed video file path from `process_jobs` via `metadata_drafts`, and initiates a YouTube Data API v3 resumable upload with the confirmed title, description, hashtags (as tags), category, and `#Shorts` appended to the description to classify the video as a YouTube Short. Progress is surfaced via `GET /api/upload/{upload_id}/status` which returns `progress_pct` (0–100) during upload. On success the `uploads` row is updated to `status=success` with `youtube_video_id` and `youtube_url` populated. On failure the row transitions to `status=failed` with `error_message`; manual retry creates a new `uploads` row — the failed row is retained per `.aah/architecture/application-flow.md` §MOD-004.8.

**UI (screen `04-upload-result`):** Two-column layout (3fr left / 2fr right) per direction "The Split" rules in `.aah/architecture/design-spec.yaml`. Regions per `.aah/architecture/applications_wireframes/04-upload-result.html`:
- **[B] Google account section** — `connected` state: shows connected email + Disconnect button (calls `DELETE /api/auth/youtube`); `not-connected` state: shows Connect Google Account button that opens the URL from `GET /api/auth/youtube`. On OAuth callback, reads `?status=connected` from the URL and re-fetches `GET /api/auth/youtube/status` to update this region.
- **[C] Metadata summary card** — read-only display of confirmed title, category, hashtags, and duration sourced from `GET /api/metadata/{id}`.
- **[D] Upload button** — `disabled` state until `[B]` is `connected`; transitions to `enabled` when connected; `loading` state during active upload.
- **[G] Upload progress bar** — polls `GET /api/upload/{upload_id}/status` during upload, reflects `progress_pct`.
- **[H] Success block** — shows `youtube_url` as a clickable link; visible only when `status=success`, hidden otherwise.
- **[I] Error block** — shows `error_message` and a Retry button (re-calls `POST /api/upload`); visible only when `status=failed`, hidden otherwise.

**Behavioral expectations:**

- Given the app starts with any of `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_TOKEN_FILE`, or `FRONTEND_URL` absent, when `config/env_check.py` runs at FastAPI startup, then it raises `ERR_CDR_78_EX_CONFIG` naming every missing variable and the process exits without serving requests.
- Given each of `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OAUTH_TOKEN_FILE`, and `FRONTEND_URL` is registered in `config/env_check.py`'s required list and present in `.env.example` with a safe placeholder value, when the app boots with all values provided, then it starts without error.
- Given `GET /api/auth/youtube` is called, when the handler constructs the OAuth authorization URL, then the response is `200` with `{"redirect_url": "<url>"}` where `redirect_url` begins with `https://accounts.google.com/o/oauth2/`.
- Given the user completes Google OAuth consent and `GET /api/auth/youtube/callback?code=<code>` is received with a valid code, when the handler exchanges the code for tokens, then the refresh token is encrypted via `encryption_service.py`, written to `OAUTH_TOKEN_FILE`, and the response is a `302` redirect with `Location: {FRONTEND_URL}/auth/callback?status=connected`.
- Given `GET /api/auth/youtube/callback?code=<code>` is received with a missing or invalid code, when the token exchange fails, then the endpoint returns `400` with an `ErrorResponse` body.
- Given `GET /api/auth/youtube/status` is called and an encrypted token file exists at `OAUTH_TOKEN_FILE`, when the handler reads and decrypts it, then the response is `200` with `{"connected": true, "email": "<account-email>"}`.
- Given `GET /api/auth/youtube/status` is called and no token file exists at `OAUTH_TOKEN_FILE`, when the handler checks, then the response is `200` with `{"connected": false}`.
- Given `DELETE /api/auth/youtube` is called when a token file exists, when the handler runs, then the file at `OAUTH_TOKEN_FILE` is deleted and the response is `200` with `{"connected": false}`.
- Given `POST /api/upload` is called with a valid `metadata_id` and `GET /api/auth/youtube/status` returns `connected=true`, when the upload handler runs, then it inserts an `uploads` row (`status=uploading`), decrypts the refresh token, resolves the video path from `process_jobs` via `metadata_drafts`, and initiates a YouTube Data API v3 resumable upload; the response is `202` with an `UploadJobResponse`.
- Given `POST /api/upload` is called when no valid token file exists, when the handler checks OAuth status, then it returns `400` with an `ErrorResponse`.
- Given a YouTube resumable upload completes successfully, when `GET /api/upload/{upload_id}/status` is polled, then `status` is `success`, `youtube_video_id` and `youtube_url` are populated, and the `uploads` row reflects these values.
- Given a YouTube upload fails (quota exceeded, network error, or 401 due to expired token), when the failure is detected, then the `uploads` row is set to `status=failed` with `error_message`, and `GET /api/upload/{upload_id}/status` returns `status=failed` with the error detail.
- Given a manual retry after a failed upload, when `POST /api/upload` is called again with the same `metadata_id`, then a new `uploads` row is created (`status=uploading`) and the previous failed row is retained.
- Given the 04-upload-result screen loads, when `GET /api/auth/youtube/status` returns `connected=false`, then region `[B]` renders the `not-connected` state (Connect Google Account button), region `[D]` is in the `disabled` state, and regions `[G]`, `[H]`, `[I]` show no upload activity.
- Given the 04-upload-result screen loads, when `GET /api/auth/youtube/status` returns `connected=true`, then region `[B]` renders the `connected` state (email + Disconnect button) and region `[D]` is in the `enabled` state.
- Given the React router loads `{FRONTEND_URL}/auth/callback?status=connected`, when the component mounts, then it re-fetches `GET /api/auth/youtube/status` and transitions region `[B]` to `connected`.
- Given the user clicks Upload and `POST /api/upload` returns `202`, when polling `GET /api/upload/{upload_id}/status`, then region `[G]` displays an active progress bar reflecting `progress_pct` and region `[D]` is in the `loading` state.
- Given `GET /api/upload/{upload_id}/status` returns `status=success`, when the UI processes the response, then region `[H]` becomes visible with the `youtube_url` link, region `[I]` remains hidden, and region `[G]` shows a completed progress bar.
- Given `GET /api/upload/{upload_id}/status` returns `status=failed`, when the UI processes the response, then region `[I]` becomes visible with `error_message` and a Retry button, and region `[H]` remains hidden.
- Given any required state (`idle`, `uploading`, `done`, `error`, `connected`, `not-connected`, `disabled`, `enabled`, `loading`, `hidden`, `visible`, `loaded`) renders across regions `[A]`–`[I]` of screen `04-upload-result`, when the component renders, then only tokens from `.aah/architecture/design-spec.yaml` (`tokens.color`, `tokens.type`, `tokens.spacing`, `tokens.radius`) are applied — no ad hoc hex values or raw pixel sizes outside those token definitions.

## Layers
- api
- db
- ui

## Dependencies
- F-MOD-003

## API Contracts

```yaml
produces:
  - operation_id: initiate_youtube_oauth
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthInitiateResponse

  - operation_id: youtube_oauth_callback
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: null

  - operation_id: get_youtube_auth_status
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthStatusResponse

  - operation_id: disconnect_youtube
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: OAuthStatusResponse

  - operation_id: start_upload
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: UploadRequest
    response_schema: UploadJobResponse

  - operation_id: get_upload_status
    schema_file: schema/MOD-004-api-schema.yaml
    request_schema: null
    response_schema: UploadJobResponse
```

## Required Env Variables
- DATABASE_URL — SQLite connection string
- GOOGLE_CLIENT_ID — Google OAuth 2.0 client ID
- GOOGLE_CLIENT_SECRET — Google OAuth 2.0 client secret
- OAUTH_TOKEN_FILE — Path to encrypted OAuth refresh token file
- FRONTEND_URL — React SPA base URL for OAuth callback redirect

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_004.py -v
- test_paths:
  - backend/tests/test_f_mod_004.py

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
