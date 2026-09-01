# Architecture Review Board — Findings

**Project:** InstaYT
**Date:** 2026-09-01
**Tier:** prod
**Reviewer:** aah-arch-review-board agent (adversarial)

---

## 1. Review Summary

| Attribute | Value |
|-----------|-------|
| Modules reviewed | 7 (MOD-000 through MOD-006) |
| Design docs reviewed | 6 docs + 7 api-schema files |
| Total findings | 10 |
| Decision-level findings | 0 |
| Design-level findings | 10 (1 critical, 5 major, 4 minor) |
| Verdict | PASS (after 1 rework cycle) |
| Rework cycles used | 1 / 2 max |

---

## 2. Review Lenses Applied

| Lens | Question | Result |
|------|----------|--------|
| Module demoability | Are all modules still independently demoable after detailed design? | Pass — all modules demo criteria intact |
| Doc-module consistency | Do design docs contradict module-map boundaries or dependencies? | Findings F-003, F-004 (dead endpoint in MOD-006 schema + design-spec) |
| Data-model shared-core | Does the shared-core hold under detailed data design? | Finding F-005 (missing thumbnail_path field) |
| API contract completeness | Does every wireframe data dependency resolve to an operationId? | Findings F-001, F-002 (incorrect response codes), F-006 (undocumented env var) |
| Env-checker contract | Does every env var consumed by a module appear in .env.example + env_check.py? | Finding F-006 (OAUTH_TOKEN_FILE undocumented) |
| Security & secrets | Are all secret storage mechanisms fully specified? | Findings F-006, F-009, F-010 (OAuth token file path unspecified across docs) |

---

## 3. Findings

### Finding F-001

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | critical |
| **Lens** | API contract completeness |
| **Artifact** | `schema/MOD-004-api-schema.yaml`, `application-flow.md`, `api-interface-contract.md` |
| **Description** | OAuth callback endpoint `GET /api/auth/youtube/callback` returned a JSON 200 response (OAuthStatusResponse). Google's OAuth flow issues a browser redirect to the callback URL — the browser is the client, not the React SPA. A 200 JSON response has no mechanism to return the browser to the React SPA at `localhost:5173` after consent. |
| **Evidence** | MOD-004-api-schema.yaml responses: `"200": {content: OAuthStatusResponse}`. No Location header or redirect defined. |
| **Resolution action** | Changed callback response to `302` with `Location: http://localhost:5173/auth/callback?status=connected`. Updated application-flow.md sequence diagram. Updated api-interface-contract.md description. |

---

### Finding F-002

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | major |
| **Lens** | API contract completeness |
| **Artifact** | `schema/MOD-003-api-schema.yaml`, `application-flow.md`, `api-interface-contract.md` |
| **Description** | `POST /api/metadata/generate` was specified as synchronous (200 + full MetadataDraftResponse body). Gemini API calls are variable-latency (5–30s). All other long-running operations (ingest URL download, FFmpeg process, YouTube upload) correctly use the 202/poll pattern — metadata generation must follow the same contract for consistency and to avoid HTTP timeout issues. |
| **Evidence** | MOD-003-api-schema.yaml responses: `"200": {content: MetadataDraftResponse}`. No async job pattern. |
| **Resolution action** | Changed to `"202"` + `MetadataJobAccepted` schema (`{metadata_id, status: generating}`). Added `status` field to `MetadataDraftResponse`. Updated application-flow.md sequence diagram with 202 + poll loop. Updated api-interface-contract.md response table. |

---

### Finding F-003

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | major |
| **Lens** | Doc-module consistency |
| **Artifact** | `schema/MOD-006-api-schema.yaml`, `api-interface-contract.md` |
| **Description** | `GET /api/settings/auth-status` in MOD-006 is a dead endpoint. The 06-settings screen's [B] region (Google account card) calls `GET /api/auth/youtube/status` (MOD-004), not a settings-scoped auth-status endpoint. Having this dead endpoint in MOD-006 creates a misleading duplicate and would result in an unimplemented FastAPI route. |
| **Evidence** | `design-spec.yaml` screen 06-settings region [B] data: `"GET /api/auth/youtube/status · DELETE /api/auth/youtube"`. MOD-006-api-schema.yaml also defines `/api/settings/auth-status` pointing to `SettingsAuthStatusResponse`. |
| **Resolution action** | Removed `/api/settings/auth-status` path and `SettingsAuthStatusResponse` schema from MOD-006-api-schema.yaml. Updated `info.description` to clarify OAuth status is handled by MOD-004. Removed row from api-interface-contract.md MOD-006 endpoint inventory. |

---

