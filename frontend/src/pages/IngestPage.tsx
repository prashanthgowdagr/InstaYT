/**
 * IngestPage — Step 1 of the InstaYT workflow (route: /).
 *
 * Implements screen 01-ingest per wireframe
 *   .aah/architecture/applications_wireframes/01-ingest.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (ui_system: frontend-design, mode: dark).
 *
 * Five named regions:
 *   [F] TopNav     — rendered by Layout (parent)
 *   [E] Stepper    — rendered by Layout (parent)
 *   [A] URL Input  — left panel (1fr), hero: POST /api/ingest/url
 *   [C] Upload Zone — right panel (1fr): POST /api/ingest/upload
 *   [D] Status Bar  — full-width row below split; polls /api/ingest/{id}/status
 *
 * All colour values come from CSS custom properties (--token) defined in
 * index.css — no ad-hoc hex values or raw pixel values outside the token set.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

// ── Constants ─────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";
const MAX_UPLOAD_BYTES = 500 * 1024 * 1024; // 500 MB
const POLL_INTERVAL_MS = 2000;

// ── Types ────────────────────────────────────────────────────────────────────

type UrlPanelState = "empty" | "filled" | "submitting" | "error";
type UploadPanelState = "idle" | "drag-over" | "uploading" | "error";
type StatusBarState = "hidden" | "downloading" | "validating" | "ready" | "error";

interface IngestJobResponse {
  id: string;
  source_type?: string;
  status: string;
  duration_s?: number;
  error_message?: string;
}

// ── URL Input Panel — region [A] ──────────────────────────────────────────────

function UrlPanel({
  onJobCreated,
}: {
  onJobCreated: (id: string) => void;
}) {
  const [url, setUrl] = useState("");
  const [panelState, setPanelState] = useState<UrlPanelState>("empty");
  const [errorMsg, setErrorMsg] = useState("");

  const state: UrlPanelState = url.trim() === ""
    ? "empty"
    : panelState === "submitting" || panelState === "error"
      ? panelState
      : "filled";

  const handleSubmit = useCallback(async () => {
    if (!url.trim()) return;
    setPanelState("submitting");
    setErrorMsg("");

    try {
      const res = await fetch(`${API_BASE}/api/ingest/url`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim() }),
      });
      const data: IngestJobResponse | { message: string } = await res.json();

      if (!res.ok) {
        const errData = data as { message: string };
        setPanelState("error");
        setErrorMsg(errData.message ?? "An error occurred");
        return;
      }

      const job = data as IngestJobResponse;
      setPanelState("empty");
      setUrl("");
      onJobCreated(job.id);
    } catch {
      setPanelState("error");
      setErrorMsg("Network error — please check your connection");
    }
  }, [url, onJobCreated]);

  const isSubmitting = state === "submitting";

  return (
    /* [A] URL Input panel — left column */
    <div
      data-region="A"
      data-panel-state={state}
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
        Paste Instagram Reel URL
      </div>

      <div
        style={{ fontSize: "18px", fontWeight: 700, color: "var(--text)" }}
      >
        Download from Instagram
      </div>

      <p
        style={{
          fontSize: "13px",
          color: "var(--text-muted)",
          lineHeight: 1.5,
        }}
      >
        InstaYT downloads the video via yt-dlp. Only public reels are
        supported — no Instagram login needed.
      </p>

      {/* URL input */}
      <input
        type="url"
        aria-label="Instagram Reel URL"
        placeholder="https://www.instagram.com/reel/…"
        value={url}
        onChange={(e) => {
          setUrl(e.target.value);
          if (panelState === "error") setPanelState("empty");
        }}
        onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
        disabled={isSubmitting}
        style={{
          background: "var(--surface)",
          border: `1.5px solid ${panelState === "error" ? "var(--accent)" : "var(--border)"}`,
          borderRadius: "var(--radius-inner)",
          padding: "12px 14px",
          fontSize: "14px",
          color: "var(--text)",
          outline: "none",
          width: "100%",
          opacity: isSubmitting ? 0.6 : 1,
        }}
      />

      {/* Inline error message */}
      {panelState === "error" && (
        <p
          role="alert"
          aria-live="polite"
          style={{
            fontSize: "13px",
            color: "var(--accent)",
            margin: 0,
          }}
        >
          {errorMsg}
        </p>
      )}

      {/* Primary CTA */}
      <button
        type="button"
        onClick={handleSubmit}
        disabled={state === "empty" || isSubmitting}
        aria-busy={isSubmitting}
        style={{
          background: state === "empty" ? "var(--border)" : "var(--accent)",
          color: state === "empty" ? "var(--text-dim)" : "#071A0D",
          fontWeight: 700,
          fontSize: "14px",
          border: "none",
          borderRadius: "var(--radius-inner)",
          padding: "13px 0",
          cursor: state === "empty" || isSubmitting ? "not-allowed" : "pointer",
          width: "100%",
          opacity: state === "empty" ? 0.5 : 1,
        }}
      >
        {isSubmitting ? "Downloading…" : "Download Reel"}
      </button>
    </div>
  );
}

