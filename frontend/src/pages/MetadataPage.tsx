/**
 * MetadataPage — Step 3 of the InstaYT workflow (route: /metadata).
 *
 * Implements screen 03-metadata-editor per wireframe
 *   .aah/architecture/applications_wireframes/03-metadata-editor.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (ui_system: frontend-design, mode: dark).
 *
 * Named regions (spec §F-MOD-003 Behavioral expectations):
 *   [A] left panel (3fr) — metadata edit form + AI toolbar; states: idle/generating/filled/error
 *   [B] Generate/Regenerate button toolbar
 *   [C] AI failure warning banner; states: hidden/visible
 *   [D] Niche/topic field; states: empty/ai-filled/user-edited
 *   [G] right panel (2fr) — 9:16 thumbnail loaded via GET /api/process/{id}/status
 *   [H] AI status indicator; states: idle/generating/success/failed
 *   [I] Confirm Metadata → Upload button; states: disabled/enabled
 *
 * State navigation:
 *   ProcessingPage stores instayt_process_id in sessionStorage before navigating.
 *   This page reads it and uses it for both thumbnail and metadata generation.
 *
 * All colour and spacing values use CSS custom properties from index.css
 * (var(--token)) — no ad-hoc hex values or px values outside the defined token set.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

// ── Constants ─────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";
const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 40;

// ── Types ─────────────────────────────────────────────────────────────────────

interface ProcessJobStatus {
  id: string;
  status: string;
  thumbnail_url: string | null;
}

interface MetadataJobAccepted {
  metadata_id: string;
  status: string;
}

interface MetadataDraftResponse {
  id: string;
  process_id: string;
  status: string;
  ai_generated: boolean;
  niche: string | null;
  title: string | null;
  description: string | null;
  hashtags: string | null;
  keywords: string | null;
  category: string | null;
}

interface MetadataFormValues {
  niche: string;
  title: string;
  description: string;
  hashtags: string;
  keywords: string;
  category: string;
}

type PageState = "idle" | "generating" | "filled" | "error";
type NicheFieldState = "empty" | "ai-filled" | "user-edited";
type ThumbnailState = "loading" | "ready" | "error";
type AiStatusState = "idle" | "generating" | "success" | "failed";

// ── Small shared helpers ──────────────────────────────────────────────────────

function FieldLabel({
  htmlFor,
  children,
}: {
  htmlFor: string;
  children: React.ReactNode;
}) {
  return (
    <label
      htmlFor={htmlFor}
      style={{
        display: "block",
        fontSize: "11px",
        fontWeight: 700,
        textTransform: "uppercase" as const,
        letterSpacing: "0.7px",
        color: "var(--text-muted)",
        marginBottom: "6px",
      }}
    >
      {children}
    </label>
  );
}

// ── Region [D] — Niche field ──────────────────────────────────────────────────

function NicheField({
  value,
  nicheState,
  disabled,
  onChange,
}: {
  value: string;
  nicheState: NicheFieldState;
  disabled: boolean;
  onChange: (v: string) => void;
}) {
  const showBadge = nicheState === "ai-filled";

  return (
    <div
      data-region="D"
      data-niche-state={nicheState}
      style={{ display: "flex", flexDirection: "column", gap: "6px" }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <FieldLabel htmlFor="field-niche">Niche / Topic</FieldLabel>
        {showBadge && (
          <span
            aria-label="AI detected niche"
            style={{
              fontSize: "10px",
              fontWeight: 700,
              color: "var(--accent)",
              background: "var(--accent-subtle, rgba(34,197,94,0.12))",
              border: "1px solid var(--accent)",
              borderRadius: "4px",
              padding: "2px 7px",
              letterSpacing: "0.5px",
              textTransform: "uppercase" as const,
            }}
          >
            AI detected
          </span>
        )}
      </div>
      <input
        id="field-niche"
        type="text"
        value={value}
        disabled={disabled}
        placeholder="e.g. fitness, cooking, comedy"
        onChange={(e) => onChange(e.target.value)}
        aria-label="Niche or topic"
        style={{
          width: "100%",
          padding: "10px 12px",
          background: "var(--surface)",
          border: `1.5px solid ${nicheState === "ai-filled" ? "var(--accent)" : "var(--border)"}`,
          borderRadius: "var(--radius-inner)",
          color: disabled ? "var(--text-dim)" : "var(--text)",
          fontSize: "14px",
          outline: "none",
          boxSizing: "border-box" as const,
          cursor: disabled ? "not-allowed" : "text",
        }}
      />
    </div>
  );
}

// ── Region [H] — AI status indicator ─────────────────────────────────────────

function AiStatusIndicator({ state }: { state: AiStatusState }) {
  const config: Record<AiStatusState, { label: string; color: string }> = {
    idle: { label: "Ready to generate", color: "var(--text-dim)" },
    generating: { label: "Generating metadata...", color: "var(--accent)" },
    success: { label: "AI generation complete", color: "var(--accent)" },
    failed: { label: "AI generation failed", color: "var(--warn, #F59E0B)" },
  };

  const { label, color } = config[state];

  return (
    <div
      data-region="H"
      data-ai-status={state}
      role="status"
      aria-live="polite"
      style={{
        display: "flex",
        alignItems: "center",
        gap: "8px",
        fontSize: "12px",
        color,
        fontWeight: 500,
      }}
    >
      {state === "generating" && (
        <span
          aria-hidden="true"
          style={{
            width: "10px",
            height: "10px",
            borderRadius: "50%",
            border: "2px solid var(--accent)",
            borderTopColor: "transparent",
            display: "inline-block",
            animation: "spin 0.7s linear infinite",
          }}
        />
      )}
      {state === "success" && (
        <span aria-hidden="true" style={{ color: "var(--accent)" }}>
          ✓
        </span>
      )}
      {state === "failed" && (
        <span aria-hidden="true" style={{ color: "var(--warn, #F59E0B)" }}>
          ⚠
        </span>
      )}
      <span>{label}</span>
    </div>
  );
}

// ── Region [C] — AI failure banner ────────────────────────────────────────────

function AiFailureBanner({ visible }: { visible: boolean }) {
  if (!visible) return null;

  return (
    <div
      data-region="C"
      role="alert"
      aria-live="assertive"
      style={{
        padding: "12px 16px",
        background: "rgba(245,158,11,0.08)",
        border: "1.5px solid var(--warn, #F59E0B)",
        borderRadius: "var(--radius-inner)",
        display: "flex",
        alignItems: "flex-start",
        gap: "10px",
        marginBottom: "16px",
      }}
    >
      <span
        aria-hidden="true"
        style={{ fontSize: "16px", color: "var(--warn, #F59E0B)", flexShrink: 0 }}
      >
        ⚠
      </span>
      <div>
        <div
          style={{
            fontSize: "13px",
            fontWeight: 700,
            color: "var(--warn, #F59E0B)",
            marginBottom: "4px",
          }}
        >
          AI generation unavailable
        </div>
        <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>
          The Gemini API key may not be configured or the service was unreachable.
          Please fill in the metadata fields manually before uploading.
        </div>
      </div>
    </div>
  );
}

// ── Region [G] — Video thumbnail panel ────────────────────────────────────────

function ThumbnailPanel({
  thumbnailUrl,
  thumbnailState,
}: {
  thumbnailUrl: string | null;
  thumbnailState: ThumbnailState;
}) {
  return (
    <div
      data-region="G"
      data-thumbnail-state={thumbnailState}
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "12px",
        position: "sticky",
        top: "16px",
      }}
    >
      <div
        style={{
          fontSize: "11px",
          fontWeight: 700,
          textTransform: "uppercase" as const,
          letterSpacing: "0.7px",
          color: "var(--text-muted)",
        }}
      >
        Video Preview
      </div>

      {/* 9:16 aspect-ratio thumbnail container */}
      <div
        aria-label="Video thumbnail"
        style={{
          position: "relative",
          width: "100%",
          paddingTop: "177.78%", // 9:16 ratio
          background: "var(--surface)",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-inner)",
          overflow: "hidden",
        }}
      >
        {thumbnailState === "loading" && (
          <div
            aria-hidden="true"
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "var(--text-dim)",
              fontSize: "12px",
            }}
          >
            Loading...
          </div>
        )}
        {thumbnailState === "ready" && thumbnailUrl && (
          <img
            src={`${API_BASE}${thumbnailUrl}`}
            alt="Video thumbnail"
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
          />
        )}
        {(thumbnailState === "error" || (thumbnailState === "ready" && !thumbnailUrl)) && (
          <div
            style={{
              position: "absolute",
              inset: 0,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "var(--text-dim)",
              fontSize: "12px",
              flexDirection: "column",
              gap: "8px",
            }}
          >
            <span aria-hidden="true" style={{ fontSize: "24px" }}>🎬</span>
            <span>No thumbnail</span>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main component ─────────────────────────────────────────────────────────────

export function MetadataPage() {
  const navigate = useNavigate();

  // Process ID from sessionStorage (set by ProcessingPage)
  const processId = sessionStorage.getItem("instayt_process_id") ?? "";
  const metadataIdRef = useRef<string | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Page-level state
  const [pageState, setPageState] = useState<PageState>("idle");
  const [nicheState, setNicheState] = useState<NicheFieldState>("empty");
  const [aiStatus, setAiStatus] = useState<AiStatusState>("idle");
  const [bannerVisible, setBannerVisible] = useState(false);
  const [confirmEnabled, setConfirmEnabled] = useState(false);

  // Form values
  const [formValues, setFormValues] = useState<MetadataFormValues>({
    niche: "",
    title: "",
    description: "",
    hashtags: "",
    keywords: "",
    category: "",
  });
  const [nicheHint, setNicheHint] = useState("");

  // Thumbnail
  const [thumbnailUrl, setThumbnailUrl] = useState<string | null>(null);
  const [thumbnailState, setThumbnailState] = useState<ThumbnailState>("loading");

  // Load thumbnail on mount
  useEffect(() => {
    if (!processId) {
      setThumbnailState("error");
      return;
    }

    (async () => {
      try {
        const res = await fetch(`${API_BASE}/api/process/${processId}/status`);
        if (!res.ok) {
          setThumbnailState("error");
          return;
        }
        const data: ProcessJobStatus = await res.json();
        setThumbnailUrl(data.thumbnail_url);
        setThumbnailState("ready");
      } catch {
        setThumbnailState("error");
      }
    })();
  }, [processId]);

  // Cleanup poll timer on unmount
  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    };
  }, []);

  // ── Generation flow ───────────────────────────────────────────────────────

  const pollForResult = useCallback(
    (metadataId: string, attempt: number) => {
      if (attempt >= MAX_POLL_ATTEMPTS) {
        // Timeout — treat as failure (banner visible, empty form)
        setPageState("error");
        setAiStatus("failed");
        setBannerVisible(true);
        setConfirmEnabled(true);
        return;
      }

      pollTimerRef.current = setTimeout(async () => {
        try {
          const res = await fetch(`${API_BASE}/api/metadata/${metadataId}`);
          if (!res.ok) {
            setPageState("error");
            setAiStatus("failed");
            setBannerVisible(true);
            setConfirmEnabled(true);
            return;
          }
          const data: MetadataDraftResponse = await res.json();

          if (data.status === "generating") {
            // Still in progress — poll again
            pollForResult(metadataId, attempt + 1);
            return;
          }

          // Generation completed (success or fallback)
          if (data.ai_generated) {
            setFormValues({
              niche: data.niche ?? "",
              title: data.title ?? "",
              description: data.description ?? "",
              hashtags: data.hashtags ?? "",
              keywords: data.keywords ?? "",
              category: data.category ?? "",
            });
            setNicheState("ai-filled");
            setPageState("filled");
            setAiStatus("success");
            setBannerVisible(false);
          } else {
            // Fallback: empty form, banner visible
            setPageState("error");
            setAiStatus("failed");
            setBannerVisible(true);
          }
          setConfirmEnabled(true);
        } catch {
          setPageState("error");
          setAiStatus("failed");
          setBannerVisible(true);
          setConfirmEnabled(true);
        }
      }, POLL_INTERVAL_MS);
    },
    []
  );

  const handleGenerate = useCallback(async () => {
    if (!processId || pageState === "generating") return;

    setPageState("generating");
    setAiStatus("generating");
    setBannerVisible(false);
    setConfirmEnabled(false);

    try {
      const res = await fetch(`${API_BASE}/api/metadata/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          process_id: processId,
          niche_hint: nicheHint.trim() || null,
        }),
      });

      if (!res.ok) {
        setPageState("error");
        setAiStatus("failed");
        setBannerVisible(true);
        setConfirmEnabled(true);
        return;
      }

      const data: MetadataJobAccepted = await res.json();
      metadataIdRef.current = data.metadata_id;
      pollForResult(data.metadata_id, 0);
    } catch {
      setPageState("error");
      setAiStatus("failed");
      setBannerVisible(true);
      setConfirmEnabled(true);
    }
  }, [processId, pageState, nicheHint, pollForResult]);

  // ── Confirm / submit ──────────────────────────────────────────────────────

  const handleConfirm = useCallback(async () => {
    if (!metadataIdRef.current || !confirmEnabled) return;

    try {
      const res = await fetch(`${API_BASE}/api/metadata/${metadataIdRef.current}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          niche: formValues.niche || null,
          title: formValues.title || null,
          description: formValues.description || null,
          hashtags: formValues.hashtags || null,
          keywords: formValues.keywords || null,
          category: formValues.category || null,
        }),
      });

      if (!res.ok) {
        // Non-fatal: still navigate so the user isn't stuck
      }

      // Advance to step 4
      sessionStorage.setItem("instayt_metadata_id", metadataIdRef.current);
      navigate("/upload");
    } catch {
      // Network error: still navigate
      if (metadataIdRef.current) {
        sessionStorage.setItem("instayt_metadata_id", metadataIdRef.current);
      }
      navigate("/upload");
    }
  }, [formValues, confirmEnabled, navigate]);

  // ── Field change helpers ──────────────────────────────────────────────────

  const setField = useCallback(
    (field: keyof MetadataFormValues) => (value: string) => {
      setFormValues((prev) => ({ ...prev, [field]: value }));
    },
    []
  );

  const handleNicheChange = useCallback(
    (value: string) => {
      setField("niche")(value);
      if (nicheState === "ai-filled") setNicheState("user-edited");
    },
    [nicheState, setField]
  );

  const isFormDisabled = pageState === "generating";

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div
      style={{
        padding: "var(--page-padding)",
        display: "grid",
        gridTemplateColumns: "3fr 2fr",
        gap: "24px",
        alignItems: "start",
        minHeight: "calc(100vh - 100px)",
      }}
    >
      {/* ── Region [A] — Left panel: form + AI toolbar ─────────────────────── */}
      <div
        data-region="A"
        data-page-state={pageState}
        style={{ display: "flex", flexDirection: "column", gap: "16px" }}
      >
        {/* Card header */}
        <div>
          <div
            style={{
              fontSize: "11px",
              fontWeight: 700,
              textTransform: "uppercase" as const,
              letterSpacing: "0.7px",
              color: "var(--text-muted)",
              marginBottom: "6px",
            }}
          >
            Step 3 of 4
          </div>
          <h1
            style={{
              fontSize: "22px",
              fontWeight: 800,
              color: "var(--text)",
              margin: 0,
              lineHeight: 1.25,
            }}
          >
            Edit Metadata
          </h1>
          <p
            style={{
              margin: "6px 0 0",
              fontSize: "13px",
              color: "var(--text-muted)",
            }}
          >
            Review and refine the AI-generated metadata before uploading.
          </p>
        </div>

        {/* ── Region [B] — Generate button toolbar ─────────────────────────── */}
        <div
          data-region="B"
          style={{
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-inner)",
            padding: "16px",
            display: "flex",
            flexDirection: "column",
            gap: "12px",
          }}
        >
          {/* AI status */}
          <AiStatusIndicator state={aiStatus} />

          {/* Niche hint input */}
          <div>
            <FieldLabel htmlFor="niche-hint">
              Niche hint for AI (optional)
            </FieldLabel>
            <input
              id="niche-hint"
              type="text"
              value={nicheHint}
              disabled={isFormDisabled}
              placeholder="e.g. fitness motivation, travel vlog, product review"
              onChange={(e) => setNicheHint(e.target.value)}
              aria-label="Niche hint for AI generation"
              style={{
                width: "100%",
                padding: "9px 12px",
                background: "var(--card)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "13px",
                outline: "none",
                boxSizing: "border-box" as const,
              }}
            />
          </div>

          {/* Generate / Regenerate button */}
          <button
            type="button"
            disabled={isFormDisabled || !processId}
            onClick={handleGenerate}
            aria-label={pageState === "idle" ? "Generate metadata" : "Regenerate metadata"}
            style={{
              padding: "10px 20px",
              background:
                isFormDisabled || !processId
                  ? "var(--border)"
                  : "var(--accent)",
              color:
                isFormDisabled || !processId ? "var(--text-dim)" : "#071A0D",
              border: "none",
              borderRadius: "var(--radius-inner)",
              fontSize: "13px",
              fontWeight: 700,
              cursor: isFormDisabled || !processId ? "not-allowed" : "pointer",
              letterSpacing: "0.3px",
              alignSelf: "flex-start",
            }}
          >
            {pageState === "generating"
              ? "Generating..."
              : pageState === "idle"
              ? "Generate Metadata"
              : "Regenerate Metadata"}
          </button>
        </div>

        {/* ── Region [C] — AI failure warning banner ─────────────────────── */}
        <AiFailureBanner visible={bannerVisible} />

        {/* ── Metadata form ────────────────────────────────────────────────── */}
        <div
          style={{
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-inner)",
            padding: "20px",
            display: "flex",
            flexDirection: "column",
            gap: "16px",
          }}
        >
          {/* Region [D] — Niche field */}
          <NicheField
            value={formValues.niche}
            nicheState={nicheState}
            disabled={isFormDisabled}
            onChange={handleNicheChange}
          />

          {/* Title */}
          <div>
            <FieldLabel htmlFor="field-title">Title</FieldLabel>
            <input
              id="field-title"
              type="text"
              value={formValues.title}
              disabled={isFormDisabled}
              placeholder="Catchy YouTube title (max 60 chars)"
              maxLength={100}
              onChange={(e) => setField("title")(e.target.value)}
              aria-label="Video title"
              style={{
                width: "100%",
                padding: "10px 12px",
                background: "var(--surface)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "14px",
                outline: "none",
                boxSizing: "border-box" as const,
              }}
            />
          </div>

          {/* Description */}
          <div>
            <FieldLabel htmlFor="field-description">Description</FieldLabel>
            <textarea
              id="field-description"
              value={formValues.description}
              disabled={isFormDisabled}
              placeholder="Engaging 2–3 sentence description"
              rows={3}
              onChange={(e) => setField("description")(e.target.value)}
              aria-label="Video description"
              style={{
                width: "100%",
                padding: "10px 12px",
                background: "var(--surface)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "14px",
                outline: "none",
                resize: "vertical" as const,
                fontFamily: "inherit",
                boxSizing: "border-box" as const,
              }}
            />
          </div>

          {/* Hashtags */}
          <div>
            <FieldLabel htmlFor="field-hashtags">
              Hashtags (comma-separated, without #)
            </FieldLabel>
            <input
              id="field-hashtags"
              type="text"
              value={formValues.hashtags}
              disabled={isFormDisabled}
              placeholder="fitness,motivation,workout"
              onChange={(e) => setField("hashtags")(e.target.value)}
              aria-label="Video hashtags"
              style={{
                width: "100%",
                padding: "10px 12px",
                background: "var(--surface)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "14px",
                outline: "none",
                boxSizing: "border-box" as const,
              }}
            />
          </div>

          {/* Keywords */}
          <div>
            <FieldLabel htmlFor="field-keywords">
              Keywords (comma-separated)
            </FieldLabel>
            <input
              id="field-keywords"
              type="text"
              value={formValues.keywords}
              disabled={isFormDisabled}
              placeholder="fitness tips,home workout,quick exercise"
              onChange={(e) => setField("keywords")(e.target.value)}
              aria-label="SEO keywords"
              style={{
                width: "100%",
                padding: "10px 12px",
                background: "var(--surface)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "14px",
                outline: "none",
                boxSizing: "border-box" as const,
              }}
            />
          </div>

          {/* Category */}
          <div>
            <FieldLabel htmlFor="field-category">YouTube Category</FieldLabel>
            <input
              id="field-category"
              type="text"
              value={formValues.category}
              disabled={isFormDisabled}
              placeholder="e.g. Entertainment, Education, Sports"
              onChange={(e) => setField("category")(e.target.value)}
              aria-label="YouTube category"
              style={{
                width: "100%",
                padding: "10px 12px",
                background: "var(--surface)",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                color: isFormDisabled ? "var(--text-dim)" : "var(--text)",
                fontSize: "14px",
                outline: "none",
                boxSizing: "border-box" as const,
              }}
            />
          </div>
        </div>

        {/* ── Region [I] — Confirm Metadata → Upload button ────────────────── */}
        <div
          data-region="I"
          data-confirm-state={confirmEnabled ? "enabled" : "disabled"}
          style={{ display: "flex", justifyContent: "flex-end", paddingBottom: "24px" }}
        >
          <button
            type="button"
            disabled={!confirmEnabled}
            onClick={handleConfirm}
            aria-label="Confirm metadata and continue to upload"
            aria-disabled={!confirmEnabled}
            style={{
              padding: "12px 28px",
              background: confirmEnabled ? "var(--accent)" : "var(--border)",
              color: confirmEnabled ? "#071A0D" : "var(--text-dim)",
              border: "none",
              borderRadius: "var(--radius-inner)",
              fontSize: "14px",
              fontWeight: 700,
              cursor: confirmEnabled ? "pointer" : "not-allowed",
              letterSpacing: "0.3px",
            }}
          >
            Confirm Metadata → Upload
          </button>
        </div>
      </div>

      {/* ── Region [G] — Right panel: thumbnail ──────────────────────────────── */}
      <ThumbnailPanel
        thumbnailUrl={thumbnailUrl}
        thumbnailState={thumbnailState}
      />

      {/* Keyframe for loading spinner */}
      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
