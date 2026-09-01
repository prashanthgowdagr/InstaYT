import type { Config } from "tailwindcss";

/**
 * Tailwind CSS configuration — InstaYT frontend.
 *
 * Design tokens are sourced from .aah/architecture/design-spec.yaml
 * (ui_system: frontend-design, mode: dark).  All colour, type, spacing, and
 * radius values below correspond exactly to the tokens defined there; no
 * ad-hoc hex values are used in component styles.
 */
const config: Config = {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // ── Colour tokens ─────────────────────────────────────────────────────
      colors: {
        ink: "#080D08",
        surface: "#0E170E",
        card: "#162416",
        accent: {
          DEFAULT: "#22C55E",
          bright: "#86EFAC",
          glow: "rgba(34,197,94,0.2)",
        },
        text: {
          DEFAULT: "#ECFCE5",
          muted: "#6EE7B7",
          dim: "#4B6F5A",
        },
        border: {
          DEFAULT: "#1A3020",
          strong: "#22C55E",
        },
      },
      // ── Type tokens ───────────────────────────────────────────────────────
      fontFamily: {
        display: ["system-ui", "-apple-system", "sans-serif"],
        body: ["system-ui", "-apple-system", "sans-serif"],
        mono: ["ui-monospace", "monospace"],
      },
      // ── Spacing tokens ────────────────────────────────────────────────────
      spacing: {
        "page-x": "40px",
        "section-gap": "24px",
        "panel-internal": "28px",
        "field-gap": "15px",
      },
      // ── Radius tokens ─────────────────────────────────────────────────────
      borderRadius: {
        card: "12px",
        inner: "8px",
        pill: "999px",
      },
    },
  },
  plugins: [],
};

export default config;
