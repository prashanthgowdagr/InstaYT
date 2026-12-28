# InstaYT — Python → Rust Migration Feasibility Report

**Date:** 2026-12-28 · **Scope:** the `backend/` service (FastAPI). The React frontend is unaffected.
**Method:** static review of the current code (every module under `backend/api`, `backend/services`, `backend/db`), its tests and its Docker/CI setup. No Rust prototype was built, so effort figures are estimates, and crate maintenance status must be re-checked before any commitment.

---

## 1. Verdict

| Question | Answer |
|---|---|
| Can **every feature** be rebuilt in Rust? | **Yes.** Each capability either has a mature Rust crate, is a thin HTTP integration, or is a command-line tool that is language-independent. No feature is blocked. |
| Does the app become **pure Rust**? | **No.** `yt-dlp` (Instagram download) is a Python program with no Rust equivalent, and `ffmpeg` is a C program. Both are already called as external processes, so they stay as they are. The Rust image still ships them. |
| Is it **worth doing**? | **Probably not for performance or features.** The app is I/O- and subprocess-bound; `ffmpeg` does the heavy work. The real gains are a smaller image, a smaller vulnerability surface and a single binary. The cost is a full rewrite of ~2,300 lines plus ~146 tests. |
| Effort | **Roughly 4–7 weeks** for one experienced Rust developer, **8–12 weeks** for someone learning Rust (estimates, see §6). |

**Recommendation:** feasible, but do it only if a goal such as single-binary distribution, a Rust skills strategy, or minimising the runtime attack surface justifies the cost. If the goal is simply "fewer vulnerabilities and a safer app", hardening the Python service (already underway) is far cheaper. See §8.

---

## 2. What the backend is today

- **Size:** ~2,340 lines of Python in `api/`, `services/`, `db/`, `main.py`; ~2,800 lines of tests (146 tests, all passing).
- **API surface: 19 endpoints** across 7 routers plus `/health`:

| Router | Endpoints |
|---|---|
| auth | `GET /api/auth/youtube`, `GET …/youtube/callback`, `GET …/youtube/status`, `DELETE …/youtube` |
| ingest | `POST /api/ingest/url`, `POST …/upload`, `GET …/{id}/status` |
| process | `POST /api/process/{ingest_id}`, `GET …/{id}/status`, `GET …/{id}/thumbnail` |
| metadata | `POST /api/metadata/generate`, `GET …/{id}`, `PUT …/{id}` |
| upload | `POST /api/upload`, `GET …/{id}/status` |
| history | `GET /api/history` |
| settings | `GET /api/settings`, `PUT …/gemini-key` |
| health | `GET /health` |

- **Data:** SQLite, 5 tables (`ingest_jobs`, `process_jobs`, `metadata_drafts`, `uploads`, `app_settings`), 4 Alembic migrations.
- **Long-running work** (download, transcode, AI call, YouTube upload) runs as FastAPI `BackgroundTasks`: in-process, not persisted, no queue.

---

## 3. Capability matrix — does Rust have what we need?

| Capability today | Python library | Rust equivalent | Fit | Notes |
|---|---|---|---|---|
| HTTP server, routing, CORS | FastAPI, Starlette | **axum** + `tower-http` (`CorsLayer`) | ✅ Direct | Mature, widely used. |
| Request/response models, validation | Pydantic | **serde** (+ `validator` if needed) | ✅ Direct | Types are checked at compile time. |
| Auto API docs at `/docs` | FastAPI built-in | **utoipa** + `utoipa-swagger-ui` | ⚠️ Manual | Not automatic: handlers need annotations. The README advertises `/docs`. |
| Multipart file upload (500 MB cap) | python-multipart | axum `Multipart` | ✅ | **Gotcha:** axum's default body limit is 2 MB; it must be raised explicitly. Can stream to disk, unlike today (see §7). |
| Magic-byte file type check | `filetype` | **infer** | ✅ Direct | |
| ORM + queries | SQLAlchemy | **sqlx** (SQLite, compile-time-checked SQL) or SeaORM / Diesel | ✅ | Different style: SQL-first instead of ORM objects. |
| Schema migrations | Alembic | `sqlx migrate` (or `refinery`) | ✅ | 4 small migrations; rewrite as SQL. See §5. |
| AES-256-GCM encryption | `cryptography` (`AESGCM`) | **aes-gcm** (RustCrypto) + `sha2` + `base64` | ✅ Direct | Must keep the exact byte format (§5). |
| Google OAuth 2.0 (offline access, code exchange, refresh) | google-auth-oauthlib | **oauth2** crate (and/or `yup-oauth2`) | ✅ | Supports authorization-code flow, extra params (`access_type=offline`, `prompt=consent`), refresh. Revoke is a single POST. The id_token email is already decoded by hand, which is trivial in Rust. |
| YouTube upload (resumable `videos.insert`) | google-api-python-client | **google-youtube3** (generated client) **or** hand-written resumable upload with `reqwest` | ✅ / ⚠️ | No official Google client for Rust. The generated crate covers `videos.insert` with resumable upload; verify it is current. The resumable protocol is simple HTTP, so a ~150-line custom implementation is a safe fallback. |
| Gemini metadata generation (text + image) | google-generativeai SDK | **reqwest** → Gemini REST `generateContent` (image as base64) | ✅ / ⚠️ | No official Rust SDK; community crates exist but vary in upkeep. A direct REST call is small and stable. |
| Instagram download | **yt-dlp** (run as a CLI subprocess) | Same: spawn `yt-dlp` | ✅ Unchanged | **No Rust equivalent exists.** The app already shells out, so the code ports 1:1 (`tokio::process`). |
| Transcode to 9:16, thumbnail, duration | **ffmpeg / ffprobe** (CLI subprocess) | Same: spawn `ffmpeg` | ✅ Unchanged | Rust bindings (`ffmpeg-next`) exist but are unnecessary and add build complexity; keep the CLI and the existing filter graph verbatim. |
| Background jobs | `BackgroundTasks` | `tokio::spawn` (+ `tokio::process`) | ✅ | Same semantics as today: in-process, lost on restart. Async subprocess handling is cleaner than today's blocking calls. |
| Serve thumbnail file | `FileResponse` | `tower-http` `ServeFile` / streamed body | ✅ | |
| Startup env check (`ERR_CDR_78_EX_CONFIG`) | `config/env_check.py` | small module (`std::env`) | ✅ | `CLAUDE.md` already defines this contract for non-Python stacks: same error code, message shape and `.env.example` rules. |
| Logging | `logging` | `tracing` | ✅ | |

