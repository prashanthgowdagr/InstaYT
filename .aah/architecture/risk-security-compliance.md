# Risk · Security · Compliance

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod
**Scope:** Global, module-annotated

---

## 1. Trust Boundaries

InstaYT operates entirely on the user's local machine. All inbound traffic comes from the same machine's browser on localhost. All outbound traffic flows to external HTTPS services.

| Boundary | Inside (trusted) | Outside (untrusted) | Enforcement Mechanism |
|----------|-------------------|---------------------|----------------------|
| Localhost browser ↔ FastAPI backend | FastAPI backend (Docker container) | User's browser at localhost:8000 | No TLS required (loopback); Docker network isolation |
| FastAPI ↔ Instagram (yt-dlp) | yt-dlp subprocess | instagram.com and CDNs | URL scheme validation (https:// only, instagram.com domain, no private IP ranges) |
| FastAPI ↔ Google Gemini API | FastAPI backend | Gemini REST API (HTTPS) | API key in Authorization header; key never logged |
| FastAPI ↔ Google OAuth 2.0 | FastAPI backend | Google Authorization Server (HTTPS) | State parameter (CSRF token), HTTPS only |
| FastAPI ↔ YouTube Data API v3 | FastAPI backend | YouTube API (HTTPS) | OAuth 2.0 Bearer token; refresh token encrypted at rest |
| In-process ↔ encrypted token/key file | Encryption service (MOD-000) | Local filesystem | Machine-derived AES key; file permissions 600; key never leaves memory as plaintext |

### Boundary Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│  TRUST ZONE: Local Machine (Docker Compose)                     │
│                                                                  │
│  ┌──────────────────┐    ┌────────────────────┐                 │
│  │ React Frontend   │───►│ FastAPI Backend    │                 │
│  │ (localhost:5173) │    │ (localhost:8000)   │                 │
│  └──────────────────┘    └────────┬───────────┘                 │
│                                   │                             │
│                          ┌────────▼───────────┐                 │
│                          │ SQLite + Encrypted  │                 │
│                          │ Files (Docker vol)  │                 │
│                          └────────────────────┘                 │
└───────────────────────────────────┬────────────────────────────┘
                                    │ ← TRUST BOUNDARY (HTTPS)
              ┌─────────────────────┼──────────────────┐
              ▼                     ▼                   ▼
    ┌──────────────┐    ┌────────────────┐  ┌─────────────────┐
    │ Instagram    │    │ Google Gemini  │  │ YouTube Data   │
    │ (yt-dlp)     │    │ API (free tier)│  │ API v3 + OAuth │
    └──────────────┘    └────────────────┘  └─────────────────┘
```

### Module Annotations

| Module | Trust Zone | Crosses Boundary? | Notes |
|--------|-----------|-------------------|-------|
| MOD-000 | Local (trusted) | No | Encryption utility, env checker — in-process only |
| MOD-001 | Local + outbound | Yes (to Instagram via yt-dlp) | URL validation required before subprocess call |
| MOD-002 | Local (trusted) | No | FFmpeg subprocess runs locally; no network calls |
| MOD-003 | Local + outbound | Yes (to Gemini API) | Gemini API key transmitted; key encrypted at rest |
| MOD-004 | Local + outbound | Yes (to Google OAuth + YouTube) | OAuth token transmitted; refresh token encrypted at rest |
| MOD-005 | Local (trusted) | No | Read-only SQLite access; no external calls |
| MOD-006 | Local (trusted) | No | Settings read/write; no external calls at settings endpoint level |

---

## 2. Auth & Secrets

| Aspect | Decision |
|--------|----------|
| Inbound auth method | None — localhost single-user; no API auth middleware |
| Outbound auth (YouTube) | OAuth 2.0 authorization code flow; one-time browser consent |
| Outbound auth (Gemini) | API key (user-provided, stored encrypted in SQLite) |
| Identity provider | Google OAuth 2.0 (external) |
| Session management | Stateless — no server sessions; OAuth refresh token stored in encrypted local file |
| Authorization model | N/A — single user, no RBAC or ABAC needed |
| Secret storage — Gemini key | Encrypted in `app_settings` SQLite table (machine-derived AES-256 key) |
| Secret storage — OAuth token | Encrypted file on local filesystem (machine-derived AES-256 key, file permissions 600). File path set via `OAUTH_TOKEN_FILE` env var — required, validated by `config/env_check.py` at startup. |
| Encryption key | Derived from machine hardware ID + application salt using PBKDF2/HKDF — never stored, re-derived on demand |
| Credential rotation | Manual — user re-enters Gemini key in Settings UI; OAuth token renewed via Disconnect/Reconnect flow |

### Role Matrix

| Role | Modules Accessible | Write Access | Admin |
|------|-------------------|--------------|-------|
| App User (single user) | All modules (MOD-000 through MOD-006) | All — ingest, process, metadata, upload, settings | Yes — full control |

---

## 3. Threat Model

| Threat | Category | Likelihood | Impact | Risk Score | Mitigation |
|--------|----------|------------|--------|------------|------------|
| Server-Side Request Forgery via Instagram URL | Input validation | M | M | Medium | Validate URL scheme (https:// only), domain allowlist (instagram.com), deny RFC-1918 private IP ranges before passing to yt-dlp |
| Gemini API key exposed in application logs | Secrets exposure | M | H | High | Never log the raw key; mask in all API responses (show only last 4 chars); encrypt at rest in SQLite |
| Encrypted token file readable by other local OS users | Privilege escalation | L | H | Medium | Set file permissions to 600 (owner read/write only); machine-derived key requires same hardware to decrypt |
| yt-dlp downloading unexpected or malicious content types | Content injection | L | M | Low | Validate MIME type (video/* only) and duration after download before accepting file_path |
| YouTube upload quota exhaustion | Resource misuse | L | M | Low | Personal-use single-user tool within YouTube's default daily quota; no mitigation required for typical usage |
| Machine-derived encryption key not portable across machines | Data integrity | M | M | Medium | Document clearly: DB and token files are not portable between machines. Moving machines requires fresh OAuth consent and re-entry of Gemini key. |
| yt-dlp subprocess injection via crafted URL | Command injection | L | H | Medium | Pass URL as subprocess argument (not shell interpolation); use `subprocess.run([..., url], shell=False)` |

---

## 4. Compliance Matrix

| Regulation / Standard | Requirement | Implementation | Verification |
|-----------------------|-------------|----------------|--------------|
| No applicable regulations | N/A | Personal-use tool; no regulated data processed | `decision-registry.yaml → compliance-regimes = none` |
| GDPR (informational) | Not applicable | No PII collected beyond YouTube account email (displayed in UI only, OAuth token encrypted locally, never sent to a third party beyond Google's own APIs) | Out of scope — single-user personal tool |
| YouTube Developer Policies | Video uploads must comply with YouTube Terms of Service | App uploads only content the user owns or has rights to (no automated scraping or re-uploading at scale) | User responsibility; personal-use tool |

---

## 5. NFR Matrix

| Category | Metric | Target | Measurement |
|----------|--------|--------|-------------|
| Performance | API response time (P50) — ingest URL initiation | < 500ms | Functional test: curl timing |
| Performance | API response time (P50) — history list | < 100ms | Functional test: curl timing |
| Performance | Gemini metadata generation | < 60s end-to-end | Integration test with real Gemini API |
| Performance | FFmpeg conversion throughput | ~1:1 real-time ratio for 1080p HD | Manual test: time docker compose exec ffmpeg pipeline |
| Performance | YouTube upload speed | Network-speed-bound (no app-side limit) | N/A — external dependency |
| Scalability | Concurrent users | 1 (personal tool) | N/A — no concurrency design needed |
| Scalability | Upload history records in SQLite | Up to ~1,000 rows | SQLite handles millions; no concern at personal scale |
| Scalability | Video file size | Up to ~500MB per video | Validated at ingest; FFmpeg handles standard HD Reels |
| Availability | Uptime SLA | Tied to host machine uptime — no HA requirement | N/A — local Docker Compose |
| Availability | RTO | Immediate (`docker compose up`) | Manual test |
| Availability | RPO | Last DB write (SQLite on Docker volume) | DB file backed up to host volume mount |
| Data volume | SQLite DB size | Expected < 100MB for personal use (history + settings) | Monitor with `ls -lh` |
| Data volume | Temp video files | 10–200MB per video; deleted after upload | Cleanup verified in upload completion handler |

---

## Provenance

| Section | Origin | Source |
|---------|--------|--------|
| Trust Boundaries | Authored | Architecture phase — derived from module-map.yaml (external integrations: yt-dlp, Gemini, Google OAuth, YouTube) and decision-registry.yaml |
| Auth & Secrets | Inherited | `decision-registry.yaml → youtube-oauth-flow, oauth-token-storage, api-key-storage, encryption-key-management` |
| Threat Model | Authored | Architecture phase — threat analysis of integration surfaces and secret handling patterns |
| Compliance Matrix | Inherited | `decision-registry.yaml → compliance-regimes = none`; discuss-prd.md (personal-use tool) |
| NFR Matrix | Authored | Architecture phase — derived from project-intent.yaml (constraints), decision-registry.yaml, and integration service characteristics |
