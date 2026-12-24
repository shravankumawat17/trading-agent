# Backend Handoff to Frontend (Contract `1.0.0`, Hardening `v1.1`)

**Date:** 24 December 2026  
**OpenAPI / Schema:** `contracts/openapi.json` (`1.0.0`), `apps/web/src/api/generated/schema.ts` (regenerated)

## 1. New & Updated Endpoints

- **`GET /ready`** (new): Readiness and observability probe. Returns HTTP `200` (`status: "ready"`) or HTTP `503` (`status: "degraded"`) with:
  - `api`: `"ok"`
  - `database`: `"ok"` or `"error: ..."`
  - `worker`: `{ required, status ("active" | "idle" | "unknown"), active_runs, running_tasks }`
  - `provider`: `{ name, upstox_status }`
  - `cache`: `{ backend: "in_process_ttl", catalog: { cached, count, ttl_seconds }, quotes: { cached_valid, total_entries, ttl_seconds } }`
  - `metrics`: `{ uptime_seconds, counters, timings_ms }`
- **`GET /health`** (existing): Continues to return liveness, `mode`, `persistence`, `model_provider`, `data_provider`, `owner_consent`, `upstox_status`, `worker_required`, `auth_mode`, `auth_configured`.
- **Correlation Header (`X-Request-ID`)**: All responses (including `401`/`404`/`409`/`422`/`503` `ErrorEnvelope`) echo `X-Request-ID`, matching `ErrorEnvelope.request_id`.
- **CORS**: Explicit `CORS_ALLOWED_ORIGINS` (defaults to `http://127.0.0.1:3001`, `http://localhost:3001`, `http://127.0.0.1:3000`, `http://localhost:3000`) with `allow_credentials=True`.

## 2. Report Coverage & Point-in-Time Market State

`ResearchReport.coverage` now includes:
- `effective_cutoff`: ISO-8601 UTC timestamp persisted before acquisition and reused on retries/restarts.
- `requested_as_of`: Original user-requested `as_of` UTC timestamp.
- `market_state`: `"open" | "pre_open" | "closed" | "weekend" | "holiday" | "data_unavailable"`.
- `market_state_reason`: `"OPEN" | "PRE_OPEN" | "CLOSED" | "WEEKEND" | "TRADING_HOLIDAY" | "EXCHANGE_DATA_UNAVAILABLE"`.
- `counts`, `investigation_tasks`, `method`, `min_history_bars`, `coverage_status`, `tie_break`, `weights`, `history_window`, `provider_usage`, `history_failures`, `instrument_coverage`, `source_inventory`.

## 3. Allocation & Portfolio Semantics

- `AllocationResult.synthetic` now reflects `snapshot.synthetic` (`false` for live Upstox runs, `true` for synthetic fixture runs).
- `GET /api/v1/portfolios/{portfolio_id}/summary` excludes entries reversed via `kind: "reversal"` (`original_entry_id` matching `EntryResult.id`) from both FIFO lot valuation and live mark requirements.

## 4. Synthetic Request / Response Example

```json
// POST /api/v1/sessions/{session_id}/runs (Idempotency-Key: run-golden-1)
{
  "capital_inr": "5000.00",
  "horizon": { "value": 30, "unit": "calendar_day" },
  "asset_types": ["equity"],
  "as_of": "2026-12-21T10:00:00Z"
}
```
- Returns `202 Accepted` (`status: "QUEUED"`, `stage: "ADMIT"`).
- Worker transitions through `SNAPSHOT -> HARD_FILTER -> FEATURE_SCREEN -> DEEP_RESEARCH -> ALLOCATE -> VERIFY -> PUBLISH`.
- `GET /api/v1/runs/{run_id}/reports/1` returns `outcome: "FIXTURE"`, `EQ-A` × 4 (`3600.00` + `10.00` fee) + `EQ-D` × 1 (`1200.00` + `10.00` fee), `cash_left_inr: "180.00"`.

## 5. Error Envelope & Recoverable Actions

All errors return `ErrorEnvelope`:
```json
{
  "code": "AUTH_REQUIRED",
  "message": "Owner access token required for private API routes",
  "request_id": "<matches X-Request-ID>",
  "retryable": false,
  "details": { "auth_mode": "token-required" }
}
```

## 6. Known Unsupported Capabilities

- Mutual fund NAV live provider (`DATA_PROVIDER=upstox` supports `equity`, `etf`, `commodity_etf` only; `mutual_fund` / `commodity_fund` fail explicitly with `422`/`WORKER_TASK_ERROR` unless using synthetic fixtures or manual import).
- Sector filtering (`request.sectors`) and 5–10y fundamentals/peers/news remain explicitly marked `unavailable` in `coverage.source_inventory`.
