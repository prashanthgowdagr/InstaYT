# Application Flow

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod

One doc covers all modules. Sections §1–§8 repeat per module under a `## MOD-NNN — Module Name` heading.

---

## MOD-001 — Video Ingestion

### 1. Flow Summary

The user pastes a public Instagram Reel URL or uploads a local video file. The FastAPI backend either delegates to yt-dlp for download or accepts a multipart upload, validates the file format and duration, writes an `ingest_jobs` record to SQLite, and returns an ingest job ID with status. The React frontend polls until `status=ready` then advances the user to the Process step.

### 2. Sequence Diagram — Happy Path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant YDL as "yt-dlp"
    participant DB as SQLite

    U->>FE: Paste Instagram Reel URL
    FE->>API: POST /api/ingest/url {url}
    API->>DB: INSERT ingest_jobs (status=pending)
    API->>YDL: Download public Reel
    activate YDL
    YDL-->>API: Video file downloaded
    deactivate YDL
    API->>API: Validate format and duration
    API->>DB: UPDATE ingest_jobs (status=ready, file_path, duration_s)
    API-->>FE: {id, status: ready, duration_s}
    FE-->>U: Show ready status, advance to Process step
```

### 3. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User action |
| Entry point | UI: 01-ingest screen (URL paste or file dropzone) → `POST /api/ingest/url` or `POST /api/ingest/upload` |
| Actor | App User |
| Preconditions | None — entry screen requires no prior state |

### 4. Step-by-Step Flow

| Step | Layer | Action | Input | Output | Error Case |
|------|-------|--------|-------|--------|------------|
| 1 | UI | User pastes Instagram URL and clicks Submit | URL string | — | — |
| 2 | API | Validate URL scheme and domain (instagram.com) | URL | Validation pass/fail | 422 if invalid domain or private IP |
| 3 | DB | INSERT ingest_jobs (status=pending, source_url) | — | ingest_id | DB write error |
| 4 | API | Invoke yt-dlp to download public Reel | URL | Downloaded video file path | yt-dlp error → status=error |
| 5 | API | Validate file: MIME type (video/*), duration | File | duration_s | 422 if unsupported type |
| 6 | DB | UPDATE ingest_jobs (status=ready, file_path, duration_s) | ingest_id | — | — |
| 7 | API | Return IngestJobResponse | — | {id, status, duration_s} | — |
| 8 | UI | Poll GET /api/ingest/{id}/status until ready | ingest_id | status | Timeout after 2 min |
| 9 | UI | Advance to Process step | duration_s | — | — |

### 5. Data Touched

| Entity | Operation | Layer | Ownership |
|--------|-----------|-------|-----------|
| `ingest_jobs` | Create, Update | API → DB | MOD-001 |
| Video temp file | Create | API (filesystem) | MOD-001 |

### 6. Integration Points

| Target | Direction | Protocol | Contract Reference |
|--------|-----------|----------|--------------------|
| yt-dlp | Outbound (subprocess) | POSIX subprocess / HTTPS for download | `module-map.yaml MOD-001 api layer` |
| SQLite (ingest_jobs) | Write | SQLAlchemy ORM | `data-model.md §2 MOD-001` |

### 7. Error & Edge Cases

| Scenario | Detection | Recovery | User Feedback |
|----------|-----------|----------|---------------|
| Non-Instagram URL | URL scheme validation | Return 422 | "URL must be a public instagram.com Reel" |
| yt-dlp download failure (private/deleted Reel) | yt-dlp exit code non-zero | Mark ingest_jobs status=error | Error banner with message from yt-dlp stderr |
| Unsupported video MIME type | Python-magic check post-download | Mark status=error | "Downloaded file is not a supported video format" |
| Local file upload exceeds 500MB | File size check before write | Return 422 | "File exceeds 500MB limit" |
| Download timeout (yt-dlp) | 120s subprocess timeout | Mark status=error | "Download timed out — check your connection" |

### 8. State & Idempotency

`ingest_jobs` status transitions: `pending → downloading → validating → ready | error`. Each transition is idempotent — re-posting the same URL creates a new ingest job rather than overwriting an existing one (no deduplication by URL).

---

## MOD-002 — Video Processing & Trim UI

### 1. Flow Summary

The user optionally sets trim start/end points (shown only for source videos >60s), then clicks Process. The FastAPI backend runs an FFmpeg pipeline: applies the trim, converts to 9:16 aspect ratio with a blurred-background pillarbox, encodes as H.264 1080×1920, and writes the output MP4. The frontend polls for completion and shows a thumbnail preview on success before advancing to the Metadata step.

### 2. Sequence Diagram — Happy Path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant FF as FFmpeg
    participant DB as SQLite

    U->>FE: Set trim points (if source > 60s), click Process
    FE->>API: POST /api/process/{id} {trim_start, trim_end}
    API->>DB: INSERT process_jobs (status=converting)
    API->>FF: Run FFmpeg pipeline (9:16 blurred pillarbox, trim, H.264)
    activate FF
    FF-->>API: Output MP4 written
    deactivate FF
    API->>DB: UPDATE process_jobs (status=done, output_path)
    API-->>FE: {status: done, output_path}
    FE-->>U: Show thumbnail preview, advance to Metadata step
```

