# Lane Handoff — CORE (G0 Takeover)

- **Date:** 23 December 2026
- **Frozen By:** Gemini Helium in Antigravity (owner-approved takeover from Codex to finish G0)
- **Baseline Tag:** `g0-contract-v1`
- **Applied Contract Version:** `1.0.0` (OpenAPI `1.0.0`, Alembic `0001_g0`)
- **Branch:** `main` (foundation baseline commit; resolved SHA recorded in handoff message and `git rev-parse g0-contract-v1`)
- **Worktrees Created From Baseline:**
  - `lane/core` → `C:/Users/shrav/.codex/worktrees/stock-g0-core/stock-predictor`
  - `lane/data` → `C:/Users/shrav/.codex/worktrees/stock-g0-data/stock-predictor`
  - `lane/quant` → `C:/Users/shrav/.codex/worktrees/stock-g0-quant/stock-predictor`
  - `lane/web` → `C:/Users/shrav/.codex/worktrees/stock-g0-web/stock-predictor`

## Acceptance Status

| Test ID | Requirement | Status | Evidence |
|---|---|---|---|
| CORE-G01 | Blank PostgreSQL, migrations, contract schema snapshot, generated TS type consistency, and fixture smoke pass | PASS | `TEST-RESULTS.md` (11/11 pytest incl. blank PostgreSQL 16.16, Ruff pass, deterministic SHA-256 regen, frontend checks & build pass, loopback HTTP/SSE smoke pass) |

## Known Limitations (Explicitly Deferred to G1)

- `research_app.api` runs in memory with synthetic fixture data only; no live provider, paid API, or trade execution.
- Durable PostgreSQL DAG orchestration, worker leases/fencing, pause/resume/cancel commands, and budget reservations are CORE C1–C4 work.
- General portfolio accounting beyond the documented `EQ-A` golden case (`3700` / `3630` / `70`) returns HTTP 503 and is reserved for QUANT.
- `apps/web` root route is a G0 placeholder; full UI implementation proceeds in `lane/web`.
- One non-blocking `StarletteDeprecationWarning` about `httpx` with `starlette.testclient` remains in pytest/fixture generation.

## Next Step

OpenCode (`lane/data`), OMO Native (`lane/quant`), Codex (`lane/core`), and Antigravity (`lane/web`) may now begin their assigned G1 prompts against `g0-contract-v1`.
