# Integration Contract Changes (`lane/integration`)

- **OpenAPI / Domain Schema Changes:** None. `contracts/openapi.json`, `contracts/domain.schema.json`, `fixtures/`, and `apps/web/src/api/generated/schema.ts` remain **100% unchanged** from `g0-contract-v1` (`1.0.0`).
- **Database Migrations:** `0002_core_c1_c4` from `lane/core` applies cleanly on top of `0001_g0` on fresh PostgreSQL `16.16`.
- **Behavioral Integration Addition:** `create_app(seed_golden=True)` (env `SEED_GOLDEN_FIXTURE=1`) seeds the canonical golden session/run/portfolio on startup, and `GET /api/v1/portfolios/{id}/summary` now calls `research_app.portfolio.calculations.ledger.value_portfolio_ledger()` for non-golden portfolios instead of returning HTTP `503`.
