# Discuss PRD — InstaYT

## Problem Statement

You create Instagram Reels content and want to cross-post them to YouTube as Shorts to grow your channel — but today that means manually downloading the video, reformatting it, writing a description, picking hashtags and keywords, and uploading through YouTube Studio. That's tedious, repetitive, and you have to research trending metadata yourself every time. InstaYT eliminates that entire workflow: paste a Reels link (or drop a video file), and the app handles the conversion, the AI-generated trending metadata, and the upload to your personal YouTube channel — with you staying in control of what actually gets published.

## Solution

InstaYT is a locally-hosted, Docker Compose full-stack application (FastAPI backend + React frontend) that runs on your machine. The backend is the deterministic skeleton: it receives a video (from an Instagram Reel URL downloaded via yt-dlp, or a directly uploaded file), validates it, runs FFmpeg to convert it to YouTube Shorts spec (vertical 9:16 with blurred-background pillarbox padding, trimmed to ≤60 seconds via a UI trim control), and orchestrates the AI and upload steps. The stochastic leaf is Google Gemini (free-tier, Google AI Studio API): it receives extracted frames plus the user's niche hint to generate the full metadata package — title, description, hashtags, keyword tags, and a category suggestion.

The user reviews and edits the AI-generated metadata in the React UI (built with Tailwind CSS + shadcn/ui) before confirming the upload. The backend then calls the YouTube Data API v3 with a standard OAuth 2.0 browser-based flow (one-time consent, refresh token stored in an encrypted local file) to publish the video as a Short on the user's personal channel. Upload failures are surfaced immediately with a manual retry option. Past uploads are shown in a history dashboard with status and YouTube links.

