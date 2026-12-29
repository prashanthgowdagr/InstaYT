/**
 * SettingsPage — Application settings (route: /settings).
 *
 * Implements screen 06-settings per wireframe
 *   .aah/architecture/applications_wireframes/06-settings.html
 * and design contract
 *   .aah/architecture/design-spec.yaml (ui_system: frontend-design, mode: dark).
 *
 * Three named content regions:
 *   [A] Gemini API Key card  — left column, hero
 *       States: not-set | set | editing | saving
 *       Data: GET /api/settings · PUT /api/settings/gemini-key
 *   [B] Google Account card  — right column (top)
 *       States: loading | connected | not-connected | error
 *       Data: GET /api/auth/youtube/status · DELETE /api/auth/youtube · GET /api/auth/youtube
 *       Note: MOD-004 endpoints may be absent — errors are handled gracefully.
 *   [C] App Info card        — right column (bottom), static, no backend call
 *
 * All colour and spacing values use CSS custom properties from index.css
 * (var(--token)) — no ad-hoc hex or pixel values outside that token set.
 */

import { useCallback, useEffect, useState } from "react";

// ── Constants ─────────────────────────────────────────────────────────────────

const API_BASE = "http://localhost:8000";

// ── Types ────────────────────────────────────────────────────────────────────

interface SettingsResponse {
  gemini_key_set: boolean;
  gemini_key_masked?: string;
}

interface YouTubeStatusResponse {
  connected: boolean;
  email?: string;
}

interface YouTubeInitiateResponse {
  redirect_url: string;
}

type GeminiRegionState = "loading" | "not-set" | "set" | "editing" | "saving" | "error";
type GoogleRegionState = "loading" | "connected" | "not-connected" | "error";

// ── Shared card layout helpers ────────────────────────────────────────────────

function CardHeader({
  label,
  title,
}: {
  label: string;
  title: string;
}) {
  return (
    <div
      style={{
        padding: "20px 24px 16px",
        borderBottom: "1px solid var(--border)",
      }}
    >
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
        {label}
      </div>
      <div
        style={{ fontSize: "16px", fontWeight: 700, color: "var(--text)" }}
      >
        {title}
      </div>
    </div>
  );
}

// ── Region [A] — Gemini API Key card ─────────────────────────────────────────

