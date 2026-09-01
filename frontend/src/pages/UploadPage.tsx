/**
 * UploadPage — Step 4 of the InstaYT workflow (route: /upload, /auth/callback).
 *
 * Implements screen 04-upload-result per wireframe
 *   .aah/architecture/applications_wireframes/04-upload-result.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (screen 04-upload-result, ui_system: frontend-design).
 *
 * Named regions (spec §F-MOD-004 Behavioral expectations):
 *   [B] Google account section — connected/not-connected states
 *   [C] Metadata summary card — read-only display of confirmed metadata
 *   [D] Upload button — disabled until [B] is connected; loading during active upload
 *   [G] Upload progress bar — polls GET /api/upload/{id}/status during upload
 *   [H] Success block — shows youtube_url; visible only when status=success
 *   [I] Error block — shows error_message + Retry; visible only when status=failed
 *
 * Layout: two-column split (3fr left / 2fr right) per "The Split" direction rules.
 *
 * State navigation:
 *   MetadataPage stores instayt_metadata_id in sessionStorage before navigating here.
 *   OAuth callback redirects to /auth/callback?status=connected; this component
 *   handles that route, re-fetches status, and transitions region [B] to connected.
 *
 * All colour/spacing values use CSS custom properties from index.css (var(--token)).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

// ── Constants ─────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";
const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 60;

// ── Types ─────────────────────────────────────────────────────────────────────

interface OAuthStatus {
  connected: boolean;
  email?: string;
}

interface OAuthInitiateResponse {
  redirect_url: string;
}

interface MetadataDraft {
  id: string;
  title: string | null;
  description: string | null;
  hashtags: string | null;
  category: string | null;
}

interface UploadJobResponse {
  id: string;
  metadata_id: string;
  status: string;
  progress_pct?: number;
  youtube_video_id?: string;
  youtube_url?: string;
  error_message?: string;
}

// ── Region [B] — Google account section ──────────────────────────────────────

interface GoogleAccountSectionProps {
  oauthStatus: OAuthStatus | null;
  onConnect: () => void;
  onDisconnect: () => void;
}

function GoogleAccountSection({ oauthStatus, onConnect, onDisconnect }: GoogleAccountSectionProps) {
  const connected = oauthStatus?.connected === true;

  return (
    <div
      data-region="B"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-inner)",
        padding: "var(--panel-internal)",
      }}
    >
      <div
        style={{
          fontSize: "11px",
          fontWeight: 700,
          letterSpacing: "0.6px",
          textTransform: "uppercase",
          color: "var(--text-muted)",
          marginBottom: "12px",
        }}
      >
        Google Account
      </div>

      {connected ? (
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <div
            aria-hidden="true"
            style={{
              width: "36px",
              height: "36px",
              borderRadius: "50%",
              background: "var(--card)",
              border: "1px solid var(--border)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: "16px",
              color: "var(--accent)",
              flexShrink: 0,
            }}
          >
            G
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div
              style={{
                fontSize: "14px",
                fontWeight: 600,
                color: "var(--text)",
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
            >
              Connected
            </div>
            {oauthStatus?.email && (
              <div
                style={{
                  fontSize: "12px",
                  color: "var(--text-muted)",
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                }}
              >
                {oauthStatus.email}
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={onDisconnect}
            aria-label="Disconnect Google account"
            style={{
              background: "transparent",
              color: "var(--text-muted)",
              border: "1.5px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "6px 14px",
              fontSize: "12px",
              fontWeight: 600,
              cursor: "pointer",
              flexShrink: 0,
            }}
          >
            Disconnect
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={onConnect}
          aria-label="Connect Google Account for YouTube upload"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "10px",
            background: "var(--card)",
            border: "1.5px solid var(--border)",
            borderRadius: "var(--radius-inner)",
            padding: "12px 16px",
            cursor: "pointer",
            color: "var(--text)",
            fontWeight: 600,
            fontSize: "14px",
            width: "100%",
          }}
        >
          <span aria-hidden="true" style={{ fontSize: "18px", opacity: 0.7 }}>G</span>
          Connect Google Account
        </button>
      )}
    </div>
  );
}

// ── Region [C] — Metadata summary card ───────────────────────────────────────

interface MetadataSummaryProps {
  metadata: MetadataDraft | null;
}

function MetadataSummary({ metadata }: MetadataSummaryProps) {
  return (
    <div
      data-region="C"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-inner)",
        padding: "var(--panel-internal)",
        display: "flex",
        flexDirection: "column",
        gap: "var(--field-gap)",
      }}
    >
      <div
        style={{
          fontSize: "11px",
          fontWeight: 700,
          letterSpacing: "0.6px",
          textTransform: "uppercase",
          color: "var(--text-muted)",
        }}
      >
        Metadata Summary
      </div>

      {metadata ? (
        <>
          <MetaRow label="Title" value={metadata.title} />
          <MetaRow label="Category" value={metadata.category} />
          <MetaRow label="Hashtags" value={metadata.hashtags} />
        </>
      ) : (
        <div style={{ fontSize: "13px", color: "var(--text-dim)" }}>
          No metadata loaded. Return to the Metadata step.
        </div>
      )}
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "3px" }}>
      <div
        style={{
          fontSize: "11px",
          color: "var(--text-dim)",
          textTransform: "uppercase",
          letterSpacing: "0.5px",
          fontWeight: 600,
        }}
      >
        {label}
      </div>
      <div
        style={{
          fontSize: "13px",
          color: "var(--text)",
          whiteSpace: "nowrap",
          overflow: "hidden",
          textOverflow: "ellipsis",
        }}
      >
        {value ?? "—"}
      </div>
    </div>
  );
}

// ── Region [D] — Upload button ────────────────────────────────────────────────

type UploadButtonState = "disabled" | "enabled" | "loading";

interface UploadButtonProps {
  state: UploadButtonState;
  onUpload: () => void;
}

function UploadButton({ state, onUpload }: UploadButtonProps) {
  const disabled = state === "disabled" || state === "loading";
  const isLoading = state === "loading";

  return (
    <button
      data-region="D"
      type="button"
      disabled={disabled}
      onClick={onUpload}
      aria-label={isLoading ? "Uploading to YouTube…" : "Upload to YouTube"}
      aria-busy={isLoading}
      style={{
        background: disabled ? "var(--border)" : "var(--accent)",
        color: disabled ? "var(--text-dim)" : "#071A0D",
        fontWeight: 700,
        fontSize: "15px",
        border: "none",
        borderRadius: "var(--radius-inner)",
        padding: "14px 0",
        cursor: disabled ? "not-allowed" : "pointer",
        width: "100%",
        opacity: disabled ? 0.6 : 1,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        gap: "8px",
        transition: "opacity 0.15s",
      }}
    >
      {isLoading && (
        <span
          aria-hidden="true"
          style={{
            width: "14px",
            height: "14px",
            borderRadius: "50%",
            border: "2px solid #071A0D",
            borderTopColor: "transparent",
            display: "inline-block",
            animation: "spin 0.7s linear infinite",
          }}
        />
      )}
      {isLoading ? "Uploading…" : "Upload to YouTube"}
    </button>
  );
}

// ── Region [G] — Upload progress bar ─────────────────────────────────────────

interface ProgressBarProps {
  progressPct: number;
  visible: boolean;
}

function ProgressBar({ progressPct, visible }: ProgressBarProps) {
  if (!visible) return null;

  return (
    <div
      data-region="G"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-inner)",
        padding: "var(--panel-internal)",
        display: "flex",
        flexDirection: "column",
        gap: "10px",
      }}
    >
      <div
        style={{
          fontSize: "11px",
          fontWeight: 700,
          letterSpacing: "0.5px",
          textTransform: "uppercase",
          color: "var(--text-muted)",
        }}
      >
        Upload Progress
      </div>
      <div
        role="progressbar"
        aria-valuenow={progressPct}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Upload progress: ${progressPct}%`}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontSize: "12px",
            color: "var(--text-muted)",
            marginBottom: "6px",
          }}
        >
          <span>Uploading</span>
          <span>{progressPct}%</span>
        </div>
        <div
          style={{
            height: "8px",
            background: "var(--border)",
            borderRadius: "4px",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              height: "100%",
              width: `${progressPct}%`,
              background: progressPct >= 100 ? "var(--accent)" : "var(--text-muted)",
              borderRadius: "4px",
              transition: "width 0.3s ease",
            }}
          />
        </div>
      </div>
    </div>
  );
}

// ── Region [H] — Success block ────────────────────────────────────────────────

interface SuccessBlockProps {
  youtubeUrl: string | null;
  visible: boolean;
}

function SuccessBlock({ youtubeUrl, visible }: SuccessBlockProps) {
  if (!visible) return null;

  return (
    <div
      data-region="H"
      role="status"
      aria-live="polite"
      style={{
        background: "var(--surface)",
        border: "1.5px solid var(--accent)",
        borderRadius: "var(--radius-inner)",
        padding: "var(--panel-internal)",
        display: "flex",
        flexDirection: "column",
        gap: "10px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
        <span aria-hidden="true" style={{ color: "var(--accent)", fontSize: "18px" }}>✓</span>
        <span style={{ fontSize: "14px", fontWeight: 700, color: "var(--text)" }}>
          Upload Complete
        </span>
      </div>
      {youtubeUrl && (
        <a
          href={youtubeUrl}
          target="_blank"
          rel="noreferrer noopener"
          aria-label="View video on YouTube"
          style={{
            fontSize: "13px",
            color: "var(--accent-bright)",
            textDecoration: "underline",
            wordBreak: "break-all",
          }}
        >
          {youtubeUrl}
        </a>
      )}
    </div>
  );
}

// ── Region [I] — Error block ──────────────────────────────────────────────────

interface ErrorBlockProps {
  errorMessage: string | null;
  visible: boolean;
  onRetry: () => void;
}

function ErrorBlock({ errorMessage, visible, onRetry }: ErrorBlockProps) {
  if (!visible) return null;

  return (
    <div
      data-region="I"
      role="alert"
      aria-live="assertive"
      style={{
        background: "var(--surface)",
        border: "1.5px solid rgba(239,68,68,0.5)",
        borderRadius: "var(--radius-inner)",
        padding: "var(--panel-internal)",
        display: "flex",
        flexDirection: "column",
        gap: "10px",
      }}
    >
      <div
        style={{
          fontSize: "13px",
          fontWeight: 700,
          color: "var(--text)",
        }}
      >
        Upload Failed
      </div>
      {errorMessage && (
        <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>{errorMessage}</div>
      )}
      <button
        type="button"
        onClick={onRetry}
        aria-label="Retry YouTube upload"
        style={{
          alignSelf: "flex-start",
          background: "var(--card)",
          color: "var(--text)",
          fontWeight: 600,
          fontSize: "13px",
          border: "1.5px solid var(--border)",
          borderRadius: "var(--radius-inner)",
          padding: "8px 16px",
          cursor: "pointer",
        }}
      >
        Retry
      </button>
    </div>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export function UploadPage() {
  const location = useLocation();
  const navigate = useNavigate();

  // Read metadata_id from sessionStorage (set by MetadataPage on confirmation)
  const metadataId = sessionStorage.getItem("instayt_metadata_id") ?? "";

  // State
  const [oauthStatus, setOauthStatus] = useState<OAuthStatus | null>(null);
  const [metadata, setMetadata] = useState<MetadataDraft | null>(null);
  const [uploadJob, setUploadJob] = useState<UploadJobResponse | null>(null);
  const [isUploading, setIsUploading] = useState(false);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollAttemptsRef = useRef(0);

  // ── Fetch OAuth status ────────────────────────────────────────────────────

  const fetchOauthStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/auth/youtube/status`);
      if (res.ok) {
        const data: OAuthStatus = await res.json();
        setOauthStatus(data);
      }
    } catch {
      // Network error — leave status unchanged
    }
  }, []);

  // ── Fetch metadata draft ──────────────────────────────────────────────────

  const fetchMetadata = useCallback(async () => {
    if (!metadataId) return;
    try {
      const res = await fetch(`${API_BASE}/api/metadata/${metadataId}`);
      if (res.ok) {
        const data: MetadataDraft = await res.json();
        setMetadata(data);
      }
    } catch {
      // Non-fatal
    }
  }, [metadataId]);

  // ── Mount effects ─────────────────────────────────────────────────────────

  useEffect(() => {
    void fetchOauthStatus();
    void fetchMetadata();
  }, [fetchOauthStatus, fetchMetadata]);

  // Handle OAuth callback: if ?status=connected, re-fetch status and redirect
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    if (params.get("status") === "connected") {
      void fetchOauthStatus().then(() => {
        // Strip query param to avoid re-triggering on back navigation
        navigate("/upload", { replace: true });
      });
    }
  }, [location.search, fetchOauthStatus, navigate]);

  // ── OAuth connect ─────────────────────────────────────────────────────────

  const handleConnect = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/auth/youtube`);
      if (!res.ok) return;
      const data: OAuthInitiateResponse = await res.json();
      // Open the consent page; the callback redirects back to FRONTEND_URL/auth/callback
      window.location.href = data.redirect_url;
    } catch {
      // Network error — no action
    }
  }, []);

  // ── OAuth disconnect ──────────────────────────────────────────────────────

  const handleDisconnect = useCallback(async () => {
    try {
      await fetch(`${API_BASE}/api/auth/youtube`, { method: "DELETE" });
      setOauthStatus({ connected: false });
    } catch {
      // Network error — optimistically update UI
      setOauthStatus({ connected: false });
    }
  }, []);

  // ── Start upload ──────────────────────────────────────────────────────────

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollUploadStatus = useCallback(
    (uploadId: string) => {
      pollAttemptsRef.current = 0;
      pollRef.current = setInterval(async () => {
        pollAttemptsRef.current += 1;
        if (pollAttemptsRef.current > MAX_POLL_ATTEMPTS) {
          stopPolling();
          return;
        }
        try {
          const res = await fetch(`${API_BASE}/api/upload/${uploadId}/status`);
          if (!res.ok) return;
          const data: UploadJobResponse = await res.json();
          setUploadJob(data);
          if (data.status === "success" || data.status === "failed") {
            stopPolling();
            setIsUploading(false);
          }
        } catch {
          // Network hiccup — keep polling
        }
      }, POLL_INTERVAL_MS);
    },
    [stopPolling],
  );

  const handleUpload = useCallback(async () => {
    if (!metadataId || isUploading) return;
    setIsUploading(true);
    setUploadJob(null);

    try {
      const res = await fetch(`${API_BASE}/api/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ metadata_id: metadataId }),
      });

      if (!res.ok) {
        setIsUploading(false);
        const errData = await res.json().catch(() => ({ message: "Unknown error" }));
        setUploadJob({
          id: "",
          metadata_id: metadataId,
          status: "failed",
          error_message: (errData as { message?: string }).message ?? "Upload failed",
        });
        return;
      }

      const job: UploadJobResponse = await res.json();
      setUploadJob(job);
      pollUploadStatus(job.id);
    } catch (err) {
      setIsUploading(false);
      setUploadJob({
        id: "",
        metadata_id: metadataId,
        status: "failed",
        error_message: err instanceof Error ? err.message : "Network error",
      });
    }
  }, [metadataId, isUploading, pollUploadStatus]);

  const handleRetry = useCallback(() => {
    stopPolling();
    setUploadJob(null);
    void handleUpload();
  }, [stopPolling, handleUpload]);

  // Cleanup on unmount
  useEffect(() => () => stopPolling(), [stopPolling]);

  // ── Derived state ─────────────────────────────────────────────────────────

  const connected = oauthStatus?.connected === true;
  const uploadStatus = uploadJob?.status ?? null;

  const uploadButtonState: "disabled" | "enabled" | "loading" = (() => {
    if (isUploading) return "loading";
    if (!connected) return "disabled";
    return "enabled";
  })();

  const showProgress =
    isUploading || uploadStatus === "uploading" || uploadStatus === "success";
  const progressPct = uploadStatus === "success" ? 100 : (uploadJob?.progress_pct ?? 0);

  const showSuccess = uploadStatus === "success";
  const showError = uploadStatus === "failed";

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <>
      <style>{`
        @keyframes spin {
          to { transform: rotate(360deg); }
        }
      `}</style>

      <div
        style={{
          padding: "var(--page-padding)",
          paddingBottom: "0",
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
          Upload to YouTube
        </h1>
        <p style={{ fontSize: "13px", color: "var(--text-muted)", marginTop: "4px" }}>
          Connect your Google account and publish your Short.
        </p>
      </div>

      {/* Two-column split: 3fr left / 2fr right */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "3fr 2fr",
          gap: "1px",
          background: "var(--border)",
          margin: "20px var(--page-padding) 0",
          borderRadius: "var(--radius-card)",
          overflow: "hidden",
        }}
      >
        {/* ── Left panel ──────────────────────────────────────────────── */}
        <div
          style={{
            background: "var(--card)",
            padding: "var(--panel-internal)",
            display: "flex",
            flexDirection: "column",
            gap: "var(--section-gap)",
          }}
        >
          {/* [B] Google account */}
          <GoogleAccountSection
            oauthStatus={oauthStatus}
            onConnect={() => void handleConnect()}
            onDisconnect={() => void handleDisconnect()}
          />

          {/* [C] Metadata summary */}
          <MetadataSummary metadata={metadata} />

          {/* [D] Upload button */}
          <UploadButton state={uploadButtonState} onUpload={() => void handleUpload()} />

          {/* Back link */}
          <button
            type="button"
            onClick={() => navigate("/metadata")}
            style={{
              background: "transparent",
              color: "var(--text-muted)",
              fontWeight: 600,
              fontSize: "13px",
              border: "1.5px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "10px 0",
              cursor: "pointer",
              width: "100%",
            }}
          >
            Back to Metadata
          </button>
        </div>

        {/* ── Right panel ─────────────────────────────────────────────── */}
        <div
          style={{
            background: "var(--card)",
            padding: "var(--panel-internal)",
            display: "flex",
            flexDirection: "column",
            gap: "var(--section-gap)",
          }}
        >
          {/* Idle state hint */}
          {!showProgress && !showSuccess && !showError && (
            <div
              style={{
                fontSize: "13px",
                color: "var(--text-dim)",
                textAlign: "center",
                paddingTop: "32px",
              }}
            >
              {connected
                ? "Click Upload to YouTube when ready."
                : "Connect your Google account to enable upload."}
            </div>
          )}

          {/* [G] Progress bar */}
          <ProgressBar progressPct={progressPct} visible={showProgress} />

          {/* [H] Success block */}
          <SuccessBlock youtubeUrl={uploadJob?.youtube_url ?? null} visible={showSuccess} />

          {/* [I] Error block */}
          <ErrorBlock
            errorMessage={uploadJob?.error_message ?? null}
            visible={showError}
            onRetry={() => void handleRetry()}
          />
        </div>
      </div>
    </>
  );
}
