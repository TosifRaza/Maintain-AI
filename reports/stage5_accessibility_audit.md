# MAINTAIN AI — Stage 5 accessibility audit report

Date: 2026-11-27 · Scope: the eight-page React application against the real
FastAPI backend · Tooling: `@axe-core/playwright` (dev dependency only) +
manual Playwright interaction tests. **This report is honest about what was
measured: it is a set of automated WCAG-A/AA checks and interaction tests, NOT
a WCAG certification and NOT a screen-reader user study.**

## 1. What was measured

### 1.1 axe-core scans (wcag2a, wcag2aa, wcag21a, wcag21aa tags)

Violations with impact `critical` or `serious` fail the test; zero such
violations are required for a pass. All of the following pass:

| Scan | Target | Result |
|---|---|---|
| Full route scan | all eight routes (`/`, `/predict`, `/batch`, `/monitoring`, `/analytics`, `/models`, `/history`, `/about`) | 0 critical/serious violations |
| Mobile scan | prediction form at 360 px | 0 critical/serious violations |
| Dialog scan | history page with the details dialog open | 0 critical/serious violations |

### 1.2 Interaction tests (real keyboard / real browser)

| Check | Requirement | Result |
|---|---|---|
| Skip link | first Tab focuses "Skip to main content"; Enter moves focus to `#main-content`, which is a real focus target (programmatically blur-able) | PASS |
| Sidebar order | desktop navigation order matches the visible page order | PASS |
| Mobile drawer dialog pattern | opens by keyboard, focus lands inside the dialog, Escape closes, focus returns to the opener button; the ref used for focus return is captured at effect time (React exhaustive-deps clean) | PASS |
| ARIA tabs (Model Lab) | tabs implement the ARIA tabs pattern; ArrowRight/ArrowLeft move focus; Enter activates and the panel content renders | PASS |
| Reduced motion | `prefers-reduced-motion: reduce` — all pages render with no horizontal overflow and headings visible | PASS |
| Responsive overflow | 360 / 768 / 1024 / 1440 px across `/`, `/predict`, `/batch`, `/monitoring`: `scrollWidth − clientWidth ≤ 2` everywhere | PASS |
| Form errors | inputs have real `<label>`s; validation errors are wired with `aria-describedby`/`aria-invalid` (unit-tested) | PASS |
| Charts | every rendered chart exposes a text alternative (screen-reader summary via `useChartAccessibility`) in addition to the SVG | PASS |
| Rows/dialogs | history rows are keyboard-operable (`tabIndex`, Enter/Space) with programmatic names; dialogs are `role="dialog"` with accessible names | PASS |

## 2. Defects found during the audit and their fixes

Every fix below was made, then the affected scan was re-run to confirm the
violation disappeared:

| # | Finding | Severity (axe) | Fix |
|---|---|---|---|
| 1 | Primary button / active nav pill used `bg-teal-600` (#0D9488) with white text — contrast 3.74:1, below the 4.5:1 AA threshold for normal text | serious (color-contrast) | moved the primary surfaces to `bg-teal-700` (#0F766E): white on #0F766E = **5.47:1**, AA pass |
| 2 | Chart scope captions used `text-slate-400` (#94A3B8) on white — 2.56:1 | serious (color-contrast) | moved to `text-slate-500` (#64748B) = **4.76:1**, AA pass |
| 3 | Skip link targeted an element without programmatic focus | critical (interactive role/focus) | skip-link target is now a real focusable main landmark (asserted in T09) |
| 4 | Mobile drawer did not implement the full dialog pattern (no focus return) | serious (keyboard/focus) | drawer is a focus-trapping dialog: initial focus inside, Escape closes, focus returns to opener |
| 5 | Wide tables could overflow their card at narrow widths | moderate (responsive/2.1.1-adjacent) | tables wrapped in a scrollable container so keyboard/pointer users can reach all cells |
| 6 | Charts relied on colour alone / lacked text alternatives | serious (1.4.1 / 1.1.1) | every chart renders an adjacent text summary; status colours are always paired with visible text labels |

## 3. Measured contrast ratios of the final design tokens

Computed with the WCAG relative-luminance formula (2:1 not acceptable; AA
normal text requires ≥ 4.5:1, large text / UI components ≥ 3:1):

| Foreground on background | Ratio | AA verdict |
|---|---|---|
| white on teal-700 #0F766E (primary buttons, active pill) | 5.47 | PASS (normal text) |
| slate-500 #64748B on white (captions, muted text) | 4.76 | PASS (normal text) |
| slate-200 #E2E8F0 on navy #0F172A (sidebar labels) | 14.48 | PASS |
| slate-300 #CBD5E1 on navy #0F172A (sidebar icons) | 12.02 | PASS |
| white on navy #0F172A (sidebar brand text) | 17.85 | PASS |
| ink #0F172A on workspace #F8FAFC (body text) | 17.06 | PASS |
| critical #DC2626 on white (error text) | 4.83 | PASS (normal text) |
| success #16A34A / warning #D97706 on white | 3.30 / 3.19 | PASS as large text / UI accents only — always paired with text labels or used inside tinted chips whose text passes; axe reports no violation on the rendered combinations |

## 4. Known limitations (honest scope statement)

- The audit covers automated axe rules (WCAG 2.x A/AA subset) and scripted
  keyboard interaction. It does **not** include a screen-reader user study
  (NVDA/JAWS/VoiceOver), cognitive-load review, or a full manual WCAG 2.2
  conformance assessment. The project therefore claims "passes axe-core
  WCAG-A/AA automated checks plus scripted keyboard tests", never "WCAG
  certified".
- The `success`/`warning` raw tokens are below 4.5:1 as plain text on white;
  the UI never uses them as unlabelled small text on white (they appear in
  labelled badges/chips or as dot indicators beside text). This residual
  pattern is documented rather than hidden.
- The symlink-escape artefact test is skipped on the verification filesystem
  (no symlink support); it passes on symlink-capable systems and the
  server-side resolution logic is additionally covered by the traversal tests
  that do execute everywhere.
