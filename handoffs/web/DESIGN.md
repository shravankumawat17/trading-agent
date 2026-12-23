# Design System & Architecture — RupeeLens Research (`lane/web`)

## 1. Visual Direction Comparison

We evaluated two coherent light-theme directions for the private Indian Investment Research workstation:

| Dimension | Direction A: Warm Editorial Chat (Selected) | Direction B: Dense Brokerage Terminal |
|---|---|---|
| Primary feel | Crisp alabaster canvas (`#F7F8FA`), pure white cards (`#FFFFFF`), hairline borders (`#E4E7EC`), deep forest-teal accent (`#0F5E5B`) | Cool slate canvas (`#EEF1F5`), tightly boxed panels, electric blue accent (`#1D4ED8`) |
| Reference alignment | Aligns seamlessly with `chat interface.png` (airy chat + inline citation chips), TradingView light screener (`all stock option fearture.png`), Shadcn Fintech light adaptation (`dashboard layout.png`), and the editorial split hero (`hero section but not completed.png`) with the obsidian-framed 3D robot | Better for intraday order books, heavier and busier than needed for research-first reading |
| Readability & accessibility | Excellent contrast (`>= 4.5:1`), clear typographic hierarchy, generous breathing room for research prose & tables | Higher cognitive load on mobile and reading-heavy reports |
| Mobile adaptation | Collapsible drawer nav, stacked split hero, horizontal-scroll tables only | Requires aggressive hiding of panels |

**Decision:** Selected **Direction A (Warm Editorial Light Workstation)** with TradingView-inspired tabular data density strictly inside the Screener/Shortlist table and Asset Explorer, keeping the Chat and Home views calm, spacious, and immediately usable.

## 2. Reference Map

| Reference | Observation | Destination | Light-theme adaptation |
|---|---|---|---|
| `chat interface.png` | Minimal left rail with `+ New chat`, search, grouped recent sessions, bottom Settings; centered conversation column; subtle right-aligned prompt pill; inline citation chips; rounded bottom composer pill | Shell, `/sessions/[sessionId]`, `/sessions/[sessionId]/runs/[runId]` | Exact airy light surface (`#FFFFFF` main, `#F9FAFB` rail); citation chips link directly to Evidence Drawer |
| `all stock option fearture.png` | Category filter pills, view tabs (`Overview`, `Performance`, `Valuation`), crisp tabular-nums table, right contextual selected-instrument inspector | `/assets/[assetId]` & Shortlist Explorer | Pure white grid, hairline `#E4E7EC` dividers, semantic green/red paired with ▲/▼ arrows and text |
| `all stock dashbooard .png` | Clean interactive area/line chart with crosshair tooltip, summary cards below, right watchlist rail | `/assets/[assetId]` | Crisp SVG chart with crosshair, period controls, volume histogram, and keyboard-accessible data table |
| `dashboard layout.png` | Dark fintech dashboard with main chart, portfolio summary card, 3-col bottom grid | `/portfolio` (adapted to light) | Clean white cards, hairline borders, INR formatting, calm neutral-teal primary accent, zero neon glow |
| `hero section but not completed.png` | Editorial split hero: bold headline, concise subtitle, CTA on left; striking visual on right | `/` (Home) | Light editorial hero left + intake form right/below; rounded studio obsidian frame (`#0C1015`) housing the supplied Spline 3D robot |
| `panel structure.png` | Vertical grouped settings rail | `/settings` | Light grouped sidebar (`Display`, `Data & Mode`, `Methodology`, `Safety & Rights`) |

## 3. Core Design Tokens

- **Surfaces:** `--bg-canvas: #f7f8fa`, `--bg-surface: #ffffff`, `--bg-subtle: #f2f4f7`, `--bg-nav: #fafbfc`, `--bg-stage: #0c1015` (3D robot studio frame)
- **Borders:** `--border: #e4e7ec`, `--border-strong: #cfd5df`
- **Text:** `--text-primary: #101828`, `--text-secondary: #344054`, `--text-muted: #5c6778` (verified >= 4.5:1 on white & canvas)
- **Brand Accent:** `--accent: #0f5e5b`, `--accent-hover: #0b4a47`, `--accent-soft: #e7f3f2`, `--accent-contrast: #ffffff`
- **Semantic (always paired with text/symbol):**
  - Positive: `--pos-fg: #0d683d`, `--pos-bg: #e7f5ee`, `--pos-border: #b3dec7`
  - Warning: `--warn-fg: #8f4f00`, `--warn-bg: #fff5e0`, `--warn-border: #efd097`
  - Negative: `--neg-fg: #a4262c`, `--neg-bg: #fdeeef`, `--neg-border: #f0bcbc`
  - Info: `--info-fg: #1b4db2`, `--info-bg: #edf3ff`, `--info-border: #bcd1fa`
- **Typography:** `Inter` / system fallback via `--font-sans`, `ui-monospace` via `--font-mono` strictly for IDs, digests, sequence numbers, and code. Tabular figures (`font-variant-numeric: tabular-nums`) on every financial value.
- **Spacing & Radii:** 4px base grid; `--radius-sm: 6px`, `--radius-md: 10px`, `--radius-lg: 14px`, `--radius-pill: 999px`.
- **Motion:** Subtle `160ms cubic-bezier(0.22, 1, 0.36, 1)` transitions; respects `prefers-reduced-motion: reduce`.

## 4. Hero 3D Robot Decision

- Uses the owner-supplied Spline embed (`@splinetool/viewer@1.9.54` + `https://prod.spline.design/kZDDjO5HuC9GJUM2/scene.splinecode`).
- Isolated client component (`src/components/hero/HeroRobot.tsx`) with duplicate-script guard, load timeout, error boundary/fallback, `prefers-reduced-motion` toggle, and an original crisp inline SVG geometric research core fallback shown immediately while loading and when offline/blocked.
- Never blocks or intercepts pointer events on the research intake form.
