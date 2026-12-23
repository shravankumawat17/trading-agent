# G0 Foundation Verification Results

Executed on 23 December 2026 from `C:\projects\stock predictor` (Windows PowerShell 5.1).

## Backend & PostgreSQL

| Command | Exit | Output Summary |
|---|---|---|
| `uv sync --project backend --locked` | 0 | `Resolved 32 packages in 0.91ms`, `Checked 32 packages in 2ms` |
| `.\infra\postgres-local.ps1 -Action TestAll -Port 55432` | 0 | PostgreSQL `16.16`, blank DB `research_g0_352bb2f6e0cd40719127f2054cf81374`, `11 passed, 1 warning in 1.69s` (no skipped tests; 1 `StarletteDeprecationWarning`) |
| `uv run --project backend ruff check backend/src backend/tests backend/migrations` | 0 | `All checks passed!` |
| `uv run --project backend ruff format --check backend/src backend/tests backend/migrations` | 0 | `32 files already formatted` |

## Contract & Fixture Determinism

| Command | Exit | Output Summary |
|---|---|---|
| `uv run --project backend python -m research_app.generate_contracts` | 0 | Regenerated `contracts/openapi.json` and `contracts/domain.schema.json`; SHA-256 unchanged |
| `uv run --project backend python -m research_app.generate_fixtures` | 0 | Regenerated `fixtures/api-examples.json`, `fixtures/dataset.json`, `fixtures/events.sse`; SHA-256 unchanged |

SHA-256 digests recorded in [docs/contract-baseline.md](../../docs/contract-baseline.md).

## Frontend (`apps/web`)

| Command | Exit | Output Summary |
|---|---|---|
| `npm run check:api` | 0 | `openapi-typescript 7.13.0` passed with no drift |
| `npm run typecheck` | 0 | `next typegen && tsc --noEmit` passed |
| `npm run lint` | 0 | `biome lint .` — `Checked 8 files in 8ms. No fixes applied.` |
| `npm test` | 0 | `1 pass, 0 fail` (`uses generated API paths with an isolated fixture transport`) |
| `npm run build` | 0 | `Next.js 16.3.8 (Turbopack)` static build succeeded (`/` and `/_not-found`) |

## Loopback HTTP & SSE Smoke

Started `uvicorn research_app.api:app --host 127.0.0.1 --port 8000`, verified, and terminated process cleanly. Stopped local PostgreSQL cluster (`.\infra\postgres-local.ps1 -Action Stop -Port 55432`).

- `GET /health` → `{"status":"ok","mode":"synthetic_fixture"}`
- `POST /api/v1/sessions` (idempotent) → `201`, session ID returned
- `POST /api/v1/sessions/{id}/runs` (INR `5000.00`, equity, 30 calendar days) → `status=COMPLETE`, `stage=PUBLISH`, `synthetic=True`
- `GET /api/v1/runs/{id}/reports/1` → `outcome=FIXTURE`, `candidates=5`, `cash_left=180.00`
- `GET /api/v1/runs/{id}/stream` with `Last-Event-ID: 1` → returned ordered SSE events `seq=2` (`screen.completed`) and `seq=3` (`report.fixture_published`)
- `POST /api/v1/portfolios` + `EQ-A` golden buy entry + `GET /summary` → `market_value_inr=3700`, `cost_basis_inr=3630`, `unrealized_pnl_inr=70`
