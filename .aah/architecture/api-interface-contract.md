# API / Interface Contract

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod

One doc covers all modules. Detailed per-module OpenAPI 3.1 contracts live in `.aah/architecture/schema/MOD-NNN-api-schema.yaml`.

---

## MOD-001 — Video Ingestion

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/ingest/url` | POST | Download public Instagram Reel by URL via yt-dlp | none (localhost) | planned |
| `/api/ingest/upload` | POST | Accept direct video file upload (multipart) | none (localhost) | planned |
| `/api/ingest/{ingest_id}/status` | GET | Poll ingestion job status | none (localhost) | planned |

### 2. Request / Response Contracts

#### POST /api/ingest/url

**Request**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `url` | string | yes | Must be https://www.instagram.com/reel/* or https://instagram.com/reel/*. Deny private IPs. |

**Response (202)**

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Ingest job identifier |
| `source_type` | string | Always `"url"` |
| `status` | string | `pending` → `downloading` → `validating` → `ready` \| `error` |
| `duration_s` | integer | Video duration in seconds (set when `status=ready`) |
| `error_message` | string | Set when `status=error` |

**Response (error)**

```json
{"error": "INVALID_URL", "message": "URL must be a public instagram.com Reel", "details": {}}
```

#### POST /api/ingest/upload

**Request** — multipart/form-data

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `file` | binary | yes | MIME type must be video/*. Max 500MB. |

**Response (202)** — same shape as IngestJobResponse above, `source_type="file"`.

#### GET /api/ingest/{ingest_id}/status

**Response (200)** — IngestJobResponse (same shape). Returns current status and duration once ready.

---

## MOD-002 — Video Processing

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/process/{ingest_id}` | POST | Start FFmpeg pipeline (9:16 blurred pillarbox, trim, H.264) | none | planned |
| `/api/process/{process_id}/status` | GET | Poll processing job status | none | planned |

### 2. Request / Response Contracts

#### POST /api/process/{ingest_id}

**Request (optional body)**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `trim_start` | integer | no | Seconds from start. Default 0. |
| `trim_end` | integer | no | Must be `trim_start + ≤60`. |

**Response (202)**

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Process job UUID |
| `ingest_id` | string | Parent ingest job UUID |
| `status` | string | `pending` → `converting` → `done` \| `error` |
| `output_path` | string | Local path to processed MP4 (set when done) |
| `thumbnail_url` | string | URL to preview thumbnail (set when done) |
| `error_message` | string | Set when status=error |

---

## MOD-003 — AI Metadata Generation

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/metadata/generate` | POST | Generate AI metadata from video frames via Gemini | none | planned |
| `/api/metadata/{metadata_id}` | GET | Retrieve saved metadata draft | none | planned |
| `/api/metadata/{metadata_id}` | PUT | Save user edits to metadata draft | none | planned |

### 2. Request / Response Contracts

#### POST /api/metadata/generate

**Request**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `process_id` | string (UUID) | yes | Must reference a completed process_jobs record |
| `niche_hint` | string | no | Optional topic hint to improve AI accuracy |

**Response (202)** — MetadataJobAccepted

| Field | Type | Description |
|-------|------|-------------|
| `metadata_id` | string | UUID of the new metadata draft. Poll `GET /api/metadata/{metadata_id}` until `status != generating`. |
| `status` | string | Always `generating` on 202 |

Poll `GET /api/metadata/{metadata_id}` — when `status=ready` the full metadata fields are populated. On Gemini failure, `status=ready` with empty fields and `ai_generated=false`.

**Metadata draft fields (from GET /api/metadata/{id})**

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Metadata draft UUID |
| `process_id` | string | Parent process job UUID |
| `status` | string | `generating`, `ready`, `error` |
| `niche` | string | Detected or user-provided niche |
| `title` | string | AI-generated or empty |
| `description` | string | AI-generated or empty |
| `hashtags` | string | Comma-separated hashtags |
| `keywords` | string | Comma-separated keywords |
| `category` | string | YouTube category |
| `ai_generated` | boolean | `true` if Gemini succeeded; `false` if fallback/manual |

#### PUT /api/metadata/{metadata_id}

**Request** — UpdateMetadataRequest (any subset of: niche, title, description, hashtags, keywords, category)

**Response (200)** — MetadataDraftResponse (updated).

---

## MOD-004 — YouTube OAuth & Upload

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/auth/youtube` | GET | Initiate OAuth 2.0 browser consent flow | none | planned |
| `/api/auth/youtube/callback` | GET | OAuth callback — exchange code for refresh token | none | planned |
| `/api/auth/youtube/status` | GET | Check whether a valid Google token exists | none | planned |
| `/api/auth/youtube` | DELETE | Revoke and delete stored OAuth refresh token | none | planned |
| `/api/upload` | POST | Upload processed video to YouTube as a Short | none | planned |
| `/api/upload/{upload_id}/status` | GET | Poll YouTube upload job status | none | planned |

### 2. Request / Response Contracts

#### GET /api/auth/youtube

**Response (200)**

| Field | Type | Description |
|-------|------|-------------|
| `redirect_url` | string | Google OAuth consent page URL |

#### GET /api/auth/youtube/callback

**Query params:** `code` (required), `state` (optional)

**Response (302)** — Returns 302 redirect to `http://localhost:5173/auth/callback?status=connected` — not a JSON response. The browser follows the redirect back to the React SPA, which then calls `GET /api/auth/youtube/status` to retrieve the connected state and email.

#### GET /api/auth/youtube/status

**Response (200)**