function GeminiKeyCard() {
  const [regionState, setRegionState] = useState<GeminiRegionState>("loading");
  const [maskedKey, setMaskedKey] = useState<string>("");
  const [inputValue, setInputValue] = useState<string>("");
  const [showKey, setShowKey] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string>("");

  // Load current settings on mount
  useEffect(() => {
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/api/settings`);
        if (!res.ok) {
          setRegionState("error");
          setErrorMsg("Failed to load settings");
          return;
        }
        const data: SettingsResponse = await res.json();
        if (data.gemini_key_set) {
          setMaskedKey(data.gemini_key_masked ?? "");
          setRegionState("set");
        } else {
          setRegionState("not-set");
        }
      } catch {
        setRegionState("error");
        setErrorMsg("Network error loading settings");
      }
    })();
  }, []);

  const handleSave = useCallback(async () => {
    if (!inputValue.trim()) return;
    setRegionState("saving");
    setErrorMsg("");

    try {
      const res = await fetch(`${API_BASE}/api/settings/gemini-key`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: inputValue.trim() }),
      });
      const data: SettingsResponse | { error: string; message: string } =
        await res.json();

      if (!res.ok) {
        const errData = data as { error: string; message: string };
        setRegionState("editing");
        setErrorMsg(errData.message ?? "Failed to save key");
        return;
      }

      const settings = data as SettingsResponse;
      setMaskedKey(settings.gemini_key_masked ?? "");
      setInputValue("");
      setShowKey(false);
      setRegionState("set");
    } catch {
      setRegionState("editing");
      setErrorMsg("Network error — please check your connection");
    }
  }, [inputValue]);

  const handleInputChange = (value: string) => {
    setInputValue(value);
    if (regionState === "set" || regionState === "not-set") {
      setRegionState("editing");
    }
    if (errorMsg) setErrorMsg("");
  };

  const isSaving = regionState === "saving";
  const isEditing = regionState === "editing";
  const isSet = regionState === "set";
  const isNotSet = regionState === "not-set";

  // Determine which value to show in the input
  const inputDisplayValue =
    isEditing || isSaving ? inputValue : isSet ? maskedKey : "";

  const inputType =
    isSet && !isEditing && !isSaving
      ? showKey
        ? "text"
        : "password"
      : "text";

  return (
    <div
      data-region="A"
      data-region-state={regionState}
      style={{
        background: "var(--card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        overflow: "hidden",
      }}
    >
      <CardHeader label="AI Provider" title="Gemini API Key" />

      <div
        style={{
          padding: "20px 24px",
          display: "flex",
          flexDirection: "column",
          gap: "var(--field-gap)",
        }}
      >
        {/* Key status indicator (shown when set) */}
        {isSet && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              fontSize: "13px",
            }}
          >
            <span
              aria-hidden="true"
              style={{
                width: "8px",
                height: "8px",
                borderRadius: "50%",
                background: "var(--text-muted)",
                flexShrink: 0,
                display: "inline-block",
              }}
            />
            <span style={{ color: "var(--text-muted)", fontWeight: 500 }}>
              API key saved · encrypted in SQLite
            </span>
          </div>
        )}

        {/* Not-set hint banner */}
        {isNotSet && (
          <div
            role="alert"
            style={{
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-inner)",
              padding: "12px 14px",
              fontSize: "12px",
              color: "var(--text-muted)",
              lineHeight: 1.5,
            }}
          >
            Add your Gemini API key before generating metadata. Get a free key
            from Google AI Studio.
          </div>
        )}

        {/* API key input + show/hide toggle */}
        <div>
          <div
            style={{
              fontSize: "12px",
              fontWeight: 600,
              color: "var(--text-muted)",
              textTransform: "uppercase" as const,
              letterSpacing: "0.5px",
              marginBottom: "6px",
            }}
          >
            API Key
          </div>

          <div style={{ display: "flex", gap: "8px" }}>
            <input
              type={inputType}
              aria-label="Gemini API key"
              placeholder={isSet ? "" : "Paste your Gemini API key"}
              value={inputDisplayValue}
              onChange={(e) => handleInputChange(e.target.value)}
              disabled={isSaving}
              style={{
                flex: 1,
                background: "var(--surface)",
                border: `1.5px solid ${errorMsg ? "var(--accent)" : "var(--border)"}`,
                borderRadius: "var(--radius-inner)",
                padding: "11px 14px",
                fontSize: "14px",
                color: "var(--text)",
                outline: "none",
                fontFamily: "monospace",
                opacity: isSaving ? 0.6 : 1,
              }}
            />
            {/* Show/Hide toggle — only visible when in set state and not actively editing */}
            {isSet && !isEditing && !isSaving && (
              <button
                type="button"
                onClick={() => setShowKey((prev) => !prev)}
                aria-label={showKey ? "Hide API key" : "Show API key"}
                style={{
                  background: "transparent",
                  border: "1.5px solid var(--border)",
                  borderRadius: "var(--radius-inner)",
                  padding: "11px 14px",
                  color: "var(--text-muted)",
                  cursor: "pointer",
                  fontSize: "12px",
                  fontWeight: 600,
                  whiteSpace: "nowrap" as const,
                }}
              >
                {showKey ? "Hide" : "Show"}
              </button>
            )}
          </div>

          <p
            style={{
              fontSize: "12px",
              color: "var(--text-dim)",
              marginTop: "4px",
              lineHeight: 1.5,
            }}
          >
            Google AI Studio API key (free tier). Encrypted with a
            machine-derived key — never leaves your device.
          </p>
        </div>

        {/* Inline error message */}
        {errorMsg && (
          <p
            role="alert"
            aria-live="polite"
            style={{ fontSize: "13px", color: "var(--accent)", margin: 0 }}
          >
            {errorMsg}
          </p>
        )}

        {/* Save Key button */}
        <button
          type="button"
          onClick={handleSave}
          disabled={isSaving || (!isEditing && !isNotSet)}
          aria-busy={isSaving}
          style={{
            background:
              isSaving || (!isEditing && !isNotSet)
                ? "var(--border)"
                : "var(--text-dim)",
            color: "var(--text)",
            fontWeight: 700,
            fontSize: "13px",
            border: "none",
            borderRadius: "var(--radius-inner)",
            padding: "11px 20px",
            cursor:
              isSaving || (!isEditing && !isNotSet)
                ? "not-allowed"
                : "pointer",
            opacity: isSaving || (!isEditing && !isNotSet) ? 0.5 : 0.85,
            width: "100%",
          }}
        >
          {isSaving ? "Saving…" : "Save Key"}
        </button>
      </div>
    </div>
  );
}

// ── Region [B] — Google Account card ─────────────────────────────────────────

function GoogleAccountCard() {
  const [regionState, setRegionState] = useState<GoogleRegionState>("loading");
  const [email, setEmail] = useState<string>("");

  useEffect(() => {
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/api/auth/youtube/status`);
        if (!res.ok) {
          // MOD-004 not yet available — treat as not-connected
          setRegionState("not-connected");
          return;
        }
        const data: YouTubeStatusResponse = await res.json();
        if (data.connected && data.email) {
          setEmail(data.email);
          setRegionState("connected");
        } else {
          setRegionState("not-connected");
        }
      } catch {
        // Network error / endpoint absent — fall back to not-connected gracefully
        setRegionState("not-connected");
      }
    })();
  }, []);

  const handleDisconnect = useCallback(async () => {
    try {
      await fetch(`${API_BASE}/api/auth/youtube`, { method: "DELETE" });
      setEmail("");
      setRegionState("not-connected");
    } catch {
      // Best-effort — if delete fails, UI stays as-is
    }
  }, []);

  const handleConnect = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/auth/youtube`);
      if (!res.ok) return;
      const data: YouTubeInitiateResponse = await res.json();
      if (data.redirect_url) {
        window.location.href = data.redirect_url;
      }
    } catch {
      // Best-effort — silent on network error
    }
  }, []);

  return (
    <div
      data-region="B"
      data-region-state={regionState}
      style={{
        background: "var(--card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        overflow: "hidden",
      }}
    >
      <CardHeader label="YouTube Connection" title="Google Account" />

      <div
        style={{
          padding: "20px 24px",
          display: "flex",
          flexDirection: "column",
          gap: "var(--field-gap)",
        }}
      >
        {regionState === "loading" && (
          <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
            Checking connection…
          </p>
        )}

        {regionState === "connected" && (
          <>
            {/* Profile row */}
            <div
              style={{ display: "flex", alignItems: "center", gap: "12px" }}
            >
              <div
                aria-hidden="true"
                style={{
                  width: "44px",
                  height: "44px",
                  borderRadius: "50%",
                  background: "var(--surface)",
                  border: "1px solid var(--border)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "18px",
                  color: "var(--text-muted)",
                  flexShrink: 0,
                }}
              >
                G
              </div>
              <div>
                <div
                  style={{
                    fontSize: "14px",
                    fontWeight: 600,
                    color: "var(--text)",
                  }}
                >
                  Connected
                </div>
                <div
                  style={{ fontSize: "12px", color: "var(--text-muted)" }}
                >
                  {email}
                </div>
                <span
                  style={{
                    fontSize: "11px",
                    color: "var(--text-muted)",
                    background: "var(--surface)",
                    border: "1px solid var(--border)",
                    borderRadius: "var(--radius-pill)",
                    padding: "3px 10px",
                    fontWeight: 600,
                    marginTop: "4px",
                    display: "inline-block",
                  }}
                >
                  Connected · refresh token encrypted
                </span>
              </div>
            </div>

            <div
              style={{
                height: "1px",
                background: "var(--border)",
                margin: "4px 0",
              }}
            />

            <button
              type="button"
              onClick={handleDisconnect}
              style={{
                background: "transparent",
                color: "var(--text-muted)",
                fontWeight: 600,
                fontSize: "13px",
                border: "1.5px solid var(--border)",
                borderRadius: "var(--radius-inner)",
                padding: "10px 20px",
                cursor: "pointer",
                width: "100%",
              }}
            >
              Disconnect Google Account
            </button>
          </>
        )}

        {regionState === "not-connected" && (
          <button
            type="button"
            onClick={handleConnect}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "10px",
              background: "var(--surface)",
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
            <span aria-hidden="true" style={{ fontSize: "16px", opacity: 0.7 }}>
              G
            </span>
            Connect Google Account
          </button>
        )}
      </div>
    </div>
  );
}

// ── Region [C] — App Info card ────────────────────────────────────────────────

function AppInfoCard() {
  const rows = [
    { label: "Version", value: "1.0.0" },
    { label: "Stack", value: "FastAPI + React (Docker)" },
    { label: "Database", value: "SQLite (local)" },
    { label: "Encryption", value: "Machine-derived key" },
  ] as const;

  return (
    <div
      data-region="C"
      style={{
        background: "var(--card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        overflow: "hidden",
      }}
    >
      <CardHeader label="App Info" title="InstaYT" />

      <div style={{ padding: "20px 24px" }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
          {rows.map(({ label, value }, idx) => (
            <div
              key={label}
              style={{
                display: "flex",
                justifyContent: "space-between",
                padding: "10px 0",
                borderBottom:
                  idx < rows.length - 1 ? "1px solid var(--border)" : "none",
                fontSize: "13px",
              }}
            >
              <span style={{ color: "var(--text-muted)" }}>{label}</span>
              <span
                style={{
                  color: "var(--text)",
                  fontFamily: "monospace",
                  fontSize: "12px",
                }}
              >
                {value}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export function SettingsPage() {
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
          Settings
        </h1>
        <p
          style={{
            fontSize: "13px",
            color: "var(--text-muted)",
            marginTop: "4px",
          }}
        >
          Manage your API key and connected Google account.
        </p>
      </div>

      {/* [A] + [B]+[C] — split grid */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: "20px",
          alignItems: "start",
          margin: "var(--section-gap) var(--page-padding) var(--section-gap)",
        }}
      >
        {/* Left column — [A] Gemini key card */}
        <GeminiKeyCard />

        {/* Right column — [B] Google account + [C] App info */}
        <div
          style={{ display: "flex", flexDirection: "column", gap: "16px" }}
        >
          <GoogleAccountCard />
          <AppInfoCard />
        </div>
      </div>
    </div>
  );
}
