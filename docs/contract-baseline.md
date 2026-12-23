# G0 Contract Baseline Manifest

**Baseline Tag:** `g0-contract-v1` (canonical immutable identifier; see Git tag / handoff message for resolved commit SHA)  
**Contract Version:** `1.0.0` (OpenAPI `1.0.0`, Alembic head `0001_g0`)  
**Frozen By:** Gemini Helium in Antigravity (owner-approved G0 takeover from Codex, 23 December 2026)  
**Main Repository:** `C:/projects/stock predictor` (`main` branch)  
**Integration Authority:** Codex (`lane/core`)

> [!IMPORTANT]
> G0 is a **fixture-only contract foundation**. It has no live market provider, paid inference, brokerage execution, durable worker/scheduler loop, or general financial accounting. All fixture prices, reports, and portfolio summary outputs are explicitly synthetic.

---

## 1. Environment & Toolchain Versions

| Tool | Observed Version |
|---|---|
| Git | `2.53.0.windows.1` |
| `uv` | `0.13.16 (8787597ab 2026-12-15 x86_64-pc-windows-msvc)` |
| Python (via `backend/.venv`) | `3.11.9` |
| PostgreSQL (portable local test runtime) | `16.16` |
| Node.js | `v24.13.1` |
| npm | `11.8.0` |
| Next.js | `16.3.8` (Turbopack) |
| React / React DOM | `19.3.1` |
| TypeScript | `5.9.3` |
| Biome | `2.6.11` |
| `openapi-typescript` | `7.13.0` |
| `openapi-fetch` | `0.17.0` |

PostgreSQL binary provenance and local cluster isolation are documented in [infra/POSTGRES.md](../infra/POSTGRES.md). The local runtime under `.local/` is Git-ignored and must not be committed or copied with credentials into worktrees.

---

## 2. Deterministic Artifact & Lockfile SHA-256 Digests

| Artifact | SHA-256 | Deterministic Regen |
|---|---|---|
| `contracts/openapi.json` | `eccf3e1ec3125f5ca67800384c6c8c34148bae9dfba79509f46d6b6c35a4ebf6` | Yes |
| `contracts/domain.schema.json` | `cc60c7d133b6ac6a36196fb5f76f20a5e1fbe55e7252c9a82779b499e88a5084` | Yes |
| `fixtures/api-examples.json` | `6ecdc657b25ea11e1b7b6f4f810c59640210738cba84442a567c3f4c39771c69` | Yes |
| `fixtures/dataset.json` | `3956a1ff7fe106133fbec46cb39b19cd87d6888ce2304e5cdc07862f150049d8` | Yes |
| `fixtures/events.sse` | `2291ebcb6fa6ad3de91b73028af74adcd98c06c2689f7438103e3bfefa7a3e8a` | Yes |
| `apps/web/src/api/generated/schema.ts` | `5001d15ec9bfcea2527f6b08da480e26ab977a59550ed040ff9d356bc2a8a5a5` | Yes |
| `backend/uv.lock` | `243f8e22b592acd45ee870b10739f4a615484bc10b7d0c98119ac16353494e4b` | Locked |
| `apps/web/package-lock.json` | `77e2fd50f2921af2917803322aa387b95c38652c5303b1eb7a4d9349fe0c5196` | Locked |

Never edit `contracts/*.json` or `apps/web/src/api/generated/schema.ts` manually. Regenerate via the commands in Section 6.

---

## 3. Canonical Modules & Import Paths

### Python backend (`backend/src/research_app/`)