All secrets — OAuth refresh tokens and the Gemini API key (entered once in the app's settings UI) — are encrypted using a machine-derived key (hardware ID + salt). Data is persisted in a local SQLite database. FFmpeg is bundled inside the Docker image, so no host installation is required. Only public Instagram Reels URLs are supported. No cloud deployment, no paid APIs.

## User Stories

1. As the app user, I want to paste an Instagram Reel URL and have the video downloaded automatically, so that I don't need to manually save and upload the file.
2. As the app user, I want to upload a video file directly if I already have it, so that I can use InstaYT with any vertical video, not just Instagram content.
3. As the app user, I want to set a trim start/end point when my video exceeds 60 seconds, so that I can choose which segment becomes the Short.
4. As the app user, I want my video automatically converted to 9:16 format with a blurred background, so that it looks professional on YouTube Shorts.
5. As the app user, I want AI to detect the video niche from frames and pre-fill a niche field I can edit, then generate a complete metadata package (title, description, hashtags, keywords, category), so that my Short has trending, relevant metadata without research.
6. As the app user, I want to review and edit all AI-generated metadata before uploading, so that I stay in control of what gets published to my channel.
7. As the app user, I want to connect my Google account once and stay connected, so that future uploads don't require re-authentication.
8. As the app user, I want to see when an upload fails and retry it manually, so that I can recover from network or quota errors without losing my work.
9. As the app user, I want a history of all past uploads with their YouTube links, so that I can track what I've published.
10. As the app user, I want my API keys and tokens stored securely and encrypted, so that my credentials are protected on my local machine.

## Overview & Intent

| Field | Value |
|-------|-------|
| Project | `InstaYT` |
| Complexity tier | `prod` |
| Business domain(s) | _None selected — no matching harness domain brief (content-creator / social media tool)_ |
| Technical archetype(s) | `ai-applications` — AI-Powered Applications |
| Discovery started | 2026-09-01 |

## Scope

**In scope** — every decision recorded below.

## Decisions Made

| slug_id | Area | Decision | Rationale |
|---------|------|----------|-----------|
| `cloud-vs-local` | Deployment | `local` | User wants a personal local tool on their own machine — no cloud hosting, no cloud cost |
| `compliance-regimes` | Compliance | `none` | Personal-use tool, no regulated data |
| `docker-installed` | Tooling | `yes` | Docker available on dev machine |
| `business-domain` | Domain & Archetype | `none` | No matching harness domain brief — InstaYT is a content-creator tool outside the financial-services taxonomy |
| `technical-archetype` | Domain & Archetype | `ai-applications` | LLM-powered metadata generation (descriptions, hashtags, keywords) is core to the app |
| `upload-flow-type` | Business Problem & Outcomes | `user-confirms` | User reviews and edits AI-generated metadata before confirming upload — aligns with ai-applications Human-in-the-Loop pattern |
| `processing-scope` | Business Problem & Outcomes | `single` | One video at a time — keeps UX and queue management simple for personal use |
| `ingestion-input-methods` | Instagram Ingestion & Video Processing | `both-url-and-upload` | Both URL paste (via yt-dlp) and direct video file upload are supported |
| `watermark-handling` | Instagram Ingestion & Video Processing | `keep-as-is` | No watermark removal — simpler implementation, avoids legal risk |
| `video-duration-handling` | Instagram Ingestion & Video Processing | `user-trim-ui` | UI trim control — user picks start/end segment to keep (for videos > 60 seconds) |
| `video-crop-strategy` | Instagram Ingestion & Video Processing | `letterbox-blurred-background` | Blurred background pillarbox padding to reach 9:16 — popular YouTube Shorts aesthetic |
| `llm-provider` | AI Metadata Generation | `google-gemini` | Google Gemini free tier only (Google AI Studio API) — strictly no paid LLM API; native video understanding available |
| `niche-detection-method` | AI Metadata Generation | `both-ai-plus-user-override` | AI analyses video frames to auto-detect niche and pre-fills the field; user can edit before generation |
| `metadata-outputs` | AI Metadata Generation | `title, description, hashtags, keywords/tags, category` | All metadata outputs required — everything needed to make the video trend |
| `ai-failure-fallback` | AI Metadata Generation | `empty-fields-manual` | Show empty metadata form on AI failure — user fills in manually before uploading |
| `youtube-oauth-flow` | YouTube Upload & OAuth | `oauth2-browser` | Standard OAuth 2.0 browser login — one-time browser consent, refresh token stored locally for subsequent sessions |
| `upload-retry-strategy` | YouTube Upload & OAuth | `notify-manual-retry` | Immediate failure notification with manual retry button — user controls when to retry |
| `local-db-choice` | Data & State Architecture | `sqlite` | SQLite — single .db file for upload history and app settings, no server needed |
| `oauth-token-storage` | Data & State Architecture | `encrypted-file` | Encrypted token file in app data folder — more secure than plain text, avoids OS keyring complexity |
| `ui-component-library` | UI/UX & Accessibility | `tailwind-shadcn` | Tailwind CSS + shadcn/ui — fast to build, accessible components, no bundle bloat |
| `upload-history-ui` | UI/UX & Accessibility | `yes-with-dashboard` | History dashboard showing each upload: title, date, status, YouTube link |
| `api-key-storage` | Security & Secrets | `app-settings-encrypted` | User pastes Gemini API key into app settings UI; app encrypts and stores in SQLite — no .env file needed |
| `instagram-access-scope` | Security & Secrets | `public-only` | Public Instagram Reels only — no Instagram login or cookie handling required |
| `encryption-key-management` ⚡ | Security & Secrets | `machine-derived` | Encryption key derived from machine-specific data (hardware ID + salt) — no user friction, not portable across machines |
| `dev-run-approach` | Dev Setup, Quality & Ops | `docker-compose` | Docker Compose — single command starts FastAPI backend + React frontend + SQLite; reproducible and isolated |
| `ffmpeg-dependency` | Dev Setup, Quality & Ops | `bundled-in-docker` | FFmpeg bundled inside Docker image — no host install needed; automatic when using Docker Compose |

### Revisions (surgical re-float)

_None — no decisions were reopened during this session._

## Pre-Resolved (inferred)

| slug_id | Value | Source | Notes |
|---------|-------|--------|-------|
| `custom-ui-required` | `yes` | inferred | React frontend explicitly chosen in stack; UI is the primary user surface |
| `data-storage-present` | `yes` | inferred | OAuth refresh tokens, temporary video files, and upload history all require durable storage |

## Constraints & Compliance

Constraint gate: **PASS** (no blocking violations, no flags, no warnings).

Active compliance regimes: **none**.
Active infrastructure mandates: **none**.

Hard constraint recorded from user: **Gemini free tier only** — Google AI Studio API, no paid LLM provider under any circumstance (`llm-provider` decision notes).

## Open Questions for Analysis

_None — resolved during discovery._

## Constraint Audit — Checks A–F

**Overall:** ✅ PASS
**Ran at:** 2026-09-01

| Check | Result | Detail |
|-------|--------|--------|
| A — Mandatory coverage | ✅ PASS | All mandatory slugs have a non-empty response |
| B — Forbidden options never presented | ✅ PASS | Clean |
| C — Whitelist adherence | ✅ PASS | Clean |
| D — Service scope | ✅ PASS | Clean |
| E — Mandated-option enforcement | ✅ PASS | Clean |
| F — Elimination provenance | ✅ PASS | Clean |

---

_Generated by /aah-discuss Step 10b from the slug registry + confirmed header._
_Do not hand-edit — regenerate by re-running Step 10b._