### Finding F-004

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | major |
| **Lens** | Doc-module consistency |
| **Artifact** | `design-spec.yaml`, `applications_wireframes/README.md` |
| **Description** | Screen 06-settings region [A] data was `"GET/PUT /api/settings/gemini-key"`. `GET /api/settings/gemini-key` does not exist — the correct read endpoint is `GET /api/settings`. Only the write endpoint is `PUT /api/settings/gemini-key`. The wireframes README had the same error in its endpoint column. |
| **Evidence** | `design-spec.yaml` line: `data: "GET/PUT /api/settings/gemini-key"`. MOD-006-api-schema.yaml has `GET /api/settings` (not `GET /api/settings/gemini-key`). |
| **Resolution action** | Fixed `design-spec.yaml` region [A] data to `"GET /api/settings · PUT /api/settings/gemini-key"`. Fixed wireframes/README.md endpoint column row for 06-settings [A]. |

---

### Finding F-005

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | major |
| **Lens** | Data-model shared-core |
| **Artifact** | `data-model.md` |
| **Description** | The `process_jobs` entity in `data-model.md` was missing the `thumbnail_path` field. This field exists in `MOD-002-api-schema.yaml` (`ProcessJobResponse.thumbnail_url`) and in `application-flow.md`'s step table, but was absent from both the per-module entity table and the ERD `PROCESS_JOBS` entity. Implementation would create a schema-code mismatch. |
| **Evidence** | `data-model.md` MOD-002 table: `output_path` present, `thumbnail_path` absent. MOD-002-api-schema.yaml `ProcessJobResponse` has `thumbnail_url` field. |
| **Resolution action** | Added `thumbnail_path (TEXT nullable)` to the MOD-002 `process_jobs` entity table. Added `thumbnail_path` field to the `PROCESS_JOBS` entity block in the ERD mermaid diagram. |

---

### Finding F-006

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | major |
| **Lens** | Env-checker contract |
| **Artifact** | `data-model.md`, `api-interface-contract.md`, `risk-security-compliance.md` |
| **Description** | The OAuth refresh token file path is controlled by an env var but its name (`OAUTH_TOKEN_FILE`) was never specified in any architecture doc. CLAUDE.md mandates: every env var must be (1) named in the feature file's `## Required Env Variables` section, (2) added to `.env.example`, (3) registered in `config/env_check.py`. An unnamed env var violates the contract and cannot be registered at the implementation phase. |
| **Evidence** | `data-model.md` MOD-004 entry: "File path configured via env var" with no name given. `risk-security-compliance.md` Auth & Secrets: "Encrypted file on local filesystem" with no env var reference. |
| **Resolution action** | Named `OAUTH_TOKEN_FILE` throughout: data-model.md MOD-004 entity + §4 Storage table; api-interface-contract.md §3 Auth table (new row); risk-security-compliance.md §2 Auth & Secrets (updated secret storage row). |

---

### Finding F-007

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | minor |
| **Lens** | Doc-module consistency |
| **Artifact** | `applications_wireframes/README.md` |
| **Description** | The Screen → Backend Hints table row for 06-settings [A] still referenced `GET/PUT /api/settings/gemini-key` (same stale endpoint string as F-004 in design-spec.yaml, but in a different file). |
| **Evidence** | wireframes/README.md line: `06-settings | [A] Gemini key | Read/write encrypted API key | GET/PUT /api/settings/gemini-key`. |
| **Resolution action** | Fixed to `GET /api/settings · PUT /api/settings/gemini-key` (same fix as F-004 in design-spec.yaml). |

---

### Finding F-008

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | minor |
| **Lens** | Security & secrets |
| **Artifact** | `data-model.md` §4 (Storage & Access Patterns) |
| **Description** | The Storage & Access Patterns table row for OAuth refresh token said "Encrypted local file" with no reference to the env var controlling the file path. Without the env var name, an implementer could hardcode a path or miss registering it in env_check.py. |
| **Evidence** | data-model.md §4 row: `OAuth refresh token | Encrypted local file | Write on OAuth callback...` — no env var named. |
| **Resolution action** | Updated row to name `OAUTH_TOKEN_FILE` env var: `Encrypted local file (path = OAUTH_TOKEN_FILE env var)`. |

---

### Finding F-009

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | minor |
| **Lens** | Security & secrets |
| **Artifact** | `risk-security-compliance.md` §2 (Auth & Secrets) |
| **Description** | The Auth & Secrets table row for `Secret storage — OAuth token` described the storage mechanism but omitted the `OAUTH_TOKEN_FILE` env var name and the env-checker contract (required at startup, validated by `config/env_check.py`). A security reviewer auditing this doc cannot confirm proper env configuration without the var name. |
| **Evidence** | risk-security-compliance.md: `Secret storage — OAuth token | Encrypted file on local filesystem (machine-derived AES-256 key, file permissions 600)` — no env var reference. |
| **Resolution action** | Extended the row to include: "File path set via `OAUTH_TOKEN_FILE` env var — required, validated by `config/env_check.py` at startup." |