### 3. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User action |
| Entry point | UI: 02-processing screen → `POST /api/process/{ingest_id}` |
| Actor | App User |
| Preconditions | `ingest_jobs.status = ready` (MOD-001 complete) |

### 4. Step-by-Step Flow

| Step | Layer | Action | Input | Output | Error Case |
|------|-------|--------|-------|--------|------------|
| 1 | UI | Show trim sliders if `duration_s > 60` | duration_s | trim_start, trim_end | — |
| 2 | UI | User clicks Process | trim params | — | — |
| 3 | API | Validate trim window (end - start ≤ 60s, end > start) | trim_start, trim_end | Validation pass | 422 if invalid trim |
| 4 | DB | INSERT process_jobs (status=converting, trim params) | ingest_id | process_id | — |
| 5 | API | Run FFmpeg: trim → scale 9:16 blurred pillarbox → H.264 1080×1920 | input file path, trim params | output MP4 path | FFmpeg exit code non-zero → status=error |
| 6 | API | Extract thumbnail frame at 1s | output MP4 | thumbnail image | Non-fatal — omit thumbnail |
| 7 | DB | UPDATE process_jobs (status=done, output_path, thumbnail_url) | process_id | — | — |
| 8 | UI | Poll GET /api/process/{id}/status | process_id | status | Timeout after 10 min |
| 9 | UI | Show thumbnail preview, advance to Metadata | — | — | — |

### 5. Data Touched

| Entity | Operation | Layer | Ownership |
|--------|-----------|-------|-----------|
| `process_jobs` | Create, Update | API → DB | MOD-002 |
| `ingest_jobs` | Read (file_path) | API → DB | Shared (MOD-001) |
| Output video file | Create | API (filesystem) | MOD-002 |
| Thumbnail image | Create | API (filesystem) | MOD-002 |

### 6. Integration Points

| Target | Direction | Protocol | Contract Reference |
|--------|-----------|----------|--------------------|
| FFmpeg | Outbound (subprocess) | POSIX subprocess | `module-map.yaml MOD-002 api layer` |
| SQLite (process_jobs) | Write | SQLAlchemy ORM | `data-model.md §2 MOD-002` |

### 7. Error & Edge Cases

| Scenario | Detection | Recovery | User Feedback |
|----------|-----------|----------|---------------|
| FFmpeg conversion failure | Non-zero exit code | Mark status=error, log stderr | "Processing failed — FFmpeg error: <detail>" |
| Trim window exceeds 60s | Validation in API | 422 | "Trim window must be 60 seconds or less" |
| Source file missing (temp file deleted) | File existence check | 404 / error | "Source video not found — please re-ingest" |
| Output disk full | FFmpeg write error | status=error | "Disk full — free space and retry" |

