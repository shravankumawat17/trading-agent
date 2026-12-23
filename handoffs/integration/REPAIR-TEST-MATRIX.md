# Integration Repair Acceptance Matrix (15 Checks)

Corrects unsupported prior PASS claims from in-memory HTTP tests; distinguishes **offline integrated PostgreSQL + worker** (`PASS`) from **live external credentials** (`BLOCKED`).

| # | Check | Implementation / Endpoint | Executable Evidence | Status |
|---|---|---|---|---|
| 1 | Clean start (PG + API + worker + UI) | `alembic upgrade head`, `api.py`, `runtime/worker.py`, `next start` | `e2e_4process_proof.py`: `/health` → `mode: integrated_postgres, persistence: postgresql, worker_required: true` | **PASS** |
| 2 | New INR 5,000 / 30d run through browser → worker | `POST /sessions`, `POST /runs` (`202 QUEUED`), `worker.py` | Run `9394415c-dda7-459f-abae-ccb8d0f397c1`, 16 durable events (`01-repair-live-pg-run-report.png`) | **PASS** |
| 3 | Exact values & no browser financial math | `hard_filter` + `rank_candidates` + `allocate_capital` | `EQ-A`×4 + `EQ-D`×1, cash left `INR 180.00`, `EQ-B`/`EQ-C` excluded, `EQ-E` stale | **PASS** |
| 4 | Full stop/restart persistence + empty-DB isolation | PostgreSQL `rupeelens_repair_live` vs `rupeelens_repair_empty` | All 3 processes stopped & restarted; session/run/report/messages/portfolio survived; empty DB returned `0` sessions | **PASS** |
| 5 | Durable crash/recovery & fencing | `DurableQueue.reclaim_expired_leases` | `test_http_persistence_restart_worker_and_recovery`: forced lease expiry → `task.reclaimed` → 1 published report | **PASS** |
| 6 | Real Pause / Resume / Cancel + 409 stale version | `POST /runs/{id}/pause|resume|cancel` | `test_http_pause_resume_cancel_and_portfolio_restart_persistence` | **PASS** |
| 7 | Progress cursor replay & dedup | `GET /runs/{id}/events`, `/stream` (`Last-Event-ID`) | `Last-Event-ID: 2` skipped `id:1`/`id:2`, returned `id:3+`; `sse-replay.test.mjs` | **PASS** |
| 8 | Real persisted follow-up via worker (no echo) | `POST /sessions/{id}/messages` → `worker.py` `_process_pending_followups` | Browser probe replied with `provider=fake` (`02-repair-live-pg-chat.png`); failing gateway emits `status=blocked` | **PASS** |
| 9 | Portfolio persistence, golden P&L & QUANT FIFO | `PortfolioRepository` + `price_marks` + `value_portfolio_ledger` | Golden `3700/3630/70` → add `EQ-D` → `4900/4840/+60`, survived restart (`03-repair-live-pg-portfolio.png`) | **PASS** |
| 10 | DATA snapshot → QUANT → verifier lifecycle | `worker.py` `snapshot` → `screen` → `allocate` → `verify_report_draft` | `78 passed` on PostgreSQL `16.16`; `stage_artifacts` passed durably via DB | **PASS** |
| 11 | Provider errors (mocked NVIDIA) / live gate | `models/gateway.py`, `test_nvidia_gateway_and_e2e.py` | Mocked 200/401/403/429/malformed/timeout PASS with zero secret leak. **Live NVIDIA call:** | **BLOCKED (owner key rotation + terms)** |
| 12 | All asset categories & charts | `GET /api/v1/instruments`, `/assets/{id}/series` | Equities/ETFs OHLC candles, `MF-A`/`GOLD-F` NAV line only, commodity vehicle notice | **PASS** |
| 13 | Full suites, reversible migration & `check:api` | `0003_integration_repair.py`, `contracts/openapi.json` | `78 passed` PG, `alembic downgrade 0002 → upgrade head` PASS, `check:api` exit `0` on Windows | **PASS** |
| 14 | Browser quality, screenshots & console hygiene | Playwright Chromium (`1440×900`) | 51 real API calls, **0 console errors**, **0 page errors**, 3 screenshots inspected | **PASS** |
| 15 | Live market data (`DATA-10` Upstox/AMFI) | `ingestion/smoke.py` | Offline rights/mock transport PASS; **Live read-only API call:** | **BLOCKED (owner token + consent)** |

## Corrections to Prior `TEST-MATRIX.md`
- Prior `R3-03`, `R3-04`, `R3-06`, `R3-12`, `R3-13`, `R5-02` had claimed PASS against an **in-memory** HTTP server. Those behaviors are **now genuinely backed by PostgreSQL + a separate worker process** and re-verified end-to-end above.
- Prior `R1-08` (`check:api` CRLF failure) is **now fixed** (`exit 0` on Windows).
