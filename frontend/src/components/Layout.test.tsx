/**
 * Tests for F-MOD-001-rework-01: StepperBar traffic-light badge color progression.
 *
 * Behavioral expectation (from F-MOD-001.md §[E]):
 *   - active step → yellow badge (#EAB308)
 *   - complete step → green badge (var(--accent) = #22C55E)
 *   - future/not-started step → red badge (#EF4444)
 *
 * Uses the real MemoryRouter (no mocks) to control the active route.
 * Data-step-state attributes on <li> elements are the authoritative state signal.
 */
import { render } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { Layout } from "./Layout";

/** Render the Layout (including StepperBar) at a given URL path. */
function renderAtPath(urlPath: string) {
  return render(
    <MemoryRouter initialEntries={[urlPath]}>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<div data-testid="page-ingest" />} />
          <Route path="processing" element={<div data-testid="page-processing" />} />
          <Route path="metadata" element={<div data-testid="page-metadata" />} />
          <Route path="upload" element={<div data-testid="page-upload" />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

/** Return the badge <span> inside a stepper <li>.
 *  The badge contains the step number as text content, distinguishing it from
 *  the underline span (which is void/empty) that also carries aria-hidden="true". */
function getBadge(stepLi: Element): HTMLElement {
  const spans = Array.from(stepLi.querySelectorAll("span[aria-hidden='true']"));
  const badge = spans.find(
    (span) => (span.textContent ?? "").trim() !== "",
  ) as HTMLElement | undefined;
  if (!badge) throw new Error("Badge span (with text content) not found in step <li>");
  return badge;
}

// ── State attribute tests ──────────────────────────────────────────────────────

test("test_F_MOD_001_rework_01_step1_active_when_at_ingest_route", () => {
  const { container } = renderAtPath("/");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  expect(stepLis[0].getAttribute("data-step-state")).toBe("active");
});

test("test_F_MOD_001_rework_01_steps_234_future_when_at_ingest_route", () => {
  const { container } = renderAtPath("/");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  expect(stepLis[1].getAttribute("data-step-state")).toBe("future");
  expect(stepLis[2].getAttribute("data-step-state")).toBe("future");
  expect(stepLis[3].getAttribute("data-step-state")).toBe("future");
});

test("test_F_MOD_001_rework_01_step1_complete_step2_active_at_processing_route", () => {
  const { container } = renderAtPath("/processing");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  expect(stepLis[0].getAttribute("data-step-state")).toBe("complete");
  expect(stepLis[1].getAttribute("data-step-state")).toBe("active");
  expect(stepLis[2].getAttribute("data-step-state")).toBe("future");
  expect(stepLis[3].getAttribute("data-step-state")).toBe("future");
});

// ── Badge color tests ──────────────────────────────────────────────────────────
// jsdom normalises inline hex values to rgb(); CSS vars are kept as-is.
// Yellow  #EAB308 → rgb(234, 179, 8)
// Red     #EF4444 → rgb(239, 68, 68)
// Green   var(--accent) → stored as "var(--accent)" (jsdom cannot resolve custom props)

test("test_F_MOD_001_rework_01_active_badge_is_yellow", () => {
  const { container } = renderAtPath("/");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  const activeBadge = getBadge(stepLis[0]);
  // Yellow (#EAB308) — jsdom normalises to rgb
  expect(activeBadge.style.background).toBe("rgb(234, 179, 8)");
});

test("test_F_MOD_001_rework_01_complete_badge_is_green_accent", () => {
  const { container } = renderAtPath("/processing");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  // Step 1 is complete at /processing
  const completeBadge = getBadge(stepLis[0]);
  // Green — stored as CSS variable (jsdom cannot resolve custom properties)
  expect(completeBadge.style.background).toBe("var(--accent)");
});

test("test_F_MOD_001_rework_01_future_badge_is_red", () => {
  const { container } = renderAtPath("/");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  // Steps 2-4 are future at /
  const futureBadge = getBadge(stepLis[1]);
  // Red (#EF4444) — jsdom normalises to rgb
  expect(futureBadge.style.background).toBe("rgb(239, 68, 68)");
});

test("test_F_MOD_001_rework_01_active_underline_remains_accent_green", () => {
  const { container } = renderAtPath("/");
  const stepLis = container.querySelectorAll("[data-region='E'] li");
  const activeLi = stepLis[0] as HTMLElement;
  // The underline span is the first aria-hidden child with position absolute
  const underline = activeLi.querySelector(
    "span[aria-hidden='true'][style*='position: absolute'], span[aria-hidden='true'][style*='bottom']",
  ) as HTMLElement | null;
  // The underline span should use var(--accent) — electric green
  expect(underline).not.toBeNull();
  expect(underline!.style.background).toBe("var(--accent)");
});