### 8. State & Idempotency

`process_jobs` status transitions: `pending → converting → done | error`. Submitting a duplicate trim request creates a new `process_jobs` row rather than overwriting. Downstream steps reference the process_id explicitly, so multiple attempts are safe.

---

## MOD-003 — AI Metadata Generation & Editor

### 1. Flow Summary

The user clicks Generate Metadata. The backend reads the processed video's output path from SQLite, decrypts the Gemini API key from `app_settings`, extracts thumbnail frames via FFmpeg, and sends them to the Google Gemini API (free tier) with an optional user-provided niche hint. Gemini returns title, description, hashtags, keywords, category, and a detected niche. The result is stored in `metadata_drafts` and returned to the React form for editing. On Gemini failure, an empty draft is created so the user can enter metadata manually.

### 2. Sequence Diagram — Happy Path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant GEM as Gemini API
    participant DB as SQLite

    U->>FE: Click Generate Metadata
    FE->>API: POST /api/metadata/generate {process_id, niche_hint}
    API->>DB: Read process_jobs (output_path)
    API->>DB: Read app_settings (gemini_api_key, decrypt)
    API->>API: Extract frames from video (ffmpeg thumbnail)
    API->>GEM: Send frames + niche hint for analysis
    activate GEM
    GEM-->>API: title, description, hashtags, keywords, category, niche
    deactivate GEM
    API->>DB: INSERT metadata_drafts (ai_generated=true, status=generating)
    API-->>FE: 202 {metadata_id, status: generating}
    loop Poll until status != generating
        FE->>API: GET /api/metadata/{metadata_id}
        API-->>FE: {status: ready, ...metadata fields}
    end
    FE-->>U: Show pre-filled editable metadata form

    alt Gemini API failure
        GEM-->>API: Error response
        API->>DB: INSERT metadata_drafts (ai_generated=false, status=ready, empty fields)
        API-->>FE: 202 {metadata_id, status: generating}
        Note over FE,API: Poll resolves to status=ready with empty fields
        FE-->>U: Show empty form with warning banner
    end