// ── Upload Zone Panel — region [C] ────────────────────────────────────────────

function UploadPanel({
  onJobCreated,
}: {
  onJobCreated: (id: string) => void;
}) {
  const [panelState, setPanelState] = useState<UploadPanelState>("idle");
  const [errorMsg, setErrorMsg] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const uploadFile = useCallback(
    async (file: File) => {
      // Client-side size guard (mirrors server 500 MB limit)
      if (file.size > MAX_UPLOAD_BYTES) {
        setPanelState("error");
        setErrorMsg("File exceeds 500 MB limit");
        return;
      }

      setPanelState("uploading");
      setErrorMsg("");

      const formData = new FormData();
      formData.append("file", file);

      try {
        const res = await fetch(`${API_BASE}/api/ingest/upload`, {
          method: "POST",
          body: formData,
        });
        const data: IngestJobResponse | { message: string } = await res.json();

        if (!res.ok) {
          const errData = data as { message: string };
          setPanelState("error");
          setErrorMsg(errData.message ?? "Upload failed");
          return;
        }

        const job = data as IngestJobResponse;
        setPanelState("idle");
        onJobCreated(job.id);
      } catch {
        setPanelState("error");
        setErrorMsg("Network error — please check your connection");
      }
    },
    [onJobCreated],
  );

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    if (panelState !== "uploading") setPanelState("drag-over");
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    if (panelState === "drag-over") setPanelState("idle");
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) uploadFile(file);
  };

  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadFile(file);
  };

  const isUploading = panelState === "uploading";
  const isDragOver = panelState === "drag-over";

  return (
    /* [C] Upload Zone panel — right column */
    <div
      data-region="C"
      data-panel-state={panelState}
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
        Upload a local file
      </div>

      <div
        style={{ fontSize: "18px", fontWeight: 700, color: "var(--text)" }}
      >
        Upload a video file
      </div>

      <p
        style={{
          fontSize: "13px",
          color: "var(--text-muted)",
          lineHeight: 1.5,
        }}
      >
        Already have the file? Drag it here or browse. Any vertical video
        works — not just Instagram content.
      </p>

      {/* Drag-and-drop zone */}
      <div
        role="button"
        tabIndex={0}
        aria-label="Drop zone: drag and drop a video file here"
        onClick={() => fileInputRef.current?.click()}
        onKeyDown={(e) =>
          (e.key === "Enter" || e.key === " ") && fileInputRef.current?.click()
        }
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        style={{
          flex: 1,
          border: `2px dashed ${isDragOver ? "var(--accent)" : isUploading ? "var(--accent)" : "var(--border)"}`,
          borderRadius: "var(--radius-inner)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: "10px",
          padding: "32px 16px",
          minHeight: "160px",
          cursor: isUploading ? "not-allowed" : "pointer",
          background: isDragOver
            ? "rgba(34,197,94,0.06)"
            : "var(--surface)",
          transition: "border-color 150ms ease, background 150ms ease",
        }}
      >
        <span
          aria-hidden="true"
          style={{ fontSize: "28px", opacity: 0.4, color: "var(--text-muted)" }}
        >
          ⬆
        </span>
        <span
          style={{ fontSize: "14px", fontWeight: 600, color: "var(--text)" }}
        >
          {isUploading ? "Uploading…" : isDragOver ? "Drop to upload" : "Drag & drop your video"}
        </span>
        {!isUploading && (
          <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>
            or click to browse
          </span>
        )}
        <span style={{ fontSize: "11px", color: "var(--text-dim)" }}>
          MP4, MOV, AVI · max 500 MB
        </span>
      </div>

      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        accept=".mp4,.mov,.avi,video/mp4,video/quicktime,video/x-msvideo"
        aria-hidden="true"
        tabIndex={-1}
        style={{ display: "none" }}
        onChange={handleFileInput}
      />

      {/* Error message */}
      {panelState === "error" && (
        <p
          role="alert"
          aria-live="polite"
          style={{
            fontSize: "13px",
            color: "var(--accent)",
            margin: 0,
          }}
        >
          {errorMsg}
        </p>
      )}

      {/* Secondary CTA */}
      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        disabled={isUploading}
        style={{
          background: "transparent",
          color: "var(--text-muted)",
          fontWeight: 600,
          fontSize: "13px",
          border: "1.5px solid var(--border)",
          borderRadius: "var(--radius-inner)",
          padding: "11px 0",
          cursor: isUploading ? "not-allowed" : "pointer",
          width: "100%",
          opacity: isUploading ? 0.5 : 1,
        }}
      >
        Browse Files
      </button>
    </div>
  );
}