---

### Finding F-010

| Attribute | Value |
|-----------|-------|
| **Level** | design-level |
| **Severity** | minor |
| **Lens** | API contract completeness |
| **Artifact** | `api-interface-contract.md` §2 (MOD-003) |
| **Description** | The `POST /api/metadata/generate` response section in api-interface-contract.md described a synchronous 200 response (full MetadataDraftResponse), inconsistent with the async 202 pattern already specified in MOD-003-api-schema.yaml and the F-002 fix. The contract doc was one step behind the schema fix. |
| **Evidence** | api-interface-contract.md MOD-003 section: `**Response (200)** — MetadataDraftResponse` with all fields listed inline, no polling instruction. |
| **Resolution action** | Replaced 200 response section with `**Response (202)** — MetadataJobAccepted` table (`metadata_id`, `status`) plus polling instruction and metadata draft field table under `GET /api/metadata/{id}`. |

---

## 4. Resolution Actions

### Decision-level findings → User resolution gate

| Finding | Registry Slug | Action Required | Status |
|---------|--------------|-----------------|--------|
| (none) | — | — | — |

No decision-level findings. All findings resolved at design level without reopening registry decisions.

### Design/module-level findings → Synthesis agent patch

| Finding | Target Artifact | Patch Description | Status |
|---------|----------------|-------------------|--------|
| F-001 | `schema/MOD-004-api-schema.yaml`, `application-flow.md`, `api-interface-contract.md` | Callback response 200 → 302 + Location header; sequence diagram updated; contract doc updated | patched |
| F-002 | `schema/MOD-003-api-schema.yaml`, `application-flow.md`, `api-interface-contract.md` | Generate response 200 → 202 + MetadataJobAccepted schema; status field added to MetadataDraftResponse; sequence + contract doc updated | patched |
| F-003 | `schema/MOD-006-api-schema.yaml`, `api-interface-contract.md` | Removed dead `/api/settings/auth-status` path + SettingsAuthStatusResponse schema; removed endpoint row; updated info.description | patched |
| F-004 | `design-spec.yaml`, `applications_wireframes/README.md` | Fixed endpoint reference from `GET/PUT /api/settings/gemini-key` to `GET /api/settings · PUT /api/settings/gemini-key` | patched |
| F-005 | `data-model.md` | Added `thumbnail_path (TEXT nullable)` to MOD-002 entity table + ERD PROCESS_JOBS block | patched |
| F-006 | `data-model.md`, `api-interface-contract.md`, `risk-security-compliance.md` | Named `OAUTH_TOKEN_FILE` env var in all three docs; added to Auth table row in api-interface-contract.md | patched |
| F-007 | `applications_wireframes/README.md` | Fixed stale `GET/PUT /api/settings/gemini-key` endpoint reference in Screen → Backend Hints table | patched |
| F-008 | `data-model.md` §4 | Named `OAUTH_TOKEN_FILE` in Storage & Access Patterns OAuth token row | patched |
| F-009 | `risk-security-compliance.md` §2 | Extended Auth & Secrets OAuth token row with env var name + env-checker contract note | patched |
| F-010 | `api-interface-contract.md` §2 (MOD-003) | Replaced 200/full-response section with 202/MetadataJobAccepted + polling instruction | patched |

---

## 5. Rework Cycle Log

### Cycle 1

| Finding | Action Taken | Re-check Result |
|---------|--------------|-----------------|
| F-001 | Changed callback to 302 + Location header across 3 files | resolved |
| F-002 | Changed generate to 202 + MetadataJobAccepted across 3 files | resolved |
| F-003 | Removed dead endpoint from MOD-006 schema + contract doc | resolved |
| F-004 | Fixed stale endpoint reference in design-spec + wireframes README | resolved |
| F-005 | Added thumbnail_path to data-model entity table + ERD | resolved |
| F-006 | Named OAUTH_TOKEN_FILE across 3 docs | resolved |
| F-007 | Fixed stale endpoint reference in wireframes README (same pattern as F-004) | resolved |
| F-008 | Named OAUTH_TOKEN_FILE in Storage & Access Patterns table | resolved |
| F-009 | Extended Auth & Secrets row with env var + env-checker reference | resolved |
| F-010 | Updated api-interface-contract.md MOD-003 response to 202 + polling instruction | resolved |

---

## 6. Accepted Tech Debt

| Finding | Reason Accepted | Impact | Revisit Trigger |
|---------|----------------|--------|-----------------|
| (none) | — | — | — |

All 10 findings resolved in Cycle 1. No tech debt accepted.

---

## 7. Final Verdict

| Attribute | Value |
|-----------|-------|
| Verdict | PASS |
| Blocking findings remaining | 0 |
| Tech debt items logged | 0 |
| Ready for hand-off to /aah-plan | yes |
