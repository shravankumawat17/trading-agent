# Lane Handoff — WEB (`lane/web`)

- **Baseline Tag / SHA:** `g0-contract-v1` (`9e43a201b05dc63a892c67678582addb84ea55d3`)
- **Applied Contract Version:** `1.0.0` (OpenAPI `1.0.0`)
- **Branch / Worktree:** `lane/web` (`C:/Users/shrav/.codex/worktrees/stock-g0-web/stock-predictor`)
- **Local Demo URL:** `http://127.0.0.1:3001` (no backend required)

## Summary of Work Completed

Redesigned and verified the complete light-first **RupeeLens** Indian Investment Research web workspace with **zero new npm dependencies** and **zero modifications** to shared contracts (`contracts/`, `fixtures/`, `apps/web/src/api/generated/schema.ts`, `package.json`, or `package-lock.json`).

Key improvements:
- **Standalone Deterministic Demo Mode (`src/lib/demo-fixtures.ts`, `src/lib/demo-adapter.ts`, `src/lib/workspace-context.tsx`)**: Works end-to-end with the FastAPI backend stopped, producing **0 console errors** and **0 page errors**, while preserving the typed `openapi-fetch` contract boundary for G2/G3 integration.
- **Warm Editorial Light Design System (`src/app/globals.css`, `src/app/layout.tsx`, `src/components/ui/Icons.tsx`)**: Inter + JetBrains Mono via `next/font/google`, unified 1.75px stroke SVG icon set, accessible light palette with optional Dark mode & Compact table density in Settings.
- **Home Hero & Supplied 3D Robot (`src/components/hero/HeroRobot.tsx`, `src/app/page.tsx`)**: Isolated client-side Spline viewer (`@splinetool/viewer@1.9.54` + owner-supplied `scene.splinecode`) inside a studio obsidian frame with duplicate-script guard, manual toggle, `prefers-reduced-motion` detection, and lightweight inline SVG fallback when offline or blocked.
- **Structured Intake, Chat, Run Report, Shortlist & Replay (`IntakeForm.tsx`, `sessions/[sessionId]/page.tsx`, `RunReportView.tsx`)**: Fixture presets, validation, follow-up composer with citation chips, interactive RunStatus preview across all 13 states + `NO_ELIGIBLE`/`NO_EDGE`, Pause/Resume/Cancel demo transitions, candidate filter/search table, verbatim allocation (`EQ-A × 4`, `EQ-D × 1`, `INR 180.00` cash left), Evidence Digest Inspector, synthetic subagent preview (`CR-WEB-02`), and live SSE dedup/gap-recovery demo.
- **Asset Explorer & Interactive Charts (`AssetChart.tsx`, `assets/[assetId]/page.tsx`)**: TradingView-inspired watchlist split layout over the 9 canonical G0 instruments; OHLC candlesticks with volume bars, hover/focus crosshair & filled/hollow a11y styling for equities/ETFs; NAV area/line chart (never candles) for mutual funds & commodity FoFs; commodity vehicle vs benchmark separation notice.
- **Portfolio, History & Settings**: Golden `EQ-A` valuation (`INR 3,700.00` / `3,630.00` / `70.00`), manual transaction recording form with reset, searchable session history, and grouped vertical settings panel (`Display`, `Data & Demo Mode`, `Methodology`, `Safety & Rights`).

## Quick Start (Standalone Demo)

```powershell
cd "C:\Users\shrav\.codex\worktrees\stock-g0-web\stock-predictor\apps\web"
npm run build
npx next start --hostname 127.0.0.1 --port 3001
```

Open `http://127.0.0.1:3001`. Switch to **Auto-detect API** in Settings when running the local FastAPI backend on `127.0.0.1:8000`.