| Module | Purpose |
|---|---|
| `research_app.contracts` | Canonical Pydantic v2 strict models (`extra="forbid"`), enums (`AssetType`, `RunStatus`, `Stage`, `TaskStatus`, `DataStatus`), `Money`/`PositiveMoney`/`Quantity` decimal aliases, `ResearchRequest`, `InstrumentIdentity`, `Rights`, `EvidenceRef`, `SourceObservation`, `ProviderQuery`, `ProviderResult`, `DatasetSnapshot`, `Candle`, `NavPoint`, `FeatureResult`, `CandidateDecision`, `QuantResult`, `AllocationPosition`, `AllocationResult`, `Claim`, `ToolRequest`, `ToolResult`, `Delegation`, `WorkerResult`, `ModelResult`, `ResearchReport`, `PortfolioEntry`, `PriceMark`, `PortfolioValuation`, `Session`, `Run`, `RunEvent`, `ErrorEnvelope`, `AssetSeries`, pagination and command models. |
| `research_app.protocols` | `DataProvider`, `FinancialDataAdapter`, `MarketDataAdapter`, `QuantService`, `QuantAnalytics`, `ModelProvider`, `ArtifactStore`, `Clock`. |
| `research_app.fixtures` | `FixtureClock`, `FIXTURE_INSTRUMENTS`, `FixtureData`, `FixtureQuant`, `FixtureModel`, `FixtureArtifactStore` (synthetic, in-memory only). |
| `research_app.api` | FastAPI fixture app factory `create_app()` and ASGI app `app` (in-memory only; loopback). |
| `research_app.db.schema_v1` | Frozen G0 SQLAlchemy Core schema (`users`, `sessions`, `research_runs`, `messages`, `run_requirements`, `run_tasks`, `task_dependencies`, `task_attempts`, `run_events`). |
| `research_app.db.schema` | Re-export of current schema. |
| `research_app.db.repository` | `FoundationRepository` (PostgreSQL-only owner-scoped session/run/event persistence). |
| `research_app.generate_contracts` | Regenerates `contracts/domain.schema.json` and `contracts/openapi.json`. |
| `research_app.generate_fixtures` | Regenerates `fixtures/api-examples.json`, `fixtures/events.sse`, and `fixtures/dataset.json`. |

### Frontend (`apps/web/`)

| Path | Purpose |
|---|---|
| `src/api/generated/schema.ts` | Generated `openapi-typescript` wire schema (CORE-owned; do not edit manually). |
| `src/api/client-wrapper/client.ts` | `createApiClient(options?)` typed `openapi-fetch` wrapper targeting `paths`. |
| `src/app/` | Next.js App Router scaffold (placeholder root page at G0; WEB implements full UI on `lane/web`). |

---

## 4. Shared HTTP & SSE API Surface (`/api/v1`)

- `GET /health`
- `POST /api/v1/sessions`, `GET /api/v1/sessions`
- `POST /api/v1/sessions/{session_id}/runs`
- `GET /api/v1/runs/{run_id}`
- `GET /api/v1/runs/{run_id}/events?after=0`
- `GET /api/v1/runs/{run_id}/stream` (SSE; supports `Last-Event-ID` header and `after` query cursor)
- `POST /api/v1/runs/{run_id}/pause`, `/resume`, `/cancel` (returns HTTP 409 in G0 fixture mode; durable commands belong to CORE C1)
- `GET /api/v1/runs/{run_id}/candidates`
- `GET /api/v1/runs/{run_id}/reports/{version}`
- `POST /api/v1/sessions/{session_id}/messages`
- `GET /api/v1/assets/{asset_id}/reports?runId=...`
- `GET /api/v1/assets/{asset_id}/series` (`candles` for equity/ETF/commodity ETF; `nav` for mutual fund/commodity fund)
- `GET /api/v1/evidence/{evidence_id}`
- `POST /api/v1/portfolios`
- `POST /api/v1/portfolios/{portfolio_id}/entries`
- `GET /api/v1/portfolios/{portfolio_id}/summary` (fixed G0 golden case returns INR 3,700 / 3,630 / 70; general calculation returns HTTP 503 reserved for QUANT)
- `GET /api/v1/portfolios/{portfolio_id}/timeline`

All mutation endpoints requiring idempotency accept `Idempotency-Key` header and return HTTP 409 on mismatched reuse. Errors use `ErrorEnvelope` (`code`, `message`, `request_id`, `retryable`, `details`).

---

## 5. Canonical Shared Synthetic Fixture

- Request: INR `5000.00`, `30` `calendar_day`, `asset_types: ["equity"]`, `as_of: 2026-12-21T10:00:00Z`.
- Equity instruments:
  - `EQ-A` (INR 900, active) → `eligible`
  - `EQ-B` (INR 6,000, active) → `excluded` (`MINIMUM_COST_EXCEEDS_BUDGET`)
  - `EQ-C` (INR 400, inactive) → `excluded` (`NOT_TRADABLE`)
  - `EQ-D` (INR 1,200, active) → `eligible`
  - `EQ-E` (INR 500, stale) → `data_limited` (`STALE_QUOTE`)
