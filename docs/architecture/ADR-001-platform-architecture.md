# ADR-001: RupeeLens Platform Architecture & Operational Boundaries

**Date:** 24 December 2026  
**Status:** Accepted  
**Context:** Private, single-owner, local-first Indian investment research platform (`RupeeLens`), zero additional paid subscriptions, read-only market data, manual external trade recording.

## 1. Decision Summary

Keep a **two-process + PostgreSQL** architecture (`FastAPI` HTTP/SSE API + `research_app.runtime.worker` durable worker + `PostgreSQL 16` + `Next.js` web UI) with local content-addressed artifact storage. Do **not** add Redis, Kafka, Cassandra, MongoDB, or DuckDB at this stage.

Every component choice is grounded in measured local performance (`Windows 10/11, Python 3.11.9, PostgreSQL 16.16, 12-core CPU`) and single-owner operational simplicity.

## 2. Measured Baseline (24 December 2026)

- `list_sessions` (20 sessions): p50 `0.48 ms`, p95 `0.77 ms`
- `get_run`: p50 `0.48 ms`, p95 `0.70 ms`
- `list_events` (19 events): p50 `1.30 ms`, p95 `2.50 ms`
- `get_report`: p50 `0.53 ms`, p95 `0.89 ms`
- `portfolio_timeline` (20 entries): p50 `1.01 ms`, p95 `1.82 ms`
- `portfolio_summary` (FIFO valuation): p50 `1.38 ms`, p95 `2.18 ms`
- Full synthetic worker run (`SNAPSHOT -> SCREEN -> INVESTIGATE -> ALLOCATE -> VERIFY -> PUBLISH`): `78.8 ms – 97.7 ms` steady-state (`231.6 ms` cold start)
- `EXPLAIN ANALYZE`: `run_events` uses `pk_run_events` (`0.019 ms`), `portfolio_entries` uses `ix_portfolio_entries_portfolio_id` (`0.029 ms`).

## 3. Component Evaluations

### A. PostgreSQL (Authoritative Source of Truth)
- **Role:** Durable ledger for `sessions`, `research_runs`, `run_tasks`, `task_attempts`, `task_dependencies`, `budget_reservations`, `run_events`, `evidence_records`, `report_versions`, `claims`, `stage_artifacts`, `http_idempotency`, `portfolios`, `portfolio_entries`, and `price_marks`.
- **Consistency:** ACID transactions, row-level locking (`research_runs` locked before `run_tasks`), unique constraints on `(run_id, seq)` and `(scope, idempotency_key)`.
- **Backup & Recovery:** Automated `pg_dump` / `pg_restore` via `infra/backup-restore.ps1`, verified against isolated blank databases.

### B. Cache & Market-Data Serving (No Redis)
- **Evaluation:** Evaluated Redis for quote/instrument caching and SSE fan-out.
- **Decision:** Keep process-local TTL caches in `research_app.runtime.market_data` (`_CATALOG_CACHE` 300s TTL for 22,925 Upstox instruments; `_QUOTE_CACHE` 60s TTL for quotes), with PostgreSQL `price_marks` and `stage_artifacts` as durable backing.
- **Outage / Miss Behavior:** Cache miss or stale TTL falls back directly to the authorized provider (`UpstoxAdapter`) or fails closed with typed `503`/`DataStatus.UNAVAILABLE` (never silently substituting synthetic fixtures).
- **Scale Threshold to Revisit:** Add Redis only if multiple API replicas are deployed behind a load balancer or if cross-process quote/catalog sharing exceeds >10 req/s and causes Upstox rate-limit pressure.

### C. Historical & Analytical Data (No DuckDB/Parquet Yet)
- **Evaluation:** Evaluated Parquet/DuckDB vs indexed PostgreSQL + local artifact store.
- **Decision:** Current workload acquires max 20 shortlisted candidates × 365 daily bars (~7,300 rows/run) and stores raw provider JSON in `LocalArtifactStore` (`.local/upstox/artifacts`). PostgreSQL JSONB + indexed `evidence_records` handles this in `< 2 ms`.
- **Scale Threshold to Revisit:** Introduce Parquet + DuckDB only when running full-universe multi-year historical backtests (>5,000 instruments × 10 years ≈ >12M rows) where PostgreSQL JSONB/row scans exceed `500 ms`.

### D. Durable Work Orchestration (PostgreSQL `DurableQueue`)
- **Role:** `FOR UPDATE SKIP LOCKED` task claiming, fencing tokens (`lease_token`), heartbeat extension, `reclaim_expired_leases`, cycle-checked `task_dependencies`, pre-call `budget_reservations`, and atomic `publish_report`.
- **Decision:** Retain PostgreSQL queue; no Celery/RabbitMQ/Kafka. Single-query overhead is `< 1 ms`.

### E. Model Gateway & Research Services
- **Boundary:** Deterministic `quant` / `screening` / `ledger` / `verifier` modules have zero network or LLM access. `select_research_gateway` enforces `Rights` (`hosted_model`, `local_model`) before any prompt leaves the server: non-synthetic Upstox evidence is blocked from hosted NVIDIA and routed to loopback `LocalModelGateway` (Ollama) or deterministic fallback (`ModelGatewayError` -> `deterministic-fallback`).

### F. Observability & Operations
- **Correlation:** `X-Request-ID` propagated from HTTP middleware through `IntegratedService`, `DurableQueue`, `worker`, and `ProviderHTTPClient` via `contextvars`.
- **Logging:** Structured JSON logs with automatic redaction of tokens, `Bearer` headers, API keys, passwords, and `rl_access_token` cookies.
- **Health & Readiness:** `/health` (liveness + config/auth/provider mode) and `/ready` (active PostgreSQL `SELECT 1`, worker liveness check, cache stats).
