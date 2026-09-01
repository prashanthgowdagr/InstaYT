# Data Model Architecture

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod
**Scope:** Hybrid (shared-core global + per-module extensions)

---

## 1. Shared Core

InstaYT is a single-user monolith with a strictly linear data flow: `ingest_jobs → process_jobs → metadata_drafts → uploads`. There is no true shared-core entity written by multiple modules simultaneously — each table is owned by exactly one module. However, `ingest_jobs` acts as the root anchor: all downstream tables reference it transitively via foreign key chain.

### Entity Catalog — Shared Root

| Entity | Owner Module | Consumers | Key Fields | Volume |
|--------|-------------|-----------|-----------|--------|
| `ingest_jobs` | MOD-001 | MOD-002, MOD-003 (via process_jobs), MOD-004 (via metadata_drafts), MOD-005 | id, status, file_path, duration_s | Low — one row per video session |

### Relationships

All tables are connected through a single linear chain. `process_jobs` references `ingest_jobs`; `metadata_drafts` references `process_jobs`; `uploads` references `metadata_drafts`. `app_settings` is standalone (key-value store).

---

## 2. Per-Module Extensions

### MOD-001 — Video Ingestion

| Entity | Key Fields | Relationships | Volume |
|--------|-----------|---------------|--------|
| `ingest_jobs` | id (UUID PK), source_type (ENUM: url, file), source_url (TEXT nullable), file_path (TEXT), duration_s (INTEGER nullable), status (ENUM: pending, downloading, validating, ready, error), error_message (TEXT nullable), created_at (DATETIME) | Root — referenced by process_jobs | Low (one row per session) |

### MOD-002 — Video Processing

| Entity | Key Fields | Relationships | Volume |
|--------|-----------|---------------|--------|
| `process_jobs` | id (UUID PK), ingest_id (UUID FK → ingest_jobs), trim_start (INTEGER default 0), trim_end (INTEGER nullable), output_path (TEXT nullable), thumbnail_path (TEXT nullable), status (ENUM: pending, converting, done, error), created_at (DATETIME) | Belongs to ingest_jobs (1:1); referenced by metadata_drafts | Low |

### MOD-003 — AI Metadata Generation

| Entity | Key Fields | Relationships | Volume |
|--------|-----------|---------------|--------|
| `metadata_drafts` | id (UUID PK), process_id (UUID FK → process_jobs), niche (TEXT), title (TEXT), description (TEXT), hashtags (TEXT — comma-separated), keywords (TEXT — comma-separated), category (TEXT), ai_generated (BOOLEAN), created_at (DATETIME) | Belongs to process_jobs (1:1); referenced by uploads | Low |

### MOD-004 — YouTube OAuth & Upload

| Entity | Key Fields | Relationships | Volume |
|--------|-----------|---------------|--------|
| `uploads` | id (UUID PK), metadata_id (UUID FK → metadata_drafts), youtube_video_id (TEXT nullable), youtube_url (TEXT nullable), status (ENUM: pending, uploading, success, failed), error_message (TEXT nullable), created_at (DATETIME), updated_at (DATETIME) | Belongs to metadata_drafts (1:1) | Grows over time — history records |
| OAuth refresh token | Encrypted file on local filesystem (not in DB). Machine-derived AES key. File path configured via `OAUTH_TOKEN_FILE` env var (required; validated by `config/env_check.py` at startup). | — | Single file |

### MOD-005 — Upload History Dashboard

No own tables. Reads from `uploads` (JOINed with `metadata_drafts` for title field) via `GET /api/history`.

### MOD-006 — Settings & Secrets

| Entity | Key Fields | Relationships | Volume |
|--------|-----------|---------------|--------|
| `app_settings` | key (TEXT PK), value_encrypted (TEXT), created_at (DATETIME), updated_at (DATETIME) | Standalone. Current keys: `gemini_api_key`. | Small — 1–5 rows |

---

## 3. ERD

