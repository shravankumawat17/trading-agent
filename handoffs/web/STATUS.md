# Lane Handoff — WEB (`lane/web`)

- **Baseline Tag / SHA:** `g0-contract-v1` (`9e43a201b05dc63a892c67678582addb84ea55d3`)
- **Applied Contract Version:** `1.0.0` (OpenAPI `1.0.0`)
- **Branch / Worktree:** `lane/web` (`C:/Users/shrav/.codex/worktrees/stock-g0-web/stock-predictor`)
- **Final Local Commit:** Recorded on `lane/web` after verification

## Route & Component Map

| Route | Component / File | Purpose |
|---|---|---|
| `/` | `src/app/page.tsx`, `src/components/intake/IntakeForm.tsx` | Structured investment intake (INR capital, horizon, 5 asset categories, objective, risk, sector/exclusion constraints, free text) |
| `/sessions/[sessionId]` | `src/app/(workspace)/sessions/[sessionId]/page.tsx` | Session follow-up chat composer & new revision run form |
| `/sessions/[sessionId]/runs/[runId]` | `src/app/(workspace)/sessions/[sessionId]/runs/[runId]/page.tsx`, `src/components/research/RunReportView.tsx` | Run status banners (all 13 `RunStatus` states + `NO_ELIGIBLE`/`NO_EDGE`), stage pipeline, pause/resume/cancel commands, candidate disposition table, evidence drawer, allocation table, SSE event replay with `seq` dedup & gap detection, subagent unavailable notice |
| `/assets/[assetId]` | `src/app/(workspace)/assets/[assetId]/page.tsx`, `src/components/charts/AssetChart.tsx` | Dedicated asset research workspace with SVG OHLC candle chart for equities/ETFs/commodity ETFs and NAV line chart for mutual funds/commodity funds (never candles for NAV), commodity vehicle notice, and report decision context |
| `/portfolio` | `src/app/(workspace)/portfolio/page.tsx` | Manual external transaction ledger (`Idempotency-Key`, reversal support), golden `EQ-A` valuation (`INR 3,700` / `3,630` / `70`), graceful HTTP `503` notice for general accounting |
| `/history` | `src/app/(workspace)/history/page.tsx` | Searchable saved sessions list |
| `/settings` | `src/app/(workspace)/settings/page.tsx` | Local display preferences (theme, density) and read-only safety/fixture status indicators |

Shared client helpers: `src/api/client-wrapper/{client,types,errors,sse}.ts`, `src/lib/format.ts`, `src/components/layout/AppShell.tsx`, `src/components/ui/Badge.tsx`.

No extra runtime libraries were added; `package.json`, `package-lock.json`, and `src/api/generated/schema.ts` remain untouched.

## Acceptance Coverage

| ID | Status | Notes |
|---|---|---|
| WEB-01 | PASS | Structured intake validates INR capital, horizon, and asset category; submits via generated client with `Idempotency-Key` |
| WEB-02 | PASS | Renders persisted run stage/status/candidates/allocation; navigation persists; subagent cards show typed G0 unavailable state |
| WEB-03 | PASS | `src/api/client-wrapper/sse.ts` tested (`scripts/sse-replay.test.mjs`) for `seq` deduplication, gap detection, and `Last-Event-ID` streaming |
| WEB-04 | PASS | All 13 `RunStatus` states and `NO_ELIGIBLE`/`NO_EDGE` outcomes mapped cleanly with explicit labels and descriptions |
| WEB-05 | PASS | Displays backend candidate statuses, reason codes, residual cash (`INR 180.00`), and evidence refs verbatim (zero browser financial math) |
| WEB-06 | PASS | OHLC candles for equities/ETFs, NAV line chart for `MF-A`/`GOLD-F`, commodity vehicle/reference distinction, keyboard-accessible tables |
| WEB-07 | PASS | Asset workspace reads `?runId=` to restore report decision context alongside price/NAV series |
| WEB-08 | PASS | Portfolio page defaults to golden `EQ-A` entry and surfaces backend `INR 3,700` / `3,630` / `70` or HTTP `503` cleanly |
| WEB-09 | PASS (with note) | `typecheck`, `lint` (0 errors), unit tests (3/3), and `next build` pass. `npm run check:api` differs only due to Windows CRLF checkout (see `CONTRACT-REQUESTS.md` CR-WEB-01) |
| WEB-10 | PENDING OWNER/BROWSER QA | Production build verified; live interactive browser screenshot capture against running backend+web servers is documented in `TEST-RESULTS.md` as next optional QA gate if Playwright/browser session is attached |

## Contract Requests & Limits
See [CONTRACT-REQUESTS.md](CONTRACT-REQUESTS.md) for CR-WEB-01 (`.gitattributes` LF), CR-WEB-02 (subagent cards API), and CR-WEB-03 (general portfolio valuation).
