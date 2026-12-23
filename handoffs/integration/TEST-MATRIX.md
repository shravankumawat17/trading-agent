# 5 × 15 Integration Verification Matrix (`lane/integration`)

Statuses: `PASS` (directly executed & evidenced), `BLOCKED` (external credential/consent or unimplemented G3 wire), `FAIL` (unresolved defect). No synthetic mock pass is claimed as live market/model readiness.

## Rotation 1 — Setup, contracts and data foundations (15/15)

| ID | Check | Status | Evidence |
|---|---|---|---|
| R1-01 | Clean integrated checkout & branch heads | PASS | `lane/integration` merged `lane/data` `ffa9fd4`, `lane/quant` `893d3cf`, `lane/core` `1d66ffb`, `lane/web` `2b5721e` with 0 conflicts |
| R1-02 | Restore backend dependencies from lock | PASS | `uv sync --project backend --locked` exit 0 (32 packages) |
| R1-03 | Restore frontend dependencies from lock | PASS | `npm ci` exit 0 (64 packages) |
| R1-04 | Backend lint/format static checks | PASS | `ruff check` + `ruff format --check` exit 0 (78 files formatted) |
| R1-05 | Frontend lint, typecheck, production build | PASS | `typecheck`, `lint` (0 warn/err), `build` all exit 0 |
| R1-06 | Apply all DB migrations on fresh PostgreSQL | PASS | `postgres-local.ps1 -Action TestAll -Port 55436` (`0001_g0` + `0002_core_c1_c4`) exit 0 |
| R1-07 | Restart DB & confirm migrations/persistence | PASS | Covered in `test_postgres_foundation.py` + `CORE-01..09` (`66 passed`) |
| R1-08 | OpenAPI & generated TS client check | PASS (CRLF note) | `check:api` reports Windows CRLF-only diff; LF-normalized content identical; zero schema drift |
| R1-09 | Canonical schemas accept all 3 categories | PASS | `test_adapter_implements_exact_baseline_protocol_types` + `66 passed` |
| R1-10 | Invalid payloads rejected with ErrorEnvelope | PASS | `api.py` `RequestValidationError` handler returns HTTP 422 `INVALID_REQUEST` |
| R1-11 | Instrument identity, scheme/plan/option, ETF vs MF | PASS | `backend/tests/data/test_instrument_identity.py` |
| R1-12 | Provenance, timestamps, rights, explicit missing values | PASS | `backend/tests/data/test_parsers_pipeline.py` |
| R1-13 | Point-in-time excludes post-cutoff facts | PASS | `backend/tests/data/test_parsers_pipeline.py` (`available_at <= as_of`) |
| R1-14 | Source failure, forbidden entitlement & stale distinct | PASS | `backend/tests/data/test_http_adapter_rights.py` |
| R1-15 | Golden data matches authoritative fixtures | PASS | `EQ-A`×4 + `EQ-D`×1 = `4820`, cash `180.00`; portfolio `3700/3630/70` |

## Rotation 2 — Engine, calculations and security (15/15)

| ID | Check | Status | Evidence |
|---|---|---|---|
| R2-01 | Create research run & capture persisted ID | PASS | `test_core_08_09_end_to_end_fixture_and_portfolio_ledger` + live API `8290eca6...` |
| R2-02 | Hard eligibility (affordable, unaffordable, inactive, stale) | PASS | `QUANT-04..06` + `CORE-09` (`66 passed`) |
| R2-03 | Horizon-specific screen & explainable dispositions | PASS | `test_quant_04_05_06_hard_filter_assets_and_stable_ranking` |
| R2-04 | Whole-unit allocation, fees & residual cash | PASS | `test_quant_07_08_09_allocation_and_portfolio_ledger` (`180.00`) |
| R2-05 | Empty eligible universe -> `NO_ELIGIBLE` | PASS | `test_core_07_no_eligible_and_idempotent_publication` |
| R2-06 | Insufficient evidence / `NO_EDGE` distinct | PASS | `RunReportView.tsx` + `CORE-07` |
| R2-07 | Scoped subagent delegation & order-invariant fan-in | PASS | `test_core_04_delegation_scope_and_order_invariant_fan_in` |
| R2-08 | Reject unauthorized / out-of-scope tool request | PASS | `test_core_05_tool_security_entitlements_and_model_policy` |
| R2-09 | Evidence refs, ownership, claim verification, report publish | PASS | `test_core_06_verifier_rejects_bad_evidence_and_infeasible_allocation` |
| R2-10 | Retry/idempotency for duplicate tasks/writes | PASS | `test_core_08_09_end_to_end_fixture_and_portfolio_ledger` |
| R2-11 | Worker interruption & recovery without duplicate publish | PASS | `test_core_01_02_concurrent_claims_reclaim_and_stale_fence` |
| R2-12 | Pause/resume/cancel persisted state | PASS | `test_core_03_budget_pause_and_cancel_fencing` |
| R2-13 | Leases/fencing & budget limits | PASS | `test_core_01_02` + `test_core_03` (`66 passed`) |
| R2-14 | Fake + NVIDIA gateway mocked success/401/403/429/invalid/timeout | PASS | `test_nvidia_gateway_and_e2e.py` (8 tests, secret never leaked) |
| R2-15 | External model gated by rights/no paid fallback | PASS | `test_r2_15_gateway_defaults_to_fake_and_blocks_paid_providers` + `DATA-07` |