| Field | Type | Description |
|-------|------|-------------|
| `connected` | boolean | Whether a valid encrypted refresh token exists |
| `email` | string | Connected Google account email (when connected=true) |

#### POST /api/upload

**Request**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `metadata_id` | string (UUID) | yes | Must reference a confirmed metadata_drafts record |

**Response (202)** — UploadJobResponse

| Field | Type | Description |
|-------|------|-------------|
| `id` | string | Upload job UUID |
| `metadata_id` | string | Metadata draft UUID |
| `status` | string | `pending` → `uploading` → `success` \| `failed` |
| `youtube_video_id` | string | YouTube video ID (set on success) |
| `youtube_url` | string | Full YouTube Shorts URL (set on success) |
| `progress_pct` | integer | 0–100 upload progress (set during uploading) |
| `error_message` | string | Set on failure |

---

## MOD-005 — Upload History

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/history` | GET | Paginated, filterable upload history | none | planned |

### 2. Request / Response Contracts

#### GET /api/history

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `status` | string | — | Filter: pending, uploading, success, failed |
| `sort` | string | newest | `newest` or `oldest` |
| `page` | integer | 1 | Page number (1-indexed) |
| `per_page` | integer | 20 | Items per page (max 100) |

**Response (200)** — HistoryListResponse

| Field | Type | Description |
|-------|------|-------------|
| `items` | array | List of HistoryItem |
| `total` | integer | Total matching records |
| `page` | integer | Current page |
| `per_page` | integer | Items per page |
| `total_pages` | integer | Total pages |

**HistoryItem fields:** `id`, `title` (from metadata_drafts), `status`, `youtube_url`, `created_at`.

---

## MOD-006 — Settings & Secrets

### 1. Endpoint Inventory

| Endpoint | Method | Purpose | Auth | Status |
|----------|--------|---------|------|--------|
| `/api/settings` | GET | Fetch current settings (keys masked) | none | planned |
| `/api/settings/gemini-key` | PUT | Encrypt and store Gemini API key | none | planned |

### 2. Request / Response Contracts

#### PUT /api/settings/gemini-key

**Request**

| Field | Type | Required | Validation |
|-------|------|----------|------------|
| `key` | string | yes | Any Google key format (e.g. `AIzaSy…`, `AQ.…`); no spaces, 8–512 chars. Encrypted before storage. |

**Response (200)** — SettingsResponse

| Field | Type | Description |
|-------|------|-------------|
| `gemini_key_set` | boolean | Whether a key is saved |
| `gemini_key_masked` | string | Last 4 chars masked, e.g. `...X4aB` |

---

## 3. Auth (All Modules)

InstaYT is a single-user local tool running entirely on `localhost`. There is **no inbound API authentication middleware** — all endpoints are accessible only within the Docker network (backend container) or from the localhost browser.

| Aspect | Value |
|--------|-------|
| Inbound auth | None — localhost only, single user |
| Outbound auth (YouTube) | OAuth 2.0 Bearer token (refresh → access token exchange per request) |
| Outbound auth (Gemini) | API key in Authorization header (encrypted at rest, decrypted per request) |
| YouTube OAuth scopes | `https://www.googleapis.com/auth/youtube.upload` |
| OAuth token file path | Controlled by `OAUTH_TOKEN_FILE` env var. Required at startup — `config/env_check.py` fails with `ERR_CDR_78_EX_CONFIG` if unset. |

---

## 4. Versioning & Rate Limits

| Aspect | Strategy |
|--------|----------|
| Versioning | No URL versioning. Implicit v1. Breaking changes require coordinated backend + frontend update (same Docker Compose deploy). |
| Current version | 1.0.0 |
| Deprecation policy | N/A — single-user local tool; no external consumers |
| Rate limit (inbound) | None — localhost only |
| FFmpeg timeout | 5 minutes per job (configurable via env var) |
| Gemini API timeout | 60 seconds per request |
| YouTube upload timeout | No fixed timeout — resumable upload; network-speed-bound |

---

## 5. SLA

| Endpoint | Availability | Latency (P50) | Latency (P99) | Timeout |
|----------|-------------|---------------|---------------|---------|
| `GET /health` | tied to host uptime | <50ms | <100ms | 5s |
| `POST /api/ingest/url` | tied to host uptime | <500ms (API response; download async) | <1s | 120s (yt-dlp subprocess) |
| `POST /api/process/{id}` | tied to host uptime | <200ms (job accepted; FFmpeg async) | <500ms | 300s (FFmpeg subprocess) |
| `POST /api/metadata/generate` | tied to host uptime | <5s (Gemini round-trip) | <30s | 60s (Gemini SDK timeout) |
| `POST /api/upload` | tied to host uptime + YouTube API | <1s (job accepted; upload async) | <2s | No fixed timeout (resumable) |
| `GET /api/history` | tied to host uptime | <100ms | <500ms | 10s |
| All settings endpoints | tied to host uptime | <100ms | <200ms | 5s |

---

## Provenance

| Section | Origin | Source |
|---------|--------|--------|
| Endpoint Inventory (all modules) | Inherited | `module-map.yaml` (api layer per module), `design-spec.yaml` (screens[].regions[].data) |
| Request / Response Contracts | Authored | Architecture phase — derived from module-map.yaml api/db layers and wireframe data seams |
| Auth | Inherited | `decision-registry.yaml → cloud-vs-local, youtube-oauth-flow` |
| Versioning & Rate Limits | Authored | Architecture phase — local tool constraints |
| SLA | Authored | Architecture phase — local tool latency estimates based on typical operation costs |
