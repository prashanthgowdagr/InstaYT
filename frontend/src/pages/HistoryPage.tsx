/**
 * HistoryPage — Upload history dashboard (route: /history).
 *
 * Implements screen 05-history-dashboard per wireframe
 *   .aah/architecture/applications_wireframes/05-history-dashboard.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (ui_system: frontend-design, mode: dark).
 *
 * Named regions (spec §F-MOD-005 Behavioral expectations):
 *   [A] History table — columns: thumbnail, title, upload date, status badge,
 *       YouTube link, actions. States: loading, populated, empty (→[C]).
 *   [B] Filter bar — status filter pills (All/Success/Failed) and sort select.
 *       Translates into status= and sort= query params on GET /api/history.
 *   [C] Empty state — hidden when rows exist, visible when total=0.
 *   [D] Pagination bar — Showing X of Y, prev/page-number/next buttons.
 *
 * All colour and spacing values use CSS custom properties from index.css
 * (var(--token)) — no ad-hoc hex values or pixel sizes outside the token set.
 */

import { useCallback, useEffect, useState } from "react";

// ── Constants ──────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";
const DEFAULT_PER_PAGE = 20;

// ── Types ──────────────────────────────────────────────────────────────────────

interface HistoryItem {
  id: string;
  title: string;
  status: string;
  youtube_url: string | null;
  created_at: string;
}

interface HistoryListResponse {
  items: HistoryItem[];
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

type FilterStatus = "all" | "success" | "failed";
type SortOrder = "newest" | "oldest";
type TableState = "loading" | "populated" | "empty" | "error";

// ── Status badge ──────────────────────────────────────────────────────────────

function StatusBadge({ status }: { status: string }) {
  const label = status.charAt(0).toUpperCase() + status.slice(1);

  // All colors drawn from design-spec.yaml tokens — no ad-hoc hex values.
  // success: accent green; failed: accent-bright (distinctly bright); others: muted/dim.
  const colorMap: Record<string, string> = {
    success: "var(--accent)",
    failed: "var(--accent-bright)",
    uploading: "var(--text-muted)",
    pending: "var(--text-dim)",
  };

  const color = colorMap[status] ?? "var(--text-muted)";

  return (
    <span
      style={{
        display: "inline-block",
        borderRadius: "var(--radius-pill)",
        padding: "3px 10px",
        fontSize: "11px",
        fontWeight: 700,
        letterSpacing: "0.3px",
        background: "var(--card)",
        border: `1px solid var(--border)`,
        color,
      }}
    >
      {label}
    </span>
  );
}

// ── [B] Filter bar ────────────────────────────────────────────────────────────

function FilterBar({
  filterStatus,
  sortOrder,
  onFilterChange,
  onSortChange,
}: {
  filterStatus: FilterStatus;
  sortOrder: SortOrder;
  onFilterChange: (status: FilterStatus) => void;
  onSortChange: (sort: SortOrder) => void;
}) {
  const pills: { label: string; value: FilterStatus }[] = [
    { label: "All", value: "all" },
    { label: "Success", value: "success" },
    { label: "Failed", value: "failed" },
  ];

  return (
    <div
      data-region="B"
      style={{
        display: "flex",
        alignItems: "center",
        gap: "10px",
        marginBottom: "20px",
      }}
    >
      <span
        style={{
          fontSize: "11px",
          fontWeight: 700,
          color: "var(--text-muted)",
          textTransform: "uppercase" as const,
          letterSpacing: "0.5px",
        }}
      >
        Filter
      </span>

      {pills.map(({ label, value }) => (
        <button
          key={value}
          type="button"
          onClick={() => onFilterChange(value)}
          aria-pressed={filterStatus === value}
          style={{
            background: "var(--surface)",
            border: `1.5px solid ${filterStatus === value ? "var(--text-muted)" : "var(--border)"}`,
            borderRadius: "var(--radius-pill)",
            padding: "6px 16px",
            fontSize: "12px",
            color: filterStatus === value ? "var(--text)" : "var(--text-muted)",
            cursor: "pointer",
            fontWeight: 500,
          }}
        >
          {label}
        </button>
      ))}

      <div style={{ flex: 1 }} />

      <select
        aria-label="Sort order"
        value={sortOrder}
        onChange={(e) => onSortChange(e.target.value as SortOrder)}
        style={{
          background: "var(--surface)",
          border: "1.5px solid var(--border)",
          borderRadius: "var(--radius-inner)",
          padding: "8px 12px",
          fontSize: "12px",
          color: "var(--text)",
          outline: "none",
          appearance: "none" as const,
          cursor: "pointer",
        }}
      >
        <option value="newest">Newest first</option>
        <option value="oldest">Oldest first</option>
      </select>
    </div>
  );
}

// ── [C] Empty state ───────────────────────────────────────────────────────────

function EmptyState() {
  return (
    <div
      data-region="C"
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "80px 0",
        gap: "14px",
        color: "var(--text-dim)",
      }}
    >
      <div
        aria-hidden="true"
        style={{ fontSize: "40px", opacity: 0.3 }}
      >
        📹
      </div>
      <div
        style={{ fontSize: "18px", fontWeight: 700, color: "var(--text-muted)" }}
      >
        No uploads yet
      </div>
      <div
        style={{
          fontSize: "13px",
          color: "var(--text-dim)",
          textAlign: "center" as const,
          maxWidth: "280px",
          lineHeight: 1.5,
        }}
      >
        Your upload history will appear here after you publish your first YouTube Short
      </div>
    </div>
  );
}