```

### 3. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User action |
| Entry point | UI: 03-metadata-editor screen → `POST /api/metadata/generate` |
| Actor | App User |
| Preconditions | `process_jobs.status = done` (MOD-002 complete); Gemini API key saved in `app_settings` (MOD-006) — soft precondition, graceful failure if absent |

### 4. Step-by-Step Flow

| Step | Layer | Action | Input | Output | Error Case |
|------|-------|--------|-------|--------|------------|
| 1 | UI | User optionally edits niche hint field, clicks Generate | niche_hint (optional) | — | — |
| 2 | API | Look up process_jobs record | process_id | output_path | 404 if not found |
| 3 | DB | Read app_settings (gemini_api_key), decrypt | — | Plaintext Gemini key | Key not set → proceed without key (Gemini call will fail gracefully) |
| 4 | API | Extract frames from processed video | output_path | Frame images | FFmpeg error → non-fatal, send video path only |
| 5 | API | Call Gemini API with frames + niche_hint | Frame images, niche_hint | title, description, hashtags, keywords, category, niche | API error → fallback to empty draft |
| 6 | DB | INSERT metadata_drafts (ai_generated=true, populated fields) | metadata | metadata_id | — |
| 7 | API | Return MetadataDraftResponse | — | metadata object | — |
| 8 | UI | Render editable metadata form pre-filled | metadata | — | — |
| 9 | UI | User edits fields, clicks Confirm → PUT /api/metadata/{id} | edited fields | Updated draft | — |

### 5. Data Touched

| Entity | Operation | Layer | Ownership |
|--------|-----------|-------|-----------|
| `process_jobs` | Read | API → DB | Shared (MOD-002) |
| `app_settings` | Read (Gemini key) | API → DB | MOD-006 |
| `metadata_drafts` | Create, Update | API → DB | MOD-003 |

### 6. Integration Points

| Target | Direction | Protocol | Contract Reference |
|--------|-----------|----------|--------------------|
| Google Gemini API | Outbound | HTTPS / REST (google-generativeai SDK) | `module-map.yaml MOD-003 api layer` |
| SQLite (metadata_drafts) | Write | SQLAlchemy ORM | `data-model.md §2 MOD-003` |

### 7. Error & Edge Cases

| Scenario | Detection | Recovery | User Feedback |
|----------|-----------|----------|---------------|
| Gemini API key not saved | app_settings lookup returns null | Create empty draft (ai_generated=false) | Warning banner: "Add a Gemini API key in Settings to use AI generation" |
| Gemini API rate limit / error | HTTP 429 / 5xx from Gemini | Create empty draft (ai_generated=false) | Warning banner: "AI generation failed — fill in metadata manually" |
| Gemini returns malformed JSON | JSON parse error | Partial fill from parseable fields | "Some fields could not be extracted — please review" |
| Frames extraction failure | FFmpeg non-zero | Skip frames, send empty prompt to Gemini | Non-fatal; AI quality reduced |

### 8. State & Idempotency

Calling `POST /api/metadata/generate` multiple times for the same `process_id` creates a new `metadata_drafts` row each time (Regenerate pattern). The latest draft is used for upload. Previous drafts are retained in DB but not surfaced in UI.

---

## MOD-004 — YouTube OAuth & Upload

### 1. Flow Summary

The user connects their Google account via a one-time OAuth 2.0 browser consent flow. The encrypted refresh token is stored locally. On upload, the backend exchanges the refresh token for an access token, initiates a resumable YouTube Data API v3 upload with the confirmed metadata, and polls for progress. On success, the YouTube URL is shown. On failure, a manual retry button is presented.

### 2. Sequence Diagram — Happy Path

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant FE as React Frontend
    participant API as FastAPI Backend
    participant GOAUTH as "Google OAuth 2.0"
    participant YT as YouTube Data API v3
    participant DB as SQLite

    U->>FE: Click Connect Google Account
    FE->>API: GET /api/auth/youtube
    API-->>FE: Redirect URL to Google OAuth
    FE->>GOAUTH: Browser redirect for consent
    GOAUTH-->>FE: Callback with auth code
    FE->>API: GET /api/auth/youtube/callback {code}
    API->>GOAUTH: Exchange code for refresh token
    GOAUTH-->>API: refresh_token
    API->>API: Encrypt refresh token (machine-derived key)
    API->>API: Write encrypted token file
    API-->>FE: 302 redirect to http://localhost:5173/auth/callback?status=connected
    FE->>API: GET /api/auth/youtube/status
    API-->>FE: {connected: true, email}

    U->>FE: Review metadata summary, click Upload
    FE->>API: POST /api/upload {metadata_id}
    API->>DB: INSERT uploads (status=uploading)
    API->>API: Read + decrypt refresh token, get access token
    API->>YT: Resumable upload (video + metadata)
    activate YT
    YT-->>API: youtube_video_id, youtube_url
    deactivate YT
    API->>DB: UPDATE uploads (status=success, youtube_url)
    API-->>FE: {status: success, youtube_url}
    FE-->>U: Show YouTube link, success state

    alt Upload fails
        YT-->>API: API error
        API->>DB: UPDATE uploads (status=failed, error_message)
        API-->>FE: {status: failed, error_message}
        FE-->>U: Show error + Retry button
    end
```

### 3. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User action (two actions: OAuth connect, then Upload) |
| Entry point | UI: 04-upload-result screen → `GET /api/auth/youtube` (OAuth) / `POST /api/upload` (upload) |
| Actor | App User |
| Preconditions | `metadata_drafts` confirmed (MOD-003 complete); Google account connected |

