# WEB Lane Contract Requests

- **Branch:** `lane/web`
- **Baseline:** `g0-contract-v1` (`9e43a201b05dc63a892c67678582addb84ea55d3`)
- **Contract Version:** `1.0.0`

## CR-WEB-01: Normalize line endings for generated schemas via `.gitattributes`
- **Problem:** On Windows (`core.autocrlf=true`), `git worktree add` checked out `apps/web/src/api/generated/schema.ts` with CRLF (`2208` CRLF vs `0` in `main`), causing `npm run check:api` to fail in fresh worktrees even though the content is identical.
- **Proposed Change (CORE-owned):** Add `.gitattributes` enforcing `eol=lf` for `contracts/*.json`, `fixtures/*`, and `apps/web/src/api/generated/*.ts`, then re-run `npm run check:api` across worktrees.
- **Workaround used in `lane/web`:** None; `schema.ts` was left untouched per ownership rules.

## CR-WEB-02: Subagent obligations & attempt status endpoint
- **Problem:** `ResearchReport` and `Run` do not yet expose individual delegated subagent role/status/evidence records required for live subagent cards (W-03).
- **Proposed Change (CORE-owned, C2):** Add `GET /api/v1/runs/{run_id}/tasks` (or include safe subagent summaries in `Run` / `RunEvent`) returning role, scope, status, obligation count, and evidence IDs.
- **Workaround used in `lane/web`:** Renders an explicit, typed unavailable state on the run report page explaining that subagent cards belong to CORE C2.

## CR-WEB-03: General portfolio accounting & marks endpoint
- **Problem:** `GET /api/v1/portfolios/{portfolio_id}/summary` returns HTTP `503` for any portfolio other than the fixed single-entry `EQ-A` golden case.
- **Proposed Change (CORE + QUANT):** Wire general ledger/mark-to-market calculations and dated mark quality metadata when QUANT merges.
- **Workaround used in `lane/web`:** Displays backend `503` clearly via `ErrorEnvelope` without duplicating P&L math in the browser.