**Conclusion on capability:** nothing the app does is out of reach. The two integration points that need hand-written glue rather than an official SDK are **YouTube upload** and **Gemini**, and both are plain HTTPS APIs.

---

## 4. The parts that do *not* get "migrated"

These stay exactly as they are, which limits what Rust can improve:

1. **`yt-dlp`** — Instagram's extraction logic changes frequently and is only maintained inside yt-dlp. The Rust image must still include it, either as the standalone release binary (which bundles its own Python) or by keeping a Python install. Either way, "no Python in the image" is not fully achievable; the standalone binary is the closest. Check which release asset matches the base image (glibc vs musl).
2. **`ffmpeg` / `ffprobe`** — unchanged; the 9:16 blurred-pillarbox filter graph is reused verbatim.
3. **The React frontend** — unchanged, provided the HTTP contract (paths, JSON shapes, status codes, error codes) is preserved exactly. The contract is documented in `.aah/architecture/schema/*.yaml`.

---

## 5. Compatibility risks (these can lose user data if missed)

| Risk | Detail | Mitigation |
|---|---|---|
| **Encrypted data may become unreadable** | The AES key is derived from `uuid.getnode()` (host MAC address) + `ENCRYPTION_KEY_SALT`, hashed with SHA-256. The stored OAuth token and Gemini key are `urlsafe_b64(nonce‖ciphertext+tag)`. A Rust port must reproduce the identical key: Python's `getnode()` chooses a MAC in a specific way and falls back to a **random** value if none is found. A different interface choice yields a different key. | Replicate the byte format exactly. Add a cross-language test: encrypt in Python, decrypt in Rust, and vice versa. Plan for the fallback of asking users to reconnect YouTube and re-enter the Gemini key. |
| **Key derivation is already fragile** | A MAC-derived key changes when the container's network identity changes. This is a design weakness in the current app, independent of Rust. | Consider replacing it with a key supplied by configuration, as part of any migration. |
| **Database continuity** | Existing SQLite files carry Alembic's `alembic_version` table. | Ship a baseline SQL migration equal to schema version `0004`, and have the Rust binary adopt an existing database without re-creating tables. |
| **API contract drift** | The frontend depends on exact error codes and shapes (e.g. `INVALID_URL`, 202 + job id). | Black-box contract tests against both implementations. |

---

## 6. Effort estimate

Estimates for one developer; they assume the API contract stays identical.

| Work package | Experienced in Rust | New to Rust |
|---|---|---|
| Scaffold: axum app, config/env check, sqlx, migrations baseline, CORS, logging | 2–3 days | 1 week |
| Encryption service + cross-language compatibility tests | 1–2 days | 3–4 days |
| Ingest (URL + file upload) incl. yt-dlp/ffprobe subprocess, size/type checks | 3–4 days | 1 week |
| Process (ffmpeg pipeline, thumbnail, status) | 2–3 days | 4–5 days |
| Metadata (Gemini REST integration, draft CRUD) | 3 days | 1 week |
| OAuth + YouTube upload (largest integration risk) | 5–7 days | 2 weeks |
| History, settings, health | 1–2 days | 3 days |
| Rewrite the 146 tests (see §7) | 5–8 days | 2 weeks |
| Docker, CI, Trivy for Rust (`cargo audit`/`deny`), docs | 3–4 days | 1 week |
| Hardening, parity testing against the frontend, bug fixing | 4–5 days | 1.5 weeks |
| **Total** | **≈ 4–7 weeks** | **≈ 8–12 weeks** |