### 4. Step-by-Step Flow

| Step | Layer | Action | Input | Output | Error Case |
|------|-------|--------|-------|--------|------------|
| 1 | UI | Check `GET /api/auth/youtube/status` on screen load | — | {connected, email} | — |
| 2 | UI | User clicks Connect → opens OAuth redirect in browser | — | auth_code (callback) | OAuth denied → not connected |
| 3 | API | Exchange auth_code for refresh_token with Google | code | refresh_token | Google error → 400 |
| 4 | API | Encrypt refresh_token, write to file | refresh_token | encrypted file | Filesystem error |
| 5 | UI | Upload button enabled (OAuth connected) | — | — | — |
| 6 | UI | User clicks Upload | metadata_id | — | — |
| 7 | DB | INSERT uploads (status=pending) | metadata_id | upload_id | — |
| 8 | API | Decrypt refresh_token, exchange for access_token | — | access_token | Token expired → re-auth prompt |
| 9 | API | Read process_jobs (output_path), read metadata_drafts | metadata_id | video_path, metadata | — |
| 10 | API | Start resumable YouTube upload | video file, metadata | upload session | YouTube API error |
| 11 | API | Poll / stream upload progress | — | progress_pct | Network error |
| 12 | DB | UPDATE uploads (status=success, youtube_video_id, youtube_url) | upload_id | — | — |
| 13 | UI | Show YouTube URL, success panel | — | — | — |

### 5. Data Touched

| Entity | Operation | Layer | Ownership |
|--------|-----------|-------|-----------|
| `uploads` | Create, Update | API → DB | MOD-004 |
| `metadata_drafts` | Read | API → DB | Shared (MOD-003) |
| `process_jobs` | Read (output_path) | API → DB | Shared (MOD-002) |
| OAuth token file | Create, Read, Delete | API (filesystem) | MOD-004 |

### 6. Integration Points

| Target | Direction | Protocol | Contract Reference |
|--------|-----------|----------|--------------------|
| Google OAuth 2.0 | Outbound | HTTPS / OAuth 2.0 authorization code flow | `module-map.yaml MOD-004 api layer` |
| YouTube Data API v3 | Outbound | HTTPS / REST resumable upload | `module-map.yaml MOD-004 api layer` |
| SQLite (uploads) | Write | SQLAlchemy ORM | `data-model.md §2 MOD-004` |

### 7. Error & Edge Cases

| Scenario | Detection | Recovery | User Feedback |
|----------|-----------|----------|---------------|
| OAuth consent denied by user | Google returns error in callback | Not connected state | "Google account not connected — click Connect to authorize" |
| Refresh token expired / revoked | YouTube API 401 | Clear token file, prompt reconnect | "Your Google session has expired — please reconnect" |
| YouTube quota exceeded | YouTube API 403 quotaExceeded | Mark upload failed | "YouTube daily upload quota exceeded — try tomorrow" |
| Upload network interruption | Resumable upload session timeout | Mark upload failed | "Upload failed — click Retry to resume" |
| Video file missing | File existence check before upload | 500 | "Processed video not found — please re-process" |

### 8. State & Idempotency

`uploads` status transitions: `pending → uploading → success | failed`. Manual retry creates a new `uploads` row; the previous failed row is retained for history. The YouTube resumable upload session is not reused across retries — a new session is initiated on each attempt.

---

## MOD-005 — Upload History Dashboard

### 1. Flow Summary

The user navigates to the History screen via the TopNav. The React frontend requests a paginated, filterable, sortable list of past uploads from `GET /api/history`. The backend JOINs `uploads` with `metadata_drafts` to return the video title alongside status. An empty state is shown when no history exists.

### 2. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User navigation |
| Entry point | TopNav History link → `/history` route → `GET /api/history` |
| Actor | App User |
| Preconditions | None — no prior module completion required to view history |

### 3. Step-by-Step Flow

