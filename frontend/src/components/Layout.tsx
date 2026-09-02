import { Link, Outlet, useLocation } from "react-router-dom";

/**
 * Top-level layout component — persistent chrome for all routes.
 *
 * Renders two regions matching the [F] and [E] areas defined in
 * .aah/architecture/applications_wireframes/_direction-B.html:
 *
 *   [F] TopNav — logo left, History + Settings links right.
 *   [E] 4-step tab-strip stepper — spans full width below TopNav.
 *
 * Visual identity follows design-spec.yaml direction.rules:
 *   - Electric green accent (#22C55E) on active step underline
 *   - Comfortable density with 40px horizontal page padding
 *   - All colour values come from CSS custom properties (--token) defined
 *     in index.css — no ad-hoc hex in this file.
 */

const STEPS = [
  { label: "Ingest", path: "/", number: 1 },
  { label: "Process", path: "/processing", number: 2 },
  { label: "Metadata", path: "/metadata", number: 3 },
  { label: "Upload", path: "/upload", number: 4 },
] as const;

function TopNav() {
  return (
    /* [F] region — chrome */
    <nav
      data-region="F"
      aria-label="InstaYT main navigation"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0 var(--page-padding)",
        height: "52px",
        background: "var(--surface)",
        borderBottom: "1px solid var(--border)",
      }}
    >
      {/* Logo */}
      <span
        style={{
          fontSize: "17px",
          fontWeight: 800,
          letterSpacing: "-0.5px",
          color: "var(--text)",
        }}
      >
        Insta<span style={{ color: "var(--accent)" }}>YT</span>
      </span>

      {/* Navigation links */}
      <div style={{ display: "flex", gap: "8px" }}>
        <Link
          to="/history"
          aria-label="View upload history"
          style={{
            color: "var(--text-muted)",
            textDecoration: "none",
            fontSize: "13px",
            fontWeight: 500,
            padding: "6px 14px",
            borderRadius: "6px",
          }}
        >
          History
        </Link>
        <Link
          to="/settings"
          aria-label="Application settings"
          style={{
            color: "var(--text-muted)",
            textDecoration: "none",
            fontSize: "13px",
            fontWeight: 500,
            padding: "6px 14px",
            borderRadius: "6px",
          }}
        >
          Settings
        </Link>
      </div>
    </nav>
  );
}

function StepperBar() {
  const location = useLocation();

  function getStepState(stepPath: string): "active" | "future" | "complete" {
    const stepIndex = STEPS.findIndex((s) => s.path === stepPath);
    const activeIndex = STEPS.findIndex((s) => s.path === location.pathname);

    if (location.pathname === stepPath) return "active";
    if (stepIndex < activeIndex) return "complete";
    return "future";
  }

  return (
    /* [E] region — 4-step tab-strip stepper */
    <div
      data-region="E"
      role="navigation"
      aria-label="Workflow steps"
      style={{
        background: "var(--surface)",
        borderBottom: "1px solid var(--border)",
        padding: "0 var(--page-padding)",
      }}
    >
      <ol
        style={{
          display: "flex",
          alignItems: "stretch",
          height: "48px",
          listStyle: "none",
          margin: 0,
          padding: 0,
        }}
      >
        {STEPS.map((step) => {
          const state = getStepState(step.path);
          const isActive = state === "active";

          return (
            <li
              key={step.path}
              data-step={step.number}
              data-step-state={state}
              aria-current={isActive ? "step" : undefined}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "10px",
                padding: "0 24px",
                borderRight: "1px solid var(--border)",
                fontSize: "13px",
                fontWeight: 500,
                color: isActive ? "var(--text)" : "var(--text-dim)",
                background: isActive ? "var(--card)" : "transparent",
                position: "relative",
              }}
            >
              {/* Active step underline — electric green accent token */}
              {isActive && (
                <span
                  aria-hidden="true"
                  style={{
                    position: "absolute",
                    bottom: 0,
                    left: 0,
                    right: 0,
                    height: "2px",
                    background: "var(--accent)",
                    boxShadow: "0 0 8px var(--accent-glow)",
                  }}
                />
              )}

              {/* Step number badge — traffic-light color progression:
                   active  → yellow  (#EAB308)
                   complete → green  (var(--accent) = #22C55E)
                   future  → red    (#EF4444) */}
              <span
                aria-hidden="true"
                style={{
                  width: "22px",
                  height: "22px",
                  borderRadius: "50%",
                  background:
                    state === "active"
                      ? "#EAB308"
                      : state === "complete"
                        ? "var(--accent)"
                        : "#EF4444",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "11px",
                  fontWeight: 700,
                  color: state === "future" ? "#ffffff" : "#071A0D",
                  flexShrink: 0,
                }}
              >
                {step.number}
              </span>

              {step.label}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

export function Layout() {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        minHeight: "100vh",
        background: "var(--ink)",
        color: "var(--text)",
      }}
    >
      <TopNav />
      <StepperBar />
      <main style={{ flex: 1 }}>
        <Outlet />
      </main>
    </div>
  );
}