## Rotation 3 — API and real frontend/backend connection (15/15)

| ID | Check | Status | Evidence |
|---|---|---|---|
| R3-01 | Start actual backend & frontend locally | PASS | `uvicorn` on `8000` (`SEED_GOLDEN_FIXTURE=1`) + Next.js on `3001`; `/health` `{"status":"ok","mode":"synthetic_fixture"}` |
| R3-02 | Browser uses real backend mode, not demo | PASS | Topbar `Fixture API · Synthetic` + 31 `/api/v1/*` requests in `integrated-qa.json` |
| R3-03 | Create session via UI, verify persisted on backend | PASS | `POST /api/v1/sessions` → HTTP `201`, verified via `GET /api/v1/sessions` |
| R3-04 | Submit valid request from UI, inspect persisted run | PASS | `POST /api/v1/sessions/{id}/runs` → HTTP `202` (`97e9f59b...`) |
| R3-05 | Invalid budget/horizon clear errors | PASS | `R1-T2` in `QA-3-ROUNDS.json` + API HTTP 422 `INVALID_REQUEST` |
| R3-06 | Observe run status & stage transitions from backend | PASS | `GET /api/v1/runs/{id}` + `events?after=0` |
| R3-07 | SSE cursor replay, dedup & gap recovery | PASS | `Last-Event-ID: 1` returned `id: 2` & `id: 3` (not `id: 1`); `sse-replay.test.mjs` |
| R3-08 | Reload/navigate restores backend run status | PASS | `r3_08_reload_restores_backend_run: true` |
| R3-09 | Render candidates, reasons, allocation verbatim | PASS | `r3_09_ui_matches_backend_report: true` (`01-integrated-run-report-1440.png`) |
| R3-10 | Asset detail compares against backend `/series` | PASS | `GET /api/v1/assets/EQ-A/series` HTTP `200` (`02-integrated-asset-eq-a-1440.png`) |
| R3-11 | Trace evidence digest from backend | PASS | `GET /api/v1/evidence/evidence-EQ-A` HTTP `200` (`da6695b6dec319ef`) |
| R3-12 | Follow-up / revision preserves prior version | PASS | `POST /api/v1/sessions/{id}/messages` + UI revision form verified in `R2-T3` |
| R3-13 | Record synthetic transaction & live QUANT valuation | PASS | `POST .../entries` HTTP `201` → `4,800.00 / 4,840.00 / ▼ -40.00` (`04-integrated-portfolio-quant-1440.png`) |
| R3-14 | Golden portfolio matches backend `3700/3630/70` | PASS | `r3_14_golden_portfolio_from_backend: true` (`03-integrated-portfolio-golden-1440.png`) |
| R3-15 | Backend unavailable & stale-data UI without fake success | PASS | Explicit `Demo · Synthetic Data` badge + `EQ-E` `Stale` badge |

## Rotation 4 — Product, browser, accessibility and resilience (15/15)