- Synthetic fixture allocation: `EQ-A` × 4 (INR 3,600 + INR 10 fee) + `EQ-D` × 1 (INR 1,200 + INR 10 fee) = INR 4,820, residual cash INR `180.00`.
- Other category fixtures included in `fixtures/dataset.json`: `ETF-A` (INR 110), `MF-A` (NAV INR 250, min INR 100), `GOLD-A` (commodity ETF INR 75), `GOLD-F` (commodity fund NAV INR 25, min INR 100).
- Portfolio golden example: buy `EQ-A` × 4 at INR 905 + INR 10 fee → cost basis INR `3,630`, market value INR `3,700`, unrealized P&L INR `70`, realized P&L INR `0`.

---

## 6. Verification Commands & Observed Results (23 December 2026)

| Command | Result |
|---|---|
| `uv sync --project backend --locked` | Passed (`Checked 32 packages`) |
| `.\infra\postgres-local.ps1 -Action TestAll -Port 55432` | Passed (`11 passed, 1 warning`, PostgreSQL 16.16 blank DB, no skips; 1 Starlette `httpx` deprecation warning) |
| `uv run --project backend ruff check backend/src backend/tests backend/migrations` | Passed (`All checks passed!`) |
| `uv run --project backend ruff format --check backend/src backend/tests backend/migrations` | Passed (`32 files already formatted`) |
| `uv run --project backend python -m research_app.generate_contracts` | Passed (SHA-256 unchanged / deterministic) |
| `uv run --project backend python -m research_app.generate_fixtures` | Passed (SHA-256 unchanged / deterministic) |
| `apps/web`: `npm run check:api` | Passed |
| `apps/web`: `npm run typecheck` | Passed |
| `apps/web`: `npm run lint` | Passed (`Checked 8 files`) |
| `apps/web`: `npm test` | Passed (`1 pass, 0 fail`) |
| `apps/web`: `npm run build` | Passed (`Next.js 16.3.8 Turbopack`, static `/` & `/_not-found`) |
| Loopback HTTP smoke (`uvicorn research_app.api:app --host 127.0.0.1 --port 8000`) | Passed (`/health`, session, run, report, SSE `Last-Event-ID: 1` returning seq 2 & 3, portfolio golden summary `3700/3630/70`) |

---

## 7. Path Ownership Map

| Area | Owner | Notes |
|---|---|---|
| Root instructions, locks, `infra/`, `contracts/`, `fixtures/`, `backend/migrations/`, `apps/web/src/api/generated/` | CORE | Other lanes submit requests in `handoffs/<lane>/CONTRACT-REQUESTS.md`. |
| `backend/src/research_app/{api,core,db,entitlements,engine,models,tools,evidence,reports}/`, `backend/src/research_app/portfolio/` (persistence/API) | CORE | Durable DAG, gateway, verifier, ledger API. |
| `backend/src/research_app/{ingestion,instruments}/` | DATA | Authorized adapters, normalization, source metadata. |
| `backend/src/research_app/{quant,screening,assets,evaluations}/`, `backend/src/research_app/portfolio/calculations/` | QUANT | Deterministic calculations, ranking, allocation, P&L kernels. |
| `apps/web/` (excluding `src/api/generated/` and lockfile), `handoffs/web/` | WEB | Next.js UI, charts, client wrapper, browser QA. |

---

## 8. Worktrees & Isolation Strategy

All four lanes branch from the same `g0-contract-v1` baseline commit:

| Lane | Branch | Worktree Path | Suggested PostgreSQL Test Port |
|---|---|---|---|
| CORE | `lane/core` | `C:/Users/shrav/.codex/worktrees/stock-g0-core/stock-predictor` | `55433` |
| DATA | `lane/data` | `C:/Users/shrav/.codex/worktrees/stock-g0-data/stock-predictor` | `55434` |
| QUANT | `lane/quant` | `C:/Users/shrav/.codex/worktrees/stock-g0-quant/stock-predictor` | `55435` |
| WEB | `lane/web` | `C:/Users/shrav/.codex/worktrees/stock-g0-web/stock-predictor` | N/A (fixture API port e.g. `8001` / web `3001`) |

Each worktree shares the read-only PostgreSQL binary directory at `C:\projects\stock predictor\.local\postgres-test-binary\runtime\bin` via `-BinaryDirectory` and maintains its own ignored `.local/` cluster and credentials.
