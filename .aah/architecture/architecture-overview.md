# Architecture Overview

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod
**Scope:** Global (one per project)

---

## 1. System Context (C4 Level 1)

InstaYT is a local personal tool that runs entirely on the user's machine via Docker Compose. It accepts a public Instagram Reel URL or a local video file, converts it to YouTube Shorts spec via FFmpeg, generates AI-powered metadata via the Google Gemini API (free tier), and uploads the result to YouTube using OAuth 2.0.

### Context Diagram

```mermaid
C4Context
    title System Context - InstaYT
    Person(user, "App User", "Single personal user managing a YouTube channel")
    System(instayt, "InstaYT", "Local Docker Compose app converting Instagram Reels to YouTube Shorts with AI-generated metadata")
    System_Ext(instagram, "Instagram via yt-dlp", "Public Reel video source, downloaded by URL, no login required")
    System_Ext(youtube, "YouTube Data API v3", "Publishes video as a Short to the user channel")
    System_Ext(oauth, "Google OAuth 2.0", "Authenticates the YouTube account, one-time browser consent, encrypted refresh token")
    System_Ext(gemini, "Google Gemini API", "Free-tier AI generating title, description, hashtags, keywords and category from video frames")
    Rel(user, instayt, "Pastes URL or uploads video, reviews metadata, confirms upload", "Browser at localhost")
    Rel(instayt, instagram, "Downloads public Reel video", "yt-dlp over HTTPS")
    Rel(instayt, youtube, "Uploads Short with metadata", "REST API v3 over HTTPS")
    Rel(instayt, oauth, "Authenticates user", "OAuth 2.0 over HTTPS")
    Rel(instayt, gemini, "Generates metadata from video frames", "REST API over HTTPS")
```

### System Boundaries

| Boundary | Inside | Outside |
|----------|--------|---------|
| Local Docker Compose | FastAPI backend, React/Vite frontend, SQLite database, FFmpeg (bundled), machine-derived encryption key, encrypted token file | Instagram (public URLs via yt-dlp), YouTube Data API v3, Google OAuth 2.0, Google Gemini API (free tier) |

---

## 2. Architecture Style & Key Decisions

**Style:** Modular Monolith served via Docker Compose. Single repository, two containers (backend + frontend), single SQLite database. Modules are separated by Python API files and React page components — no inter-process messaging, no microservices.

| Decision | Chosen | Rationale | Registry Slug |
|----------|--------|-----------|---------------|
| Deployment target | Local Docker Compose | Personal tool, no cloud cost or maintenance | `decision-registry.yaml → cloud-vs-local` |
| Run command | `docker compose up` | Single command reproducible environment | `decision-registry.yaml → dev-run-approach` |
| FFmpeg | Bundled in Docker image | No host install required | `decision-registry.yaml → ffmpeg-dependency` |
| Database | SQLite | Single .db file, no server, personal use | `decision-registry.yaml → local-db-choice` |
| Encryption key | Machine-derived (hardware ID + salt) | No user friction, secrets tied to machine | `decision-registry.yaml → encryption-key-management` |
| Frontend component library | Tailwind CSS + shadcn/ui | Fast to build, accessible, no bloat | `decision-registry.yaml → ui-component-library` |

### Design Principles

1. **Offline-first at runtime** — no cloud service is required at startup; Gemini and YouTube are only called when the user actively requests them.
2. **Single-user simplicity** — no authentication wall, no multi-tenancy, no role model; the local user is the only actor.
3. **Secrets never in plaintext** — the machine-derived AES key encrypts the Gemini API key and the OAuth refresh token before any disk write; neither appears in logs.
4. **Fail gracefully on AI** — Gemini API failure degrades to an empty manual-entry metadata form; the upload workflow is never blocked by AI unavailability.
5. **One command to run** — `docker compose up` starts both containers; no host-level Python, Node, or FFmpeg install needed.

---

## 3. Backend / Frontend Split

| Layer | Technology | Responsibility |
|-------|-----------|----------------|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, React Router | 6-screen SPA: ingest, processing, metadata editor, upload, history, settings. Communicates with backend via REST/JSON. |
| Backend | Python 3.11, FastAPI, SQLAlchemy, Alembic, yt-dlp, FFmpeg (subprocess), google-generativeai SDK | REST API, video ingestion, FFmpeg pipeline, Gemini integration, OAuth 2.0 flow, YouTube upload, encrypted secret storage. |
| Data | SQLite 3, single `.db` file in Docker volume | Persistent store for ingest jobs, process jobs, metadata drafts, uploads, and app settings. |

---

## 4. Module Map & DAG

| Module | Name | Demo Criteria | Depends On |
|--------|------|---------------|------------|
| MOD-000 | Walking Skeleton | `docker compose up` starts cleanly; `GET /health` returns 200; React loads at localhost:5173 | — |
| MOD-001 | Video Ingestion | Paste public Instagram Reel URL → backend downloads it and shows 'ready' status | MOD-000 |
| MOD-002 | Video Processing & Trim UI | Upload >60s video → trim slider appears; confirm → returns 9:16 blurred-background MP4 ≤60s | MOD-001 |
| MOD-003 | AI Metadata Generation & Editor | Click Generate Metadata → Gemini detects niche, fills title/description/hashtags/keywords/category — all editable | MOD-002, MOD-006 |
| MOD-004 | YouTube OAuth & Upload | Connect Google Account (OAuth) → upload → video appears on YouTube channel as a Short | MOD-003 |
| MOD-005 | Upload History Dashboard | Navigate to History → paginated table of past uploads with status badges and YouTube links | MOD-004 |
| MOD-006 | Settings & Secrets | Navigate to Settings → save Gemini API key → key is masked and persists on reload | MOD-000 |