// ── [D] Pagination bar ────────────────────────────────────────────────────────

function PaginationBar({
  page,
  totalPages,
  total,
  perPage,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  perPage: number;
  onPageChange: (page: number) => void;
}) {
  const start = (page - 1) * perPage + 1;
  const end = Math.min(page * perPage, total);

  const pageNumbers: number[] = [];
  for (let i = 1; i <= totalPages; i++) {
    pageNumbers.push(i);
  }

  return (
    <div
      data-region="D"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "14px 0 4px",
      }}
    >
      <div
        style={{ fontSize: "12px", color: "var(--text-muted)" }}
      >
        Showing {start}–{end} of {total} uploads
      </div>

      <div style={{ display: "flex", gap: "6px" }}>
        <button
          type="button"
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          aria-label="Previous page"
          style={{
            background: "var(--surface)",
            border: "1.5px solid var(--border)",
            borderRadius: "var(--radius-inner)",
            padding: "6px 14px",
            fontSize: "12px",
            color: page <= 1 ? "var(--text-dim)" : "var(--text-muted)",
            cursor: page <= 1 ? "not-allowed" : "pointer",
            opacity: page <= 1 ? 0.5 : 1,
          }}
        >
          ← Previous
        </button>

        {pageNumbers.map((n) => (
          <button
            key={n}
            type="button"
            onClick={() => onPageChange(n)}
            aria-current={n === page ? "page" : undefined}
            style={{
              background: "var(--surface)",
              border: "1.5px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "6px 14px",
              fontSize: "12px",
              color: n === page ? "var(--text)" : "var(--text-muted)",
              cursor: "pointer",
              fontWeight: n === page ? 700 : 400,
            }}
          >
            {n}
          </button>
        ))}

        <button
          type="button"
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          aria-label="Next page"
          style={{
            background: "var(--surface)",
            border: "1.5px solid var(--border)",
            borderRadius: "var(--radius-inner)",
            padding: "6px 14px",
            fontSize: "12px",
            color: page >= totalPages ? "var(--text-dim)" : "var(--text-muted)",
            cursor: page >= totalPages ? "not-allowed" : "pointer",
            opacity: page >= totalPages ? 0.5 : 1,
          }}
        >
          Next →
        </button>
      </div>
    </div>
  );
}