| Step | Layer | Action | Input | Output |
|------|-------|--------|-------|--------|
| 1 | UI | Load history page | — | — |
| 2 | API | `GET /api/history?status=&sort=&page=&per_page=` | filter, sort, pagination params | Paginated HistoryListResponse |
| 3 | DB | SELECT uploads JOIN metadata_drafts ORDER BY created_at DESC | params | rows |
| 4 | UI | Render table (title, date, status badge, YouTube link) or empty state | rows | — |

### 4. Error & Edge Cases

| Scenario | Recovery | User Feedback |
|----------|----------|---------------|
| No uploads yet | Show empty state component | "Your upload history will appear here after you publish your first YouTube Short" |
| DB read error | 500 | Error banner |

---

## MOD-006 — Settings & Secrets

### 1. Flow Summary

The user navigates to Settings, pastes their Gemini API key, and clicks Save. The backend encrypts the key with the machine-derived AES key and writes it to `app_settings`. The page also shows the connected Google OAuth account status. The user can disconnect their Google account from this page.

### 2. Trigger & Entry Point

| Attribute | Value |
|-----------|-------|
| Trigger type | User navigation + form action |
| Entry point | TopNav Settings link → `GET /api/settings` (load), `PUT /api/settings/gemini-key` (save) |
| Actor | App User |
| Preconditions | None |

### 3. Step-by-Step Flow

| Step | Layer | Action | Input | Output |
|------|-------|--------|-------|--------|
| 1 | UI | Load settings page | — | SettingsResponse (gemini_key_set, masked key) |
| 2 | UI | User pastes Gemini key, clicks Save | plaintext key | — |
| 3 | API | Validate key shape (no spaces, 8–512 chars) | key | Validation pass/fail |
| 4 | API | Encrypt key with machine-derived AES key | plaintext key | ciphertext |
| 5 | DB | UPSERT app_settings (key='gemini_api_key', value_encrypted) | ciphertext | — |
| 6 | API | Return SettingsResponse (gemini_key_set=true, masked key) | — | Response |

### 4. Error & Edge Cases

| Scenario | Recovery | User Feedback |
|----------|----------|---------------|
| Invalid key format | 422 | "API key looks invalid: it must be a single token without spaces" |
| Encryption failure | 500 | "Failed to save key — please retry" |

---

## Provenance

| Section | Origin | Source |
|---------|--------|--------|
| MOD-001 Flow Summary | Inherited | `module-map.yaml MOD-001`, `discuss-prd.md` (user story: ingest URL/file) |
| MOD-001 Sequence Diagram | Authored | Architecture phase — derived from module-map.yaml api/db layers |
| MOD-001 Steps | Inherited + Authored | `module-map.yaml MOD-001 api layer`; error cases from `decision-registry.yaml → instagram-access-scope` |
| MOD-002 Flow Summary | Inherited | `module-map.yaml MOD-002`, `decision-registry.yaml → video-duration-handling, video-crop-strategy` |
| MOD-002 Sequence Diagram | Authored | Architecture phase |
| MOD-003 Flow Summary | Inherited | `module-map.yaml MOD-003`, `decision-registry.yaml → llm-provider, niche-detection-method, metadata-outputs, ai-failure-fallback` |
| MOD-003 Sequence Diagram | Authored | Architecture phase |
| MOD-004 Flow Summary | Inherited | `module-map.yaml MOD-004`, `decision-registry.yaml → youtube-oauth-flow, upload-retry-strategy` |
| MOD-004 Sequence Diagram | Authored | Architecture phase |
| MOD-005 Flow Summary | Inherited | `module-map.yaml MOD-005`, `decision-registry.yaml → upload-history-ui` |
| MOD-006 Flow Summary | Inherited | `module-map.yaml MOD-006`, `decision-registry.yaml → api-key-storage, encryption-key-management` |
| Screen → Backend Seams | Inherited | `design-spec.yaml` (screens[].regions[].data per screen) |