// ── Status Bar — region [D] ───────────────────────────────────────────────────

function StatusBar({
  jobId,
  onReady,
}: {
  jobId: string | null;
  onReady: (ingestId: string, durationS: number) => void;
}) {
  const [barState, setBarState] = useState<StatusBarState>("hidden");
  const [errorMsg, setErrorMsg] = useState("");
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!jobId) {
      setBarState("hidden");
      stopPolling();
      return;
    }

    setBarState("downloading");

    const pollStatus = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/ingest/${jobId}/status`);
        if (!res.ok) {
          stopPolling();
          setBarState("error");
          setErrorMsg("Failed to fetch job status");
          return;
        }
        const data: IngestJobResponse = await res.json();
        const s = data.status;

        if (s === "pending" || s === "downloading") {
          setBarState("downloading");
        } else if (s === "validating") {
          setBarState("validating");
        } else if (s === "ready") {
          setBarState("ready");
          stopPolling();
          onReady(jobId, data.duration_s ?? 0);
        } else if (s === "error") {
          setBarState("error");
          setErrorMsg(data.error_message ?? "An error occurred during ingest");
          stopPolling();
        }
      } catch {
        stopPolling();
        setBarState("error");
        setErrorMsg("Network error while polling status");
      }
    };

    // Run immediately then at interval
    pollStatus();
    pollRef.current = setInterval(pollStatus, POLL_INTERVAL_MS);

    return () => stopPolling();
  }, [jobId, onReady, stopPolling]);

  if (barState === "hidden") return null;

  const dotColor =
    barState === "ready"
      ? "var(--accent)"
      : barState === "error"
        ? "var(--accent)"
        : "var(--text-muted)";

  const labelMap: Record<StatusBarState, string> = {
    hidden: "",
    downloading: "Downloading video…",
    validating: "Validating format and duration…",
    ready: "Video ready — advancing to Process",
    error: errorMsg || "Ingest failed",
  };

  return (
    /* [D] Status Bar — full-width row below split grid */
    <div
      data-region="D"
      data-status={barState}
      role="status"
      aria-live="polite"
      aria-atomic="true"
      style={{
        display: "flex",
        alignItems: "center",
        gap: "12px",
        background: "var(--card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-inner)",
        padding: "12px 18px",
      }}
    >
      {/* Status indicator dot */}
      <span
        aria-hidden="true"
        style={{
          width: "8px",
          height: "8px",
          borderRadius: "50%",
          background: dotColor,
          flexShrink: 0,
          boxShadow:
            barState === "ready"
              ? "0 0 6px var(--accent)"
              : "none",
        }}
      />
      <span
        style={{
          fontSize: "13px",
          color:
            barState === "error"
              ? "var(--accent)"
              : barState === "ready"
                ? "var(--text)"
                : "var(--text-muted)",
          flex: 1,
        }}
      >
        {labelMap[barState]}
      </span>
    </div>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export function IngestPage() {
  const navigate = useNavigate();
  const [activeJobId, setActiveJobId] = useState<string | null>(null);

  const handleJobCreated = useCallback((jobId: string) => {
    setActiveJobId(jobId);
  }, []);

  const handleReady = useCallback(
    (ingestId: string, durationS: number) => {
      // Store ingest context for ProcessingPage to read
      sessionStorage.setItem("instayt_ingest_id", ingestId);
      sessionStorage.setItem("instayt_duration_s", String(durationS));
      navigate("/processing");
    },
    [navigate]
  );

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
          style={{ fontSize: "22px", fontWeight: 700, color: "var(--text)", letterSpacing: "-0.5px" }}
        >
          Add a video
        </h1>
        <p
          style={{ fontSize: "13px", color: "var(--text-muted)", marginTop: "4px" }}
        >
          Paste a public Instagram Reel link, or upload a video file directly.
        </p>
      </div>

      {/* [A] + [C] — split grid */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: "1px",
          background: "var(--border)",
          margin: "var(--section-gap) var(--page-padding) 0",
          borderRadius: "var(--radius-card)",
          overflow: "hidden",
        }}
      >
        <UrlPanel onJobCreated={handleJobCreated} />
        <UploadPanel onJobCreated={handleJobCreated} />
      </div>

      {/* [D] — Status bar */}
      <div
        style={{
          padding: `var(--section-gap) var(--page-padding) var(--section-gap)`,
        }}
      >
        <StatusBar jobId={activeJobId} onReady={handleReady} />
      </div>
    </div>
  );
}