### Dependency Graph

```mermaid
graph TD
    MOD000["MOD-000\nWalking Skeleton"]
    MOD001["MOD-001\nVideo Ingestion"]
    MOD002["MOD-002\nVideo Processing"]
    MOD003["MOD-003\nAI Metadata"]
    MOD004["MOD-004\nYouTube Upload"]
    MOD005["MOD-005\nHistory Dashboard"]
    MOD006["MOD-006\nSettings and Secrets"]
    MOD000 --> MOD001
    MOD001 --> MOD002
    MOD002 --> MOD003
    MOD006 --> MOD003
    MOD003 --> MOD004
    MOD004 --> MOD005
    MOD000 --> MOD006
```

### Critical Path

**MOD-000 → MOD-001 → MOD-002 → MOD-003 → MOD-004 → MOD-005** — 6 modules deep. This is the full happy-path workflow; any blocked module in this chain stalls the next. MOD-006 is a parallel early dependency of MOD-003 (Gemini key must be saved before metadata generation can run).

---

## 5. Cross-Cutting Concerns

| Concern | Strategy | Owner (module) |
|---------|----------|----------------|
| Encryption | Machine-derived AES key (hardware ID + salt). `encryption_service.py` exposes `encrypt(plaintext) → ciphertext` and `decrypt(ciphertext) → plaintext` used by MOD-003 and MOD-004. | MOD-000 |
| Env validation | `config/env_check.py` reads all required env vars at FastAPI startup and raises `ERR_CDR_78_EX_CONFIG` with the full missing-vars list if any are absent. | MOD-000 |
| Error handling | FastAPI global exception handlers return `{"error": "<code>", "message": "<human>", "details": {}}`. React error boundaries catch render errors per page. | MOD-000 (shared handler), per-module for domain errors |
| Logging | Structured Python `logging` at `INFO` level in development. Log lines include module tag and operation context. Secrets are never logged. | All modules |
| Configuration | Single `.env` file (copied from `.env.example`) mounted into the backend container. `env_check.py` is the sole reader at startup. | MOD-000 |

---

## 6. Non-Goals & Scope Boundaries

| Non-Goal | Rationale |
|----------|-----------|
| Mobile / responsive design | Desktop-first personal tool; designed for 1280px+ desktop browser | `decision-registry.yaml → cloud-vs-local` |
| Multi-user support / auth wall | Single personal user; no login, no roles | Single-user personal tool (project-intent.yaml) |
| Cloud hosting / CI/CD | Local-only; no Kubernetes, no managed database, no pipeline | `decision-registry.yaml → cloud-vs-local` |
| Instagram private Reels | Public URLs only via yt-dlp; no Instagram login or cookie handling | `decision-registry.yaml → instagram-access-scope` |
| Watermark removal | Keep-as-is; no cropping or inpainting | `decision-registry.yaml → watermark-handling` |
| Batch processing | One video at a time; no queue management | `decision-registry.yaml → processing-scope` |
| Analytics / telemetry | No tracking, no external analytics service | Personal tool, no stakeholder reporting |

---

## 7. Folder Structure

```
instayt/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── main.py
│   ├── config/
│   │   └── env_check.py
│   ├── api/
│   │   ├── ingest.py        # MOD-001
│   │   ├── process.py       # MOD-002
│   │   ├── metadata.py      # MOD-003
│   │   ├── auth.py          # MOD-004 (OAuth)
│   │   ├── upload.py        # MOD-004 (YouTube upload)
│   │   ├── history.py       # MOD-005
│   │   └── settings.py      # MOD-006
│   ├── services/
│   │   ├── yt_dlp_service.py
│   │   ├── ffmpeg_service.py
│   │   ├── gemini_service.py
│   │   └── encryption_service.py
│   ├── db/
│   │   ├── models.py
│   │   └── migrations/
│   └── requirements.txt
└── frontend/
    ├── Dockerfile
    ├── src/
    │   ├── App.tsx
    │   ├── components/
    │   ├── pages/
    │   │   ├── IngestPage.tsx       # 01-ingest
    │   │   ├── ProcessingPage.tsx   # 02-processing
    │   │   ├── MetadataPage.tsx     # 03-metadata-editor
    │   │   ├── UploadPage.tsx       # 04-upload-result
    │   │   ├── HistoryPage.tsx      # 05-history-dashboard
    │   │   └── SettingsPage.tsx     # 06-settings
    │   └── lib/
    ├── tailwind.config.ts
    └── package.json
```

---

## Provenance

| Section | Origin | Source |
|---------|--------|--------|
| System Context | Inherited | `discuss-prd.md` (problem statement), `project-intent.yaml` (integration surface), `decision-registry.yaml → cloud-vs-local` |
| Architecture Style & Key Decisions | Inherited | `decision-registry.yaml → dev-run-approach, ffmpeg-dependency, local-db-choice, encryption-key-management, ui-component-library` |
| Backend / Frontend Split | Inherited | `project-intent.yaml` (stack: python, react), `decision-registry.yaml → ui-component-library` |
| Module Map & DAG | Authored | `module-map.yaml` (architecture phase) |
| Cross-Cutting Concerns | Authored | Architecture phase — derived from module-map.yaml layers (security, api) and CLAUDE.md env checker contract |
| Non-Goals & Scope Boundaries | Inherited | `decision-registry.yaml → watermark-handling, instagram-access-scope, processing-scope, cloud-vs-local` |
| Folder Structure | Authored | Architecture phase — derived from module-map.yaml layers and FastAPI/React project conventions |