Estimated Rust size: roughly 3,500–5,000 lines (more verbose than Python because of explicit error types and SQL).

---

## 7. Testing, CI and project-process impact

- **The 146 pytest tests cannot be translated mechanically.** They run in-process against the FastAPI `TestClient` and use SQLAlchemy models directly. Options: (a) rewrite in Rust with real HTTP calls and a real SQLite file (consistent with the project's "no mocks" rule), or (b) convert the Python tests into language-neutral black-box HTTP tests that run against either backend, which also serves as the parity check during migration. Option (b) is recommended: it is the best protection against regressions.
- **CI changes:** replace ruff/pytest jobs with `cargo fmt`, `clippy`, `cargo test`; add `cargo audit` or `cargo deny`. Trivy already scans `Cargo.lock`. Cold Rust builds are slow (several minutes); use `cargo-chef` or cached layers.
- **AAH framework:** `manifest.yaml` declares the stack as `python,react`. Hooks, quality checks and test runners that assume `pytest`/`ruff` would need adapting; `CLAUDE.md` acknowledges non-Python stacks only for the env checker.
- **Side benefit:** a rewrite is a chance to fix existing weaknesses (below) instead of porting them.

### Existing issues noticed during this review (apply to the Python code today)

1. **Whole files are held in memory.** Uploads read up to 500 MB into RAM (`await file.read()`), and the YouTube upload reads the whole video into a `BytesIO` with `chunksize=-1`. Streaming from disk would fix both, in either language.
2. **Gemini model and SDK may be outdated.** The code uses `gemini-1.5-flash` through the `google-generativeai` package. Google has been retiring 1.5-generation models and moving to a newer SDK; verify the model still exists and update it. Worth checking regardless of language.
3. **MAC-derived encryption key** (see §5).

---

## 8. Options compared

| Option | What it means | Cost | Benefit | Fit |
|---|---|---|---|---|
| **A. Stay on Python, keep hardening** | Continue current approach (Trivy gates, dependency bumps, fix §7 items). | Low | Keeps working app; closes the security gaps that prompted the question. | **Best if the goal is security/stability.** |
| **B. Full rewrite in Rust** | Big-bang replacement behind the same API. | High (4–12 weeks) | Single static binary; much smaller runtime and vulnerability surface; lower memory; compile-time safety. | Good if Rust is a strategic choice. |
| **C. Incremental ("strangler")** | Run Rust and Python side by side, moving one router at a time behind a proxy. | Highest total (two stacks) | Lower per-step risk. | Poor value for a 19-endpoint app: the overhead exceeds the benefit. |
| **D. Rewrite only the risky pieces** | E.g. keep Python but move nothing. | n/a | n/a | No natural seam: the heavy work is already subprocesses, so there is nothing CPU-bound worth moving. |

### What you would actually gain from B

| Dimension | Python today | After Rust | Real impact for this app |
|---|---|---|---|
| Request/transcode speed | Dominated by `ffmpeg`, yt-dlp, Gemini and YouTube network time | Same | **Negligible** — those costs are outside the language. |
| Memory | Higher; whole-file buffering | Lower, and streaming is easy | Moderate (but fixable in Python too). |
| Image size / attack surface | ~66 Python packages in the lockfile; the first Trivy scan found 11 fixable HIGH/CRITICAL CVEs in the Python layer | One binary + ffmpeg + yt-dlp | **Real gain.** |
| Startup time | ~1–2 s | ~ms | Minor. |
| Type/memory safety | Runtime errors possible | Compile-time guarantees | Moderate. |
| Dev speed / hiring | Fast iteration, wide familiarity | Slower iteration, smaller talent pool | Cost. |

---

## 9. If you decide to proceed — suggested plan

1. **Freeze the contract.** Turn the existing tests plus `.aah/architecture/schema/*.yaml` into black-box HTTP parity tests that run against any backend.
2. **Spike the two risky integrations first (1 week):** the YouTube resumable upload and the Gemini REST call, plus the Python↔Rust encryption compatibility test. If any of these fail, stop early.
3. **Build in this order:** scaffold + env check + DB baseline → encryption → settings/health → ingest → process → metadata → OAuth → upload → history.
4. **Run both backends in CI** against the same parity suite; switch `docker-compose.yml` only when the suite is green.
5. **Ship** as new image tags first (`IMAGE_TAG`), keep the Python image available for rollback for at least one release.

## 10. Open questions for the decision

- What is the motivation (security surface, performance, skills, distribution)? It decides between options A and B.
- Is anyone on the team comfortable maintaining Rust long-term?
- Must existing users' stored YouTube connection and Gemini key survive the switch, or is reconnecting acceptable?
- Is the standalone `yt-dlp` binary acceptable in the image, or must Python remain?

---

*Crate names are listed from general knowledge of the Rust ecosystem; confirm current versions, licences and maintenance activity before committing to any of them.*