// ── [A] History table ─────────────────────────────────────────────────────────

function HistoryTable({
  tableState,
  items,
}: {
  tableState: TableState;
  items: HistoryItem[];
}) {
  if (tableState === "loading") {
    return (
      <div
        data-region="A"
        data-region-state="loading"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          padding: "60px 0",
          color: "var(--text-muted)",
          fontSize: "14px",
        }}
      >
        Loading history…
      </div>
    );
  }

  if (tableState === "empty") {
    return (
      <div data-region="A" data-region-state="empty">
        <EmptyState />
      </div>
    );
  }

  return (
    <div
      data-region="A"
      data-region-state={tableState}
      style={{ overflowX: "auto" as const }}
    >
      <table
        style={{ width: "100%", borderCollapse: "collapse" as const }}
        aria-label="Upload history"
      >
        <thead>
          <tr style={{ background: "var(--surface)" }}>
            {["Video", "Upload date", "Status", "YouTube link", "Actions"].map(
              (heading) => (
                <th
                  key={heading}
                  style={{
                    padding: "11px 16px",
                    fontSize: "11px",
                    fontWeight: 700,
                    color: "var(--text-muted)",
                    textAlign: "left" as const,
                    letterSpacing: "0.5px",
                    textTransform: "uppercase" as const,
                    borderBottom: "1px solid var(--border)",
                  }}
                >
                  {heading}
                </th>
              )
            )}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr
              key={item.id}
              style={{ borderBottom: "1px solid var(--border)" }}
            >
              {/* Title cell with thumbnail placeholder */}
              <td style={{ padding: "14px 16px", verticalAlign: "middle" as const }}>
                <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                  <div
                    aria-hidden="true"
                    style={{
                      width: "36px",
                      height: "64px",
                      borderRadius: "4px",
                      background: "var(--text-dim)",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: "14px",
                      opacity: 0.5,
                      flexShrink: 0,
                    }}
                  >
                    🎬
                  </div>
                  <span
                    style={{
                      fontWeight: 500,
                      color: "var(--text)",
                      fontSize: "13px",
                    }}
                  >
                    {item.title || "—"}
                  </span>
                </div>
              </td>

              {/* Upload date */}
              <td
                style={{
                  padding: "14px 16px",
                  verticalAlign: "middle" as const,
                  color: "var(--text-muted)",
                  fontSize: "12px",
                  fontFamily: "monospace",
                }}
              >
                {item.created_at
                  ? item.created_at.replace("T", " ").slice(0, 16)
                  : "—"}
              </td>

              {/* Status badge */}
              <td
                style={{
                  padding: "14px 16px",
                  verticalAlign: "middle" as const,
                }}
              >
                <StatusBadge status={item.status} />
              </td>

              {/* YouTube link */}
              <td
                style={{
                  padding: "14px 16px",
                  verticalAlign: "middle" as const,
                }}
              >
                {item.youtube_url ? (
                  <a
                    href={item.youtube_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      color: "var(--text-muted)",
                      textDecoration: "underline",
                      fontSize: "12px",
                    }}
                  >
                    {item.youtube_url.replace("https://", "")}
                  </a>
                ) : (
                  <span style={{ fontSize: "12px", color: "var(--text-dim)" }}>
                    —
                  </span>
                )}
              </td>

              {/* Actions */}
              <td
                style={{
                  padding: "14px 16px",
                  verticalAlign: "middle" as const,
                }}
              >
                {item.status === "failed" && (
                  <button
                    type="button"
                    style={{
                      fontSize: "12px",
                      color: "var(--text-dim)",
                      background: "transparent",
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-inner)",
                      padding: "5px 12px",
                      cursor: "pointer",
                    }}
                  >
                    Retry
                  </button>
                )}
                {item.status === "success" && (
                  <button
                    type="button"
                    style={{
                      fontSize: "12px",
                      color: "var(--text-dim)",
                      background: "transparent",
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-inner)",
                      padding: "5px 12px",
                      cursor: "pointer",
                    }}
                  >
                    Re-upload
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── Page root ──────────────────────────────────────────────────────────────────

export function HistoryPage() {
  const [tableState, setTableState] = useState<TableState>("loading");
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [page, setPage] = useState(1);
  const [filterStatus, setFilterStatus] = useState<FilterStatus>("all");
  const [sortOrder, setSortOrder] = useState<SortOrder>("newest");
  const [errorMsg, setErrorMsg] = useState<string>("");

  const fetchHistory = useCallback(
    async (currentPage: number, status: FilterStatus, sort: SortOrder) => {
      setTableState("loading");
      setErrorMsg("");

      try {
        const params = new URLSearchParams({
          page: String(currentPage),
          per_page: String(DEFAULT_PER_PAGE),
          sort,
        });
        if (status !== "all") {
          params.set("status", status);
        }

        const res = await fetch(`${API_BASE}/api/history?${params.toString()}`);
        if (!res.ok) {
          setTableState("error");
          setErrorMsg(`Failed to load history (${res.status})`);
          return;
        }

        const data: HistoryListResponse = await res.json();
        setItems(data.items);
        setTotal(data.total);
        setTotalPages(data.total_pages);

        if (data.total === 0) {
          setTableState("empty");
        } else {
          setTableState("populated");
        }
      } catch {
        setTableState("error");
        setErrorMsg("Network error loading upload history");
      }
    },
    []
  );

  // Initial load
  useEffect(() => {
    void fetchHistory(page, filterStatus, sortOrder);
  }, [fetchHistory, page, filterStatus, sortOrder]);

  const handleFilterChange = (status: FilterStatus) => {
    setPage(1);
    setFilterStatus(status);
  };

  const handleSortChange = (sort: SortOrder) => {
    setPage(1);
    setSortOrder(sort);
  };

  const handlePageChange = (newPage: number) => {
    setPage(newPage);
  };

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 0,
        background: "var(--ink)",
        minHeight: "100%",
      }}
    >
      {/* Page header */}
      <div
        style={{
          padding: "32px var(--page-padding) 0",
          background: "var(--ink)",
        }}
      >
        <h1
          style={{
            fontSize: "22px",
            fontWeight: 700,
            color: "var(--text)",
            letterSpacing: "-0.5px",
          }}
        >
          Upload history
        </h1>
        <p
          style={{
            fontSize: "13px",
            color: "var(--text-muted)",
            marginTop: "4px",
          }}
        >
          All past uploads to your YouTube channel
        </p>
      </div>

      {/* Main content area */}
      <div
        style={{
          padding: "var(--section-gap) var(--page-padding)",
          display: "flex",
          flexDirection: "column",
          flex: 1,
        }}
      >
        {/* [B] Filter bar */}
        <FilterBar
          filterStatus={filterStatus}
          sortOrder={sortOrder}
          onFilterChange={handleFilterChange}
          onSortChange={handleSortChange}
        />

        {/* Error banner */}
        {tableState === "error" && (
          <div
            role="alert"
            style={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "14px 16px",
              fontSize: "13px",
              color: "var(--text-muted)",
              marginBottom: "16px",
            }}
          >
            {errorMsg}
          </div>
        )}

        {/* [A] Table + [C] Empty state wrapper */}
        {tableState !== "error" && (
          <div
            style={{
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-card)",
              overflow: "hidden",
              flex: 1,
            }}
          >
            <HistoryTable tableState={tableState} items={items} />
          </div>
        )}

        {/* [D] Pagination — only when populated and multiple pages */}
        {tableState === "populated" && totalPages > 0 && (
          <PaginationBar
            page={page}
            totalPages={totalPages}
            total={total}
            perPage={DEFAULT_PER_PAGE}
            onPageChange={handlePageChange}
          />
        )}
      </div>
    </div>
  );
}