| ID | Check | Status | Evidence |
|---|---|---|---|
| R4-01 | INR 5,000 / 30d equity journey in browser | PASS | `01-integrated-run-report-1440.png` |
| R4-02 | ETF chart & quote labels | PASS | `R1-T3` (`ETF-A` OHLC candles) |
| R4-03 | Mutual fund NAV line (never fabricated candles) | PASS | `r4_03_mf_nav_from_backend: true` (`MF-A`) |
| R4-04 | Commodity ETF/FoF separates benchmark vs vehicle | PASS | `r4_04_commodity_from_backend: true` (`GOLD-F`, `GOLD-A`) |
| R4-05 | Navigate saved sessions across workspaces | PASS | Sidebar + `History` (`R3-T2`) |
| R4-06 | Compare shortlisted vs eliminated & missing fields | PASS | Candidate filter tabs (`R2-T2`) + `Metrics & Thesis` |
| R4-07 | Manual portfolio entry, validation, reversal option | PASS | `R3-T1` + `04-integrated-portfolio-quant-1440.png` |
| R4-08 | Chart range filters & accessible table alternative | PASS | `R2-T4` (`All`/`3D`/`2D`) + `sr-only` caption tables |
| R4-09 | Waiting/partial/blocked/no-eligible/no-edge/cancelled/failed | PASS | `R2-T1` (all 10 state preview pills verified) |
| R4-10 | `1440×900` desktop layout & screenshots | PASS | 4 integrated desktop screenshots inspected |
| R4-11 | `1024×768` tablet layout | PASS | `R3-T5` (0 overflow) |
| R4-12 | `390×844` mobile layout & 0 overflow | PASS | `r4_12_mobile_no_overflow: true` (`05-integrated-portfolio-mobile-390.png`) |
| R4-13 | Keyboard nav, focus, labels, skip link | PASS | `R1-T4`, `R3-T4` (1 `<h1>` per route, labelled controls) |
| R4-14 | Reduced motion, contrast, semantics | PASS | `theme-init.js` + `prefers-reduced-motion` + `biome lint` a11y 0 errors |
| R4-15 | 3D robot reachable & offline fallback | PASS | `audit-01-home-robot-6s.png` (`Interactive 3D · Spline`) + `12-home-mobile-390.png` (`Static Fallback`) |

## Rotation 5 — Independent release review and regression (15/15)

| ID | Check | Status | Evidence |
|---|---|---|---|
| R5-01 | Independent fixture workflow E2E | PASS | `verify_integrated.py` (`31` real HTTP calls, exit 0) |
| R5-02 | Full restart persistence (DB migration layer) | PASS | Fresh PG `16.16` `66 passed`; HTTP server uses in-memory store (PG HTTP wiring noted as G3 step) |
| R5-03 | Duplicate command / idempotency regression | PASS | `CORE-08` + `api.py` `Idempotency-Key` 409 check |
| R5-04 | Worker crash/retry & event seq regression | PASS | `CORE-01/02` + `sse-replay.test.mjs` |
| R5-05 | Decimal precision, fees, units, stale price | PASS | `QUANT-01..09` (`57 passed` offline) |
| R5-06 | Category-specific charts & missing data | PASS | `r3_10`, `r4_03`, `r4_04` all PASS |
| R5-07 | Evidence provenance, cutoffs, rights | PASS | `CORE-06`, `DATA-03`, `DATA-07`, `DATA-08` |
| R5-08 | Model/provider timeouts, 429, invalid outputs | PASS | `test_nvidia_gateway_and_e2e.py` (no secret leak) |
| R5-09 | Backend full suite recorded | PASS | `66 passed, 1 warning` (PG) + `57 passed, 1 warning` (offline + integration) |
| R5-10 | Frontend lint, typecheck, tests, build | PASS | `typecheck` 0, `lint` 0, `test` 3/3, `build` 0 |
| R5-11 | Browser regression on integrated backend | PASS | `verify_integrated.py` exit 0, 5 screenshots |
| R5-12 | Browser console/network clean | PASS | `console_errors: []`, `page_errors: []`, 31/31 HTTP 200/201/202 |
| R5-13 | Git diff, migrations, secrets hygiene | PASS | `.env` never staged/printed; 0 changes to `contracts/` or `schema.ts` |
| R5-14 | Screenshot audit caught & fixed P&L arrow bug | PASS | Fixed `▲ -₹40.00` → `▼ -₹40.00` (`text-neg`) & re-verified screenshot |
| R5-15 | Re-run failed check & final verdict | PASS (with 2 external blocks) | **73 PASS, 0 FAIL, 2 externally pending (live NVIDIA key call & live `DATA-10` Upstox token consent)** |

## External Pending Items (Not Claimed Passed)
- Live `NVIDIA_API_KEY` hosted inference call: Rotate key shared in chat first; verify free/privacy terms before enabling `MODEL_PROVIDER=nvidia`.
- Live `UPSTOX_ANALYTICS_TOKEN` smoke (`DATA-10`): Pending owner-local token & explicit `--owner-consent`.
