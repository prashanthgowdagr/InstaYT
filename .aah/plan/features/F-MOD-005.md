## Id
F-MOD-005

## Title
Upload History Dashboard with Paginated Uploads Table

## Module Ref
MOD-005

## Description

MOD-005 delivers the Upload History Dashboard: a secondary screen accessible from the persistent top-nav bar that presents the user with a complete, filterable, sortable, and paginated record of all past YouTube upload attempts. The stack is **Python 3.11 / FastAPI / SQLAlchemy** on the backend and **React 18 / TypeScript / Tailwind CSS + shadcn/ui** on the frontend (see `.aah/architecture/architecture-overview.md §3 Backend / Frontend Split`).

**Backend — `backend/api/history.py`**

One read-only FastAPI route is added. `GET /api/history` accepts optional query parameters: `status` (filter to `pending`, `uploading`, `success`, or `failed`), `sort` (`newest` default, or `oldest`), `page` (1-indexed, default `1`), and `per_page` (default `20`, max `100`). The handler performs a parameterized SELECT on the `uploads` table LEFT JOINed with `metadata_drafts` on `uploads.metadata_id = metadata_drafts.id` to resolve the video title alongside each upload record. Results are ordered by `uploads.created_at DESC` by default. No new tables are introduced; see `.aah/architecture/data-model.md §2 MOD-005` for the read schema and `.aah/architecture/data-model.md §4 Storage & Access Patterns` for the `uploads` indexing strategy. The response conforms to `HistoryListResponse` in `schema/MOD-005-api-schema.yaml`.

**Frontend — `frontend/src/pages/HistoryPage.tsx`**

The page component implements wireframe screen `05-history-dashboard` (`.aah/architecture/applications_wireframes/05-history-dashboard.html`). It is registered at the `/history` React Router route accessible via the persistent TopNav History link. Layout and visual identity follow the "The Split" direction described in `.aah/architecture/design-spec.yaml → direction` and `.aah/architecture/design/direction.html`; all visual tokens are drawn exclusively from `design-spec.yaml → tokens` (color, type, spacing, radius). The screen has four labelled regions per `design-spec.yaml → screens[05-history-dashboard]`:

- **[A] History table** (hero, full-width) — columns: thumbnail placeholder, title (from `metadata_drafts`), upload date, colour-coded status badge, YouTube link, and an actions column. States: `loading`, `populated`, `empty` (delegates to region [C]).
- **[B] Filter bar** — status filter pills (All / Success / Failed) and a sort select (Newest first / Oldest first). Translates selection into `status=` and `sort=` query params on `GET /api/history`. States: `all`, `filtered`.
- **[C] Empty state** — hidden when rows exist; visible when `total=0`. States: `hidden`, `visible`.
- **[D] Pagination bar** — "Showing X of Y uploads" count and previous / page-number / next buttons. Translates clicks into `page=` and `per_page=` query params. States: `first-page`, `middle`, `last-page`.

The status badge is a reusable pill component rendering colour-coded labels for `pending`, `uploading`, `success`, and `failed`. YouTube links are rendered as anchor elements when `youtube_url` is non-null (`status=success`); the cell shows `—` for all other statuses.

**Behavioral expectations**

- Given the user clicks the History link in the persistent TopNav from any screen, when `HistoryPage` mounts at `/history`, then `GET /api/history?page=1&per_page=20` is issued and region [A] renders in the `loading` state (skeleton or spinner) until the response resolves.
- Given `GET /api/history` returns one or more records, when the response resolves, then region [A] renders in the `populated` state with one row per `HistoryItem`: thumbnail placeholder, `title` from `metadata_drafts` (falls back to an em-dash when the field is empty), `created_at` formatted as `YYYY-MM-DD HH:mm`, a colour-coded status badge for the upload's `status` value, and a clickable anchor to `youtube_url` when `status=success` or `—` otherwise.
- Given the history table is in the `populated` state, when the user clicks the `Success` filter pill in region [B], then `GET /api/history?status=success&page=1&per_page=20` is issued, the table re-renders with only `success` rows, and the `Success` pill is styled active; clicking `All` clears the filter and re-fetches without a `status` parameter.
- Given the history table is in the `populated` state, when the user selects `Oldest first` in the sort select in region [B], then `GET /api/history?sort=oldest` is issued and rows are ordered ascending by `created_at`; the default `Newest first` orders descending.
- Given `GET /api/history` returns `total=0`, when the response resolves, then region [A] enters the `empty` state, region [C] becomes visible showing the message "Your upload history will appear here after you publish your first YouTube Short", and region [D] is not rendered.
- Given the total record count exceeds `per_page`, when the user clicks a page-number button or the Next button in region [D], then `GET /api/history?page=<n>&per_page=20` is issued and the table re-renders with that page's rows; the pagination bar displays the correct "Showing X of Y uploads" summary.
- Given `GET /api/history` returns a 5xx response, when the error is received by the frontend, then an error banner is displayed in the page body and the table region is not rendered.
- Given `GET /api/history` is called with optional `status`, `sort`, `page`, and `per_page` query parameters, when `backend/api/history.py` executes, then it performs a parameterized SELECT on `uploads` LEFT JOIN `metadata_drafts` using SQLAlchemy ORM bind parameters (PY-SEC-002), applies any `status` filter via a bind parameter, orders by `uploads.created_at` in the requested direction, and returns a `HistoryListResponse` with `items`, `total`, `page`, `per_page`, and `total_pages` fields; `per_page` defaults to `20` and is capped at `100`.
- Given the application starts, when `DATABASE_URL` is absent from the environment, then `config/env_check.py` exits with `ERR_CDR_78_EX_CONFIG` naming `DATABASE_URL`; `DATABASE_URL` is present in `.env.example` with a safe placeholder (this registration is introduced by MOD-000; MOD-005 depends on it being in place before this module's code runs).
- Given the resolved design system is `frontend-design` (see `.aah/architecture/design-spec.yaml`) with direction rules and token palette defined in `design-spec.yaml → tokens`, when each required state of region [A] (`loading`, `populated`, `empty`) renders in `HistoryPage.tsx`, then only tokens from `design-spec.yaml → tokens` (color, type, spacing, radius) are used; no ad hoc hex values or pixel sizes outside the defined spacing scale appear in component styles.

## Layers

- api
- db
- ui

## Dependencies

- F-MOD-004

## API Contracts

```yaml
produces:
  - operation_id: list_upload_history
    schema_file: schema/MOD-005-api-schema.yaml
    request_schema: null
    response_schema: HistoryListResponse
```

## Required Env Variables

- DATABASE_URL — SQLite connection string

## Lint Config

## Test Config

- command: uv run --with pytest --with httpx --with pytest-anyio --directory backend python -m pytest tests/test_f_mod_005.py -v
- test_paths:
  - backend/tests/test_f_mod_005.py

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