```mermaid
erDiagram
    INGEST_JOBS ||--|| PROCESS_JOBS : "processed by"
    PROCESS_JOBS ||--|| METADATA_DRAFTS : "generates"
    METADATA_DRAFTS ||--|| UPLOADS : "uploaded as"
    INGEST_JOBS {
        uuid id PK
        string source_type "url or file"
        string source_url
        string file_path
        int duration_s
        string status "pending downloading validating ready error"
        string error_message
        datetime created_at
    }
    PROCESS_JOBS {
        uuid id PK
        uuid ingest_id FK
        int trim_start
        int trim_end
        string output_path
        string thumbnail_path
        string status "pending converting done error"
        datetime created_at
    }
    METADATA_DRAFTS {
        uuid id PK
        uuid process_id FK
        string niche
        string title
        string description
        string hashtags
        string keywords
        string category
        bool ai_generated
        datetime created_at
    }
    UPLOADS {
        uuid id PK
        uuid metadata_id FK
        string youtube_video_id
        string youtube_url
        string status "pending uploading success failed"
        string error_message
        datetime created_at
        datetime updated_at
    }
    APP_SETTINGS {
        string key PK
        string value_encrypted
        datetime created_at
        datetime updated_at
    }
```

---

## 4. Storage & Access Patterns

| Entity/Group | Storage Technology | Access Pattern | Indexing | Caching |
|-------------|-------------------|----------------|----------|---------|
| `ingest_jobs` | SQLite | Write-once on ingest start, updated twice (validating, ready/error), read by id | PK (id) | None |
| `process_jobs` | SQLite | Write-once on process start, updated once (done/error), polled by id | PK (id), FK (ingest_id) | None |
| `metadata_drafts` | SQLite | Write-once on generate, updated on user edit, read by id | PK (id), FK (process_id) | None |
| `uploads` | SQLite | Write-once on upload start, updated on status change; read-heavy for history list | PK (id), FK (metadata_id), status (for filter queries) | None |
| `app_settings` | SQLite | Written once per key (Gemini API key save); read on every metadata generate request | PK (key) | In-process (single-request lifetime) |
| OAuth refresh token | Encrypted local file (path = `OAUTH_TOKEN_FILE` env var) | Write on OAuth callback, read on every upload; deleted on disconnect | — | In-process (per-request decrypt) |

---

## 5. Migrations & Retention

### Migration Strategy

| Aspect | Approach |
|--------|----------|
| Tool | Alembic (Python) |
| Versioning | Sequential integer versions |
| Rollback | Not supported (SQLite ALTER TABLE limitations); forward-only |
| Zero-downtime | N/A — single-user local tool; app is stopped before migration |

### Data Retention

| Entity | Retention Period | Archive Strategy | Purge Trigger |
|--------|-----------------|------------------|---------------|
| `ingest_jobs` | Indefinite | None | Manual DB deletion |
| `process_jobs` | Indefinite | None | Manual DB deletion |
| Temp video files (ingest + process output) | Deleted after successful upload | Cleanup job in upload completion handler | Upload status = success |
| `metadata_drafts` | Indefinite | None | Manual DB deletion |
| `uploads` | Indefinite | Personal log — kept for history dashboard | Manual DB deletion |
| `app_settings` | Indefinite | None | User action (Gemini key replaced) |

---

## 6. Schema Evolution

| Change Type | Policy | Communication |
|-------------|--------|---------------|
| Additive (new column/table) | Add via Alembic migration with `nullable=True` or `server_default`. No data backfill needed for optional fields. | Release notes in changelog |
| Breaking (rename/remove) | Requires manual migration script. SQLite does not support column rename natively (requires recreate-and-copy). | Manual — personal tool, single user |
| Data backfill | Ad-hoc Python script using SQLAlchemy session. No automated backfill pipeline. | Manual — personal tool |

---

## Provenance

| Section | Origin | Source |
|---------|--------|--------|
| Shared Core | Authored | Architecture phase — derived from `module-map.yaml` (db layers) and linear workflow analysis |
| Per-Module Extensions | Inherited | `module-map.yaml` (db layer per module) |
| ERD | Authored | Architecture phase — entities and FK chains derived from module-map.yaml db layers |
| Storage & Access Patterns | Inherited + Authored | `decision-registry.yaml → local-db-choice`; access patterns derived from module workflows |
| Migrations & Retention | Inherited + Authored | `decision-registry.yaml → local-db-choice`; retention policy derived from single-user tool constraints and discuss-prd.md |
| Schema Evolution | Authored | Architecture phase — SQLite constraints and personal-tool simplification decisions |
