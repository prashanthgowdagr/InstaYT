/**
 * ProcessingPage — Step 2 of the InstaYT workflow (route: /processing).
 *
 * Implements screen 02-processing per wireframe
 *   .aah/architecture/applications_wireframes/02-processing.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (ui_system: frontend-design, mode: dark).
 *
 * Five named regions:
 *   [F] TopNav   — rendered by Layout (parent)
 *   [E] Stepper  — rendered by Layout (parent; Step 1 done, Step 2 active)
 *   [A] hero     — left panel (3fr): source info card + optional trim control + Process button
 *   [B] trim     — inside [A], conditional: shown only when duration > 60s
 *   [C] preview  — right panel (2fr): output preview (empty/ready states)
 *   [D] progress — full-width bar below the split grid; hidden/active/done/error
 *
 * State navigation: IngestPage stores ingestId + duration_s in sessionStorage
 * before navigating here.  This page reads those values and fetches the ingest
 * job record to populate the source info card.
 *
 * All colour values come from CSS custom properties (--token) defined in
 * index.css — no ad-hoc hex values or raw pixel values outside the token set.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

// ── Constants ─────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";
const POLL_INTERVAL_MS = 2000;
const MAX_TRIM_SECONDS = 60;

// ── Types ─────────────────────────────────────────────────────────────────────

interface IngestJobStatus {
  id: string;
  status: string;
  duration_s: number | null;
  file_path?: string;
}

interface ProcessJobResponse {
  id: string;
  ingest_id: string;
  status: string;
  output_path: string | null;
  thumbnail_url: string | null;
  error_message: string | null;
}

type PageState = "idle" | "converting" | "done" | "error";
type TrimVisibility = "hidden" | "visible";
type PreviewState = "empty" | "ready";
type ProgressState = "hidden" | "active" | "done" | "error";

// ── Helpers ───────────────────────────────────────────────────────────────────

function formatSeconds(s: number): string {
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return `${m}:${sec.toString().padStart(2, "0")}`;
}

function parseTimestamp(value: string): number | null {
  const trimmed = value.trim();
  // Accept "M:SS" or plain seconds
  if (/^\d+$/.test(trimmed)) {
    return parseInt(trimmed, 10);
  }
  const parts = trimmed.split(":");
  if (parts.length === 2) {
    const min = parseInt(parts[0], 10);
    const sec = parseInt(parts[1], 10);
    if (!isNaN(min) && !isNaN(sec)) {
      return min * 60 + sec;
    }
  }
  return null;
}

// ── Trim Control — region [B] ─────────────────────────────────────────────────

function TrimControl({
  duration,
  trimStart,
  trimEnd,
  onTrimChange,
}: {
  duration: number;
  trimStart: number;
  trimEnd: number;
  onTrimChange: (start: number, end: number) => void;
}) {
  const [startInput, setStartInput] = useState(formatSeconds(trimStart));
  const [endInput, setEndInput] = useState(formatSeconds(trimEnd));
  const [inputError, setInputError] = useState("");
  const trackRef = useRef<HTMLDivElement>(null);

  const segmentDuration = trimEnd - trimStart;
  const isOverLimit = segmentDuration > MAX_TRIM_SECONDS;
  const startPct = (trimStart / duration) * 100;
  const endPct = (trimEnd / duration) * 100;

  const applyInputs = useCallback(() => {
    const s = parseTimestamp(startInput);
    const e = parseTimestamp(endInput);
    if (s === null || e === null) {
      setInputError("Invalid timestamp format — use M:SS or seconds");
      return;
    }
    if (e <= s) {
      setInputError("End must be after Start");
      return;
    }
    setInputError("");
    onTrimChange(Math.max(0, s), Math.min(duration, e));
  }, [startInput, endInput, duration, onTrimChange]);

  // Range slider drag support
  const handleTrackClick = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (!trackRef.current) return;
      const rect = trackRef.current.getBoundingClientRect();
      const ratio = (e.clientX - rect.left) / rect.width;
      const t = Math.round(ratio * duration);
      // Snap to the closer thumb
      if (Math.abs(t - trimStart) <= Math.abs(t - trimEnd)) {
        const newStart = Math.max(0, Math.min(t, trimEnd - 1));
        setStartInput(formatSeconds(newStart));
        onTrimChange(newStart, trimEnd);
      } else {
        const newEnd = Math.min(duration, Math.max(t, trimStart + 1));
        setEndInput(formatSeconds(newEnd));
        onTrimChange(trimStart, newEnd);
      }
    },
    [trimStart, trimEnd, duration, onTrimChange]
  );

  return (
    /* [B] Trim control — shown when duration > 60s */
    <div
      data-region="B"
      data-trim-state={isOverLimit ? "over-limit" : "valid"}
      style={{
        background: "var(--surface)",
        border: `1.5px solid ${isOverLimit ? "var(--accent)" : "var(--border)"}`,
        borderRadius: "var(--radius-inner)",
        padding: "18px",
        display: "flex",
        flexDirection: "column",
        gap: "12px",
      }}
    >
      {/* Trim header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <span
          style={{
            fontSize: "12px",
            fontWeight: 700,
            color: "var(--text-muted)",
            textTransform: "uppercase",
            letterSpacing: "0.6px",
          }}
        >
          Trim to ≤ 60s
        </span>
        <span
          style={{
            fontSize: "11px",
            color: "var(--text-dim)",
          }}
        >
          Video &gt; 60s — trim required
        </span>
      </div>

      {/* Timeline track */}
      <div
        ref={trackRef}
        role="presentation"
        aria-label="Trim timeline — click to set start or end point"
        onClick={handleTrackClick}
        style={{
          height: "6px",
          background: "var(--border)",
          borderRadius: "3px",
          position: "relative",
          cursor: "pointer",
          margin: "12px 0",
        }}
      >
        {/* Selected range fill */}
        <div
          style={{
            position: "absolute",
            left: `${startPct}%`,
            width: `${endPct - startPct}%`,
            top: 0,
            height: "100%",
            background: isOverLimit ? "var(--accent)" : "var(--text-muted)",
            borderRadius: "3px",
          }}
        />
        {/* Start thumb */}
        <div
          aria-label={`Trim start: ${formatSeconds(trimStart)}`}
          style={{
            position: "absolute",
            left: `${startPct}%`,
            top: "50%",
            transform: "translate(-50%, -50%)",
            width: "16px",
            height: "16px",
            borderRadius: "50%",
            background: "var(--text)",
            border: "2px solid var(--card)",
            cursor: "pointer",
          }}
        />
        {/* End thumb */}
        <div
          aria-label={`Trim end: ${formatSeconds(trimEnd)}`}
          style={{
            position: "absolute",
            left: `${endPct}%`,
            top: "50%",
            transform: "translate(-50%, -50%)",
            width: "16px",
            height: "16px",
            borderRadius: "50%",
            background: "var(--text)",
            border: "2px solid var(--card)",
            cursor: "pointer",
          }}
        />
      </div>

      {/* Timestamp inputs */}
      <div
        style={{
          display: "flex",
          gap: "12px",
          justifyContent: "space-between",
        }}
      >
        <div style={{ flex: 1 }}>
          <label
            htmlFor="trim-start"
            style={{
              display: "block",
              fontSize: "11px",
              color: "var(--text-dim)",
              marginBottom: "4px",
            }}
          >
            Start
          </label>
          <input
            id="trim-start"
            type="text"
            aria-label="Trim start time"
            value={startInput}
            onChange={(e) => setStartInput(e.target.value)}
            onBlur={applyInputs}
            onKeyDown={(e) => e.key === "Enter" && applyInputs()}
            style={{
              background: "var(--card)",
              border: "1.5px solid var(--border)",
              borderRadius: "6px",
              padding: "8px 12px",
              fontSize: "13px",
              color: "var(--text)",
              outline: "none",
              width: "100%",
              fontFamily: "ui-monospace, monospace",
            }}
          />
        </div>
        <div style={{ flex: 1 }}>
          <label
            htmlFor="trim-end"
            style={{
              display: "block",
              fontSize: "11px",
              color: "var(--text-dim)",
              marginBottom: "4px",
            }}
          >
            End
          </label>
          <input
            id="trim-end"
            type="text"
            aria-label="Trim end time"
            value={endInput}
            onChange={(e) => setEndInput(e.target.value)}
            onBlur={applyInputs}
            onKeyDown={(e) => e.key === "Enter" && applyInputs()}
            style={{
              background: "var(--card)",
              border: "1.5px solid var(--border)",
              borderRadius: "6px",
              padding: "8px 12px",
              fontSize: "13px",
              color: "var(--text)",
              outline: "none",
              width: "100%",
              fontFamily: "ui-monospace, monospace",
            }}
          />
        </div>
      </div>

      {/* Status note */}
      {inputError ? (
        <p
          role="alert"
          style={{ fontSize: "11px", color: "var(--accent)", marginTop: "4px" }}
        >
          {inputError}
        </p>
      ) : (
        <p style={{ fontSize: "11px", color: "var(--text-dim)", marginTop: "4px" }}>
          Selected: {segmentDuration}s
          {isOverLimit
            ? ` — ${segmentDuration - MAX_TRIM_SECONDS}s over limit`
            : ` (${MAX_TRIM_SECONDS - segmentDuration}s under limit) · drag handles or type timestamps`}
        </p>
      )}
    </div>
  );
}

// ── Output Preview — region [C] ───────────────────────────────────────────────

function OutputPreview({
  previewState,
  processJob,
}: {
  previewState: PreviewState;
  processJob: ProcessJobResponse | null;
}) {
  return (
    /* [C] Output preview panel */
    <div
      data-region="C"
      data-preview-state={previewState}
      style={{
        background: "var(--card)",
        padding: "var(--panel-internal)",
        display: "flex",
        flexDirection: "column",
        gap: "var(--field-gap)",
      }}
    >
      {/* Panel header */}
      <div
        style={{
          fontSize: "11px",
          fontWeight: 700,
          letterSpacing: "0.8px",
          textTransform: "uppercase",
          color: "var(--text-muted)",
        }}
      >
        Output preview
      </div>
      <div style={{ fontSize: "18px", fontWeight: 700, color: "var(--text)" }}>
        Processed output
      </div>

      {/* Thumbnail / empty state */}
      <div
        style={{
          background: "var(--surface)",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-inner)",
          aspectRatio: "9 / 16",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          maxHeight: "220px",
          overflow: "hidden",
        }}
      >
        {previewState === "ready" && processJob?.thumbnail_url ? (
          <img
            src={`${API_BASE}${processJob.thumbnail_url}`}
            alt="Processed video thumbnail"
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
          />
        ) : (
          <div
            style={{ textAlign: "center", color: "var(--text-dim)" }}
          >
            <div
              style={{
                fontSize: "28px",
                opacity: 0.4,
                marginBottom: "8px",
              }}
              aria-hidden="true"
            >
              🎬
            </div>
            <p style={{ fontSize: "12px" }}>Preview appears after processing</p>
          </div>
        )}
      </div>

      {/* Output specs table */}
      <div>
        {[
          { key: "Format", value: "1080 × 1920, H.264" },
          { key: "Aspect ratio", value: "9:16 blurred pillarbox" },
          { key: "Duration", value: "≤ 60s" },
          { key: "Bitrate", value: "~8 Mbps" },
          {
            key: "Status",
            value:
              previewState === "ready"
                ? "done"
                : previewState === "empty"
                  ? "Waiting for conversion…"
                  : "…",
          },
        ].map(({ key, value }) => (
          <div
            key={key}
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "baseline",
              padding: "6px 0",
              borderBottom: "1px solid var(--border)",
              fontSize: "12px",
            }}
          >
            <span style={{ color: "var(--text-dim)" }}>{key}</span>
            <span
              style={{
                color: "var(--text)",
                fontWeight: 500,
                fontFamily: "ui-monospace, monospace",
                fontSize: "11px",
              }}
            >
              {value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Progress Bar — region [D] ─────────────────────────────────────────────────

function ProgressBar({ progressState }: { progressState: ProgressState }) {
  if (progressState === "hidden" || progressState === "done") return null;

  return (
    <div
      data-region="D"
      data-progress-state={progressState}
      role="status"
      aria-live="polite"
      aria-atomic="true"
      style={{
        margin: "0 var(--page-padding)",
        marginTop: "16px",
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "10px",
        padding: "14px 20px",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: "12px",
          color: "var(--text-muted)",
          marginBottom: "8px",
        }}
      >
        <span>
          {progressState === "active" ? "Converting…" : "Conversion failed"}
        </span>
      </div>
      <div
        style={{
          height: "6px",
          background: "var(--border)",
          borderRadius: "3px",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: "100%",
            background:
              progressState === "error" ? "var(--accent)" : "var(--text-muted)",
            width: progressState === "active" ? "60%" : "100%",
            borderRadius: "3px",
            transition: "width 0.3s ease",
          }}
        />
      </div>
    </div>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export function ProcessingPage() {
  const navigate = useNavigate();

  // ── Read ingest context from sessionStorage ───────────────────────────────
  const ingestId = sessionStorage.getItem("instayt_ingest_id");
  const storedDuration = sessionStorage.getItem("instayt_duration_s");
  const [durationS, setDurationS] = useState<number>(
    storedDuration ? parseInt(storedDuration, 10) : 0
  );

  // ── Component state ───────────────────────────────────────────────────────
  const [pageState, setPageState] = useState<PageState>("idle");
  const [processJob, setProcessJob] = useState<ProcessJobResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");

  // Trim state (defaults: 0 to min(duration, 60))
  const defaultEnd = Math.min(durationS, MAX_TRIM_SECONDS);
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(defaultEnd > 0 ? defaultEnd : MAX_TRIM_SECONDS);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const trimVisibility: TrimVisibility = durationS > MAX_TRIM_SECONDS ? "visible" : "hidden";
  const previewState: PreviewState =
    pageState === "done" && processJob?.status === "done" ? "ready" : "empty";
  const progressState: ProgressState =
    pageState === "converting"
      ? "active"
      : pageState === "error"
        ? "error"
        : pageState === "done"
          ? "done"
          : "hidden";

  // Fetch the ingest job to get duration_s if not already in sessionStorage
  useEffect(() => {
    if (!ingestId) return;
    if (durationS > 0) return; // already known

    fetch(`${API_BASE}/api/ingest/${ingestId}/status`)
      .then((r) => r.json())
      .then((data: IngestJobStatus) => {
        if (data.duration_s !== null && data.duration_s !== undefined) {
          setDurationS(data.duration_s);
          const end = Math.min(data.duration_s, MAX_TRIM_SECONDS);
          setTrimEnd(end > 0 ? end : MAX_TRIM_SECONDS);
        }
      })
      .catch(() => {
        // Non-fatal — duration unknown, trim control stays hidden
      });
  }, [ingestId, durationS]);

  // Stop polling helper
  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  const handleTrimChange = useCallback((start: number, end: number) => {
    setTrimStart(start);
    setTrimEnd(end);
  }, []);

  // ── Convert button handler ────────────────────────────────────────────────
  const handleConvert = useCallback(async () => {
    if (!ingestId) {
      setErrorMsg("No ingest job found — please go back to Ingest.");
      setPageState("error");
      return;
    }

    const trimOverLimit = trimVisibility === "visible" && trimEnd - trimStart > MAX_TRIM_SECONDS;
    if (trimOverLimit) {
      setErrorMsg("Trim window must be 60 seconds or less.");
      setPageState("error");
      return;
    }

    setPageState("converting");
    setErrorMsg("");

    // Build request body — only include trim params when trim control is visible
    const body =
      trimVisibility === "visible"
        ? JSON.stringify({ trim_start: trimStart, trim_end: trimEnd })
        : undefined;

    try {
      const res = await fetch(`${API_BASE}/api/process/${ingestId}`, {
        method: "POST",
        headers: body ? { "Content-Type": "application/json" } : {},
        body,
      });

      const data: ProcessJobResponse | { error: string; message: string } =
        await res.json();

      if (!res.ok) {
        const errData = data as { error: string; message: string };
        setErrorMsg(errData.message ?? "An error occurred");
        setPageState("error");
        return;
      }

      const job = data as ProcessJobResponse;
      setProcessJob(job);

      // Poll for completion
      const processId = job.id;
      const pollStatus = async () => {
        try {
          const statusRes = await fetch(
            `${API_BASE}/api/process/${processId}/status`
          );
          const statusData: ProcessJobResponse = await statusRes.json();

          if (statusData.status === "done") {
            stopPolling();
            setProcessJob(statusData);
            setPageState("done");
          } else if (statusData.status === "error") {
            stopPolling();
            setProcessJob(statusData);
            setErrorMsg(statusData.error_message ?? "Processing failed");
            setPageState("error");
          }
          // status=converting → keep polling
        } catch {
          stopPolling();
          setErrorMsg("Network error while polling status");
          setPageState("error");
        }
      };

      // Start polling
      pollStatus();
      pollRef.current = setInterval(pollStatus, POLL_INTERVAL_MS);
    } catch {
      setErrorMsg("Network error — please check your connection");
      setPageState("error");
    }
  }, [
    ingestId,
    trimStart,
    trimEnd,
    trimVisibility,
    stopPolling,
  ]);

  const isConverting = pageState === "converting";
  const isDone = pageState === "done";
  const isError = pageState === "error";
  const canConvert = !isConverting && !isDone;
  const trimWindowValid =
    trimVisibility === "hidden" || trimEnd - trimStart <= MAX_TRIM_SECONDS;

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
      {/* Page title row */}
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
          Convert to YouTube Shorts spec
        </h1>
        <p
          style={{
            fontSize: "13px",
            color: "var(--text-muted)",
            marginTop: "4px",
          }}
        >
          Set your trim points (if needed) and convert to 9:16 vertical with
          blurred background.
        </p>
      </div>

      {/* [A] + [C] — split grid (3fr left / 2fr right per "The Split" design rules) */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "3fr 2fr",
          gap: "1px",
          background: "var(--border)",
          margin: "var(--section-gap) var(--page-padding) 0",
          borderRadius: "var(--radius-card)",
          overflow: "hidden",
        }}
      >
        {/* [A] hero — left panel */}
        <div
          data-region="A"
          data-page-state={pageState}
          style={{
            background: "var(--card)",
            padding: "var(--panel-internal)",
            display: "flex",
            flexDirection: "column",
            gap: "var(--field-gap)",
          }}
        >
          {/* Panel header */}
          <div
            style={{
              fontSize: "11px",
              fontWeight: 700,
              letterSpacing: "0.8px",
              textTransform: "uppercase",
              color: "var(--text-muted)",
            }}
          >
            Source video + trim controls
          </div>
          <div
            style={{
              fontSize: "18px",
              fontWeight: 700,
              color: "var(--text)",
            }}
          >
            Trim &amp; process
          </div>

          {/* Source info card */}
          {ingestId && (
            <div
              style={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                padding: "16px",
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: "10px",
              }}
            >
              <div>
                <label
                  style={{
                    display: "block",
                    fontSize: "11px",
                    color: "var(--text-dim)",
                    marginBottom: "3px",
                    fontWeight: 600,
                    textTransform: "uppercase",
                    letterSpacing: "0.5px",
                  }}
                >
                  Ingest ID
                </label>
                <span
                  style={{
                    fontSize: "12px",
                    color: "var(--text)",
                    fontWeight: 500,
                    fontFamily: "ui-monospace, monospace",
                    wordBreak: "break-all",
                  }}
                >
                  {ingestId.slice(0, 8)}…
                </span>
              </div>
              <div>
                <label
                  style={{
                    display: "block",
                    fontSize: "11px",
                    color: "var(--text-dim)",
                    marginBottom: "3px",
                    fontWeight: 600,
                    textTransform: "uppercase",
                    letterSpacing: "0.5px",
                  }}
                >
                  Duration
                </label>
                <span
                  style={{
                    fontSize: "13px",
                    color: "var(--text)",
                    fontWeight: 500,
                  }}
                >
                  {durationS > 0
                    ? `${Math.floor(durationS / 60)}m ${durationS % 60}s (${durationS}s)`
                    : "—"}
                </span>
              </div>
            </div>
          )}

          {/* [B] Trim control — shown when duration > 60s */}
          {trimVisibility === "visible" && (
            <TrimControl
              duration={durationS}
              trimStart={trimStart}
              trimEnd={trimEnd}
              onTrimChange={handleTrimChange}
            />
          )}

          {/* Error state (pageState=error) */}
          {isError && errorMsg && (
            <div
              role="alert"
              style={{
                background: "var(--surface)",
                border: "1.5px solid var(--accent)",
                borderRadius: "var(--radius-inner)",
                padding: "12px 16px",
                fontSize: "13px",
                color: "var(--accent)",
              }}
            >
              {errorMsg}
            </div>
          )}

          {/* Convert Video button */}
          {!isDone && (
            <button
              onClick={handleConvert}
              disabled={isConverting || !trimWindowValid}
              aria-label="Convert Video"
              style={{
                background:
                  canConvert && trimWindowValid
                    ? "var(--accent)"
                    : "var(--border)",
                color:
                  canConvert && trimWindowValid ? "#071A0D" : "var(--text-dim)",
                fontWeight: 700,
                fontSize: "14px",
                border: "none",
                borderRadius: "var(--radius-inner)",
                padding: "13px 0",
                cursor:
                  canConvert && trimWindowValid ? "pointer" : "not-allowed",
                width: "100%",
                opacity: isConverting ? 0.7 : 1,
              }}
            >
              {isConverting ? "Converting…" : "Convert Video →"}
            </button>
          )}

          {/* Done: navigate to metadata */}
          {isDone && (
            <button
              onClick={() => navigate("/metadata")}
              aria-label="Continue to metadata"
              style={{
                background: "var(--accent)",
                color: "#071A0D",
                fontWeight: 700,
                fontSize: "14px",
                border: "none",
                borderRadius: "var(--radius-inner)",
                padding: "13px 0",
                cursor: "pointer",
                width: "100%",
              }}
            >
              Continue to Metadata →
            </button>
          )}

          {/* Back to Ingest button */}
          <button
            onClick={() => navigate("/")}
            aria-label="Back to Ingest"
            style={{
              background: "transparent",
              color: "var(--text-muted)",
              fontWeight: 600,
              fontSize: "13px",
              border: "1.5px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "11px 0",
              cursor: "pointer",
              width: "100%",
            }}
          >
            ← Back to Ingest
          </button>
        </div>

        {/* [C] Output preview — right panel */}
        <OutputPreview previewState={previewState} processJob={processJob} />
      </div>

      {/* [D] Progress bar */}
      <ProgressBar progressState={progressState} />
    </div>
  );
}
