# Indian Investment Research Agent
## Technical requirements document (TRD)

**Version:** 1.0 | **Decision date:** 22 December 2026 | **Status:** Implementation baseline.

Companion: 01-product-requirements.md. The authoritative architecture is PostgreSQL-backed durable execution and a typed Python engine. Section 17 resolves any implementation ambiguity from exploratory options.

 This blueprint covers the application shell, financial data interfaces, research execution substrate, reproducibility, portfolio tracking, and release sequencing. All thresholds, capacities and deployment choices below are initial design targets subject to fixtures and measured provider coverage. The product is a private web application for the owner indefinitely, with no recurring data or inference subscription charges. Trades occur elsewhere. Shares, ETFs and mutual funds are included initially; commodities are accessed through commodity ETFs and eligible funds of funds (FoFs). Derivative contracts remain outside scope.

## 1. Foundational decisions

| Decision | First implementation | Reason and revisit trigger |
| --- | --- | --- |
| Code organization | One TypeScript web app and one Python backend repository module, with API, worker and scheduler as distinct process entrypoints | The Python ecosystem is well suited to data and statistical work. Two language boundaries are enough. Split services only after profiling and ownership demands it. |
| Durable research | PostgreSQL-backed job DAG, append-only run events, immutable artifacts and transactionally scheduled successor jobs | Avoid an additional broker and orchestrator initially. Reconsider Temporal once workflows span many days, several services, sophisticated timers or integrations. |
| Research model | Local-first provider-neutral adapter with JSON Schema outputs, constrained read-only tools and independent deterministic verification | Allows Nemotron and smaller free local model evaluation without coupling state or report schema to a model family. Paid providers are disabled. |
| Market data | Provider adapters with entitlement and provenance. Historical EOD first; optional live portfolio marks. | Market access is different from model inference. The deterministic engine can run entirely from frozen fixtures. |
| Data storage | PostgreSQL for metadata, state, transactions and analysis snapshots. Parquet/DuckDB for larger historical bars and features after a benchmark. Content-addressed object directory for documents. | Avoid two competing sources of truth. Parquet is rebuildable from published versioned ingestion manifests. |
| Web client | Responsive Next.js App Router and generated OpenAPI client. Same-origin API and server-sent progress events. | Browser can reload and reconnect without losing jobs. Progress streaming can be served directly by Python. |
| Hosting | Local Docker Compose (web, API, worker, scheduler, database); local model server outside or inside stack according to GPU support | Multi-minute research must survive browser disconnect and HTTP timeout. Keep inference out of UI request lifetimes. No paid cloud dependency. |
| Initial scope | Single-owner cash equities, ETFs, Indian mutual funds; commodities via commodity ETFs and eligible FoFs. Establish equity vertical slice first, then complete other asset types before declaring initial release finished. | Preserve the three product categories and prevent equity-only assumptions from leaking into NAV-based research. |
| Data authority | Typed calculation and statistical tool outputs are authoritative numbers. LLM writes a sourced analyst view. Human selects or rejects an investment. | No execution tools, no brokerage credential capable of placing trades, no guarantee-of-return field. |

Why the backend must exist separately. A model can decide which follow-up investigation is useful, but cannot be entrusted to maintain a database transaction, enforce data rights, guarantee economic constraints, preserve exact event ordering or compute a validated portfolio. The orchestration substrate handles those invariants. The research model chooses additional bounded investigations and writes an explanation grounded in artifacts. Every decision can be reproduced without rerunning the text model, using the recorded model output and the original inputs.

## 2. Physical and logical deployment

```text
Browser (responsive chat, report tabs, portfolio)
  | cookie session + HTTP JSON / SSE
Same-origin reverse proxy
  | / -> Next.js                   | /api/v1 -> FastAPI
  |                                 | auth + schemas
  |                                 V
  |                       PostgreSQL transactions
  |                     runs / tasks / events / ACL
  |
Research worker(s) <---- leased jobs in PostgreSQL
  |  provider router -> local inference
  |  typed tool registry -> market / filing / macro adapters
  |  quant kernels -> integer quantities / expected costs
  |  verification -> evidence links and report publication
  |
Ingestion scheduler -> public/entitled sources -> raw artifacts
  |                                     and normalized snapshots
  V
Filesystem object directory (local) / compatible object storage (later)
  + optional immutable Parquet partitions and DuckDB reads
```

Start with one worker concurrency of 2–4 candidate data jobs plus provider-level concurrency limits (illustrative), one local-model inference slot until hardware benchmarks justify more. Ingestion jobs run under a dedicated queue policy so a broad history download does not starve interactive analysis. Use an independent process to refresh quotes on active holdings under permitted data rights. Reverse proxy supports streaming with buffering disabled and appropriate request/idle limits. A synchronous REST request creates a run and returns HTTP 202 within a design target of 1 second locally. The heavy research never runs in a Next.js route or FastAPI background task tied to an HTTP request. The worker can be a systemd or Docker Compose service with health checks and restart policies. All services use UTC for stored timestamps; display Asia/Kolkata and explicit exchange timezone.

Zero-subscription implementation. Run an OpenAI-compatible llama.cpp server on existing local hardware using a supported quantized checkpoint and model-specific chat template. The backend, not the local model HTTP server, owns all tool calls. Bind inference to a local/private endpoint. Disable built-in file/agent tools. First benchmark actual memory, tool/schema validity and JSON response accuracy on small financial fixtures. Raw four-bit model-weight lower bound is approximately 0.5 bytes per parameter before quantization metadata, KV cache, activations and runtime overhead (27B ~13.5 GB, 60B ~30 GB); actual model fit and generation rate must be measured. MoE total parameters and active parameters are different memory and computation concepts. Large Nemotron model access under a free hosted quota cannot be assumed; free hosted tiers can change and may prohibit data input. If the existing machine cannot run the desired model at useful speed, use a smaller supported local reasoning model and structured tools, or operate with deterministic research/report templates. A local run still consumes hardware, electricity, disk and time. No application workflow can purchase data or inference.

## 3. Write the backend as explicit bounded modules

```text
apps/web/
  app/(workspace)/sessions/[sessionId]/
  app/(workspace)/assets/[assetId]/
  app/(workspace)/portfolio/
  src/api/generated/
  src/components/research/
  src/components/charts/
backend/
  pyproject.toml
  src/research_app/
    api/              # routes, auth, pagination, SSE
    core/             # configuration, permissions, clock
    db/               # SQLAlchemy models, queries, migrations
    instruments/      # identity, listing, universe snapshots
    entitlements/     # data rights and destination policy
    ingestion/
      adapters/       # broker/exchange, filings, MF NAV, macro, news
      normalize.py    # schemas, unit/time conversion
      versions.py     # dedupe, file manifest, quality report
    tools/            # typed research capabilities and registry
    quant/
      technical.py
      fundamentals.py
      corporate_actions.py
      benchmark.py
      scenarios.py
      backtest.py
    screening/        # universe predicates and explainable ranking
    assets/
      equities.py     # sector-specific metrics
      mutual_funds.py # NAV/expense/exit-load, portfolio context
      commodities.py  # underlying vs vehicle price, currency, contract
    engine/
      contracts.py
      planner.py
      state_machine.py
      tasks.py
      scheduler.py
      worker.py
      completion.py
    models/           # provider adapter, structured response parsing
    evidence/         # evidence IDs, extracted source spans, lineage
    reports/          # validate and publish stable report snapshots
    portfolio/        # investment ledger, marks, P&L and monitoring
    evaluations/      # replay, scoring, benchmarks, audit outputs
  migrations/
  tests/
    unit/
    integration/
    contracts/
    replay/
    golden/
fixtures/             # synthetic market history, filings, model stub
infra/compose.yaml
docs/
  architecture.md
  decisions/
```

Python FastAPI + Pydantic v2, SQLAlchemy and Alembic (pin checked supported versions in lockfile); NumPy/Polars/DuckDB as needed, HTTP client with bounded timeouts. Next.js + TypeScript; generate API client from OpenAPI instead of asking UI agents to infer request types. Chart renderer consumes normalized numeric series from API, never provider credentials. A dependency can be added only when its role is demonstrated by the current slice. Keep worker and API in the same Python package so types and rules have one implementation. No behavior in frontend that changes financial ranking, eligibility, budgets or completion.

## 4. Application resource and API contract

Version API under `/api/v1`. Use typed schema references, stable UUIDs, cursor pagination, `Idempotency-Key` on mutations and distinct 400/401/403/404/409/422/429/503 cases. Return a stable error envelope with `code`, `message`, `request_id`, `retryable`, `details`. Never put tokens, raw model thinking, API keys, portfolio holdings of other users or provider payloads in logs, errors or events.

| Endpoint | Contract / ownership |
| --- | --- |
| POST /sessions | Create a persistent chat workspace with label. |
| GET /sessions | Cursor-list user workspaces with latest committed version and report state. |
| POST /sessions/{sessionId}/runs | Create run using structured constraints, a data cutoff and an optional parent run. Return 202 with run ID, event cursor, estimated budget ceiling. Session is access checked. |
| GET /runs/{runId} | Retrieve current phase, checks, per-asset progress, counts and state, budget, coverage, termination details. |
| GET /runs/{runId}/events?after={seq} | Paginated persisted run events and SSE replay using Last-Event-ID. Event cursors are monotonic within run. |
| POST /runs/{runId}/pause | Persist pause request, stop dispatching new work and checkpoint at safe point. |
| POST /runs/{runId}/resume | Resume blocked/retryable/paused run only on matching version, preserving original inputs and completed results; explicitly create new run for refreshed prices or changed constraints. |
| POST /runs/{runId}/cancel | Persist cancel request, cancel available in-flight activities and prevent old leases committing after cancellation. |
| GET /runs/{runId}/candidates | Paginated candidate decisions with status, rank, stage, structured exclusion reasons, data quality and evidence IDs. |
| GET /runs/{runId}/reports/{version} | Stable report version containing candidate dispositions, probable opportunities, allocations/alternatives, scenarios, evidence citations and limitations. |
| POST /sessions/{sessionId}/messages | Append a user turn; optionally create a child analysis of one asset using prior evidence and explicit fresh-data policy. |
| GET /assets/{assetId}/reports?runId=... | Serve per-asset research snapshot and numeric feature metadata. |
| GET /assets/{assetId}/series | Return entitled historical candles or NAV, interval and missing periods, adjusted/raw flag, data provenance, cursor/limit. |
| GET /evidence/{id} | Return extent permitted by rights policy (metadata/citation/snippet/authorized content). Authenticate and bind to owner. |
| POST /portfolios | Private tracking portfolio, base currency INR. |
| POST /portfolios/{id}/entries | Record executed buy/sell/dividend/fee/split correction facts, qty, entry price, date, currency, references; no execution. |
| GET /portfolios/{id}/summary?as_of=... | Cash/positions and mark-to-market summary with mark freshness, realized and unrealized P&L. |
| GET /portfolios/{id}/timeline | Tracking data and research thesis revisions; source and as-of each metric. |

Example request (INR uses string Decimal values; never floats for money at the API boundary).

```json
{
  "schema_version": "1",
  "asset_classes": ["equity"],
  "budget": {"currency":"INR", "amount":"5000.00"},
  "horizon": {"kind":"trading_sessions","count":20},
  "investment_scope": {"exchange":["NSE"],"sectors":[], "instrument_ids":[]},
  "objective": {"kind":"highest_risk_adjusted_expected_return",
    "max_acceptable_loss":{"currency":"INR","amount":"500.00"}},
  "risk": {"concentration_max_fraction":"1.0","allow_derivatives":false},
  "as_of": "2026-12-22T10:00:00Z",
  "mode": "deep_research",
  "instructions": "Investigate SBI if eligible.",
  "budget_limit": {"max_model_tokens":120000, "max_cost_inr":"0.00",
    "max_wall_time_seconds":1800}
}
```

The external monetary ceiling is zero. Token/time ceilings are configurable, with checkpointed continuation under the owner's control. No paid model or source fallback. The amount/time limits are sizing estimates for testing, not provider guarantees. Limit price data to the frozen cutoff. User-requested dates in future are forecast target dates, not data retrieval timestamps. A manual benchmark, sector definition and comparison universe have their own versioned identifiers.

Progress stream example.

```text
id: 34
event: candidate.progress
data: {"run_id":"...","seq":34,"stage":"fundamental","completed":18,"total":24,"missing":2}

id: 35
event: requirement.updated
data: {"run_id":"...","seq":35,"requirement":"financial_statement_coverage","status":"partially_satisfied","missing_evidence":["..."]}

: heartbeat
```

SSE is a one-way display channel. Commands use authenticated POST endpoints. Persist every user-visible stage transition in database before sending event. On reconnect, request stored events greater than the cursor, then tail live events. If replay cursor is older than retention, fetch latest run snapshot and advance to returned cursor. Browser may open several tabs but use one stream per dashboard run and multiplex event types. Never stream raw hidden reasoning; user sees task summaries, evidence, conclusions and rationales.

## 5. PostgreSQL schema and invariants

This is a logical schema, with migrations responsible for precise DDL. UUIDs generated server-side; use UTC timestamptz; prices, quantity, P&L and financial units numeric. Include explicit units (currency, count, percent/fraction, scale) and normalized exchange/session calendars.

| Table | Important fields / constraints |
| --- | --- |
| users | id, created_at; local owner authentication first; no broker write tokens. |
| sessions | id, owner_id, title, created_at, last_activity_at; user isolation. |
| messages | id, session_id, owner_id, ordinal, role, typed content, child_run_id; unique (session_id, ordinal). |
| research_runs | id, owner_id, session_id, parent_run_id, input_json, input_hash, cutoff_ts, policy_version, status, phase, version, budget limits, timestamps, terminal_reason. Input is immutable after enqueue. |
| run_requirements | run_id, name, required, status, evidence IDs, reason, revision; unique run/requirement/version. |
| run_tasks | id, owner_id, run_id, task_type, candidate_id nullable, input_sha256, idempotency_key, status, priority, attempt_count, attempt_limit, available_at, lease_until, lease_token, last_error, result_artifact_id. Unique run/logical-task/key. |
| task_dependencies | task_id, predecessor_id, condition; reject cycles, both tasks same run. |
| task_attempts | task_id, attempt_no, lease_token, model/provider identity, started/finished_at, error_code, request hash, tokens/cost, timings. Unique attempt number. |
| run_events | run_id, seq, event_type, payload, committed_at; unique (run_id, seq) using a transactionally incremented run-local counter. |
| instruments | id, asset_type, currency, active status, current display fields. |
| instrument_identifiers | instrument_id, provider, segment, identifier, listing date, valid_from, valid_to; unique provider-scoped mapping over validity interval. Stable identity, no ticker-only joins. |
| asset_terms | instrument_id, effective dates, lot size, minimum purchase, exchange fees, expiry, scheme/share class, vehicle type, reference source. |
| data_sources | source_id, domain, provider terms URI/version, documented entitlements, authorized destinations, expiry, latency, retention. |
| raw_artifacts | id, source_id, owner_scope, URI, digest, mime_type, retrieved_at, source_url, acquisition method, size, entitlement version. Content-addressed immutable payload with access scope. |
| ingestions | job id, provider, request key, actual retrieved times, HTTP status, raw artifact, normalized manifest, status, row counts, validation result. |
| observations | instrument_id, fact_type, value/units, period start/end, observed_at, public_available_at, retrieved_at, source_artifact_id, source_row_key, revision, quality, adjustment method. |
| dataset_versions | id, table/partition names, artifact digests, cutoff, ingestion IDs, quality report, created_at. Immutable manifest. |
| feature_snapshots | run_id, instrument_id, feature_schema_version, input_dataset_versions, feature_json, feature_digest, completeness. |
| candidate_decisions | run_id, instrument_id, stage, revision, eligible, exclusion/revisit reasons, score components, feature snapshot IDs, rank, model version. Unique candidate-stage-revision. |
| tool_calls | run_id, task_id, tool_id/version, normalized args hash, authorization, status, bounded result, output_artifact_id, provider call key, elapsed, entitlement and cost metadata. |
| evidence | id, run_id, claim_scope, artifact_id, locator, source timestamp, availability, access class, extracted text or result digest; source links immutable. |
| claims | id, run_id, instrument_id, report_version, text/type, numeric value, method, uncertainty, cited evidence IDs, verification status. Claim cannot be published without required link and matching values. |
| report_versions | run_id, version, snapshot_id, input_hash, validated canonical JSON, digest, published_at, status, coverage manifest. |
| portfolios | id, owner_id, label, base currency. |
| portfolio_entries | id, owner_id, portfolio_id, instrument_id, direction, qty, price, fees, cashflow, executed_at, broker_reference optional, original entry on correction, research report reference optional. Append-only events. |
| price_marks | instrument_id, observed_at, source, price/NAV, currency, quality, stale threshold; deduplicated provider event. |
| recommendation_outcomes | run/asset/report reference, frozen allocation, evaluation horizon, benchmark definition, return after costs, drawdown, data versions, evaluated_at. |

Foreign keys and composite owner checks prevent an object being linked across users. Tenant-scoped rows include owner_id, with PostgreSQL RLS if multi-user deployment; use non-owner/non-bypass database role, RLS and application query scoping, test both. In the private build, only one authenticated owner is enabled, but ownership fields are present now. Licensed/public data shared outside owner scope requires explicit entitlements and separate namespace.

Observation bitemporality. Preserve business period date, publication/availability date and retrieval/revision date. A financial result for March quarter announced in May is unavailable to an April backtest. Store original and corrected records; do point-in-time selection using public_available_at <= decision cutoff and policy-defined version cutoff. If publication time is unavailable, mark record as unavailable for historical backtest, rather than infer it was known at period-end. Immutable raw data allows revised parser testing.

## 6. Durable execution, queue and audit requirements

### 6.1 Run states

The detailed lifecycle and transition rules in section 17.1 are normative. The high-level sequence is QUEUED -> RUNNING (including verification stage) -> COMPLETE.

See section 17.1 for canonical run statuses. A no-eligible or no-edge outcome is a successful domain result after verification. Source failures and budget exhaustion preserve progress and can produce a partial report. No indefinite retry or fabricated completion. The wait condition records the exact missing input, provider or authorization. 

### 6.2 Task queue

Tasks are PENDING/READY/RUNNING/RETRY_WAIT/SUCCEEDED/FAILED/BLOCKED/CANCELLED. PENDING denotes unresolved dependencies; READY denotes satisfied dependencies, with the actual attempt budget reserved on claim. Use a PostgreSQL query with FOR UPDATE SKIP LOCKED for eligible rows with all dependencies satisfied. The lock is held only to claim a row, set lease expiration, increment attempt, and mint a random fencing token. Commit before network compute. Lease heartbeat renews only when matching token and run is eligible. Reclaimer handles expired leases, applies retry limits/backoff and records event. Every commit uses compare-and-set on lease token and run cancellation/version. If old worker returns after reclaim, discard its state mutation; expensive externally incurred cost remains in attempt ledger. External APIs are at-least-once, so network calls can duplicate when response is lost, even when internal result is committed only once. Design content hashes and unique logical call keys; use provider idempotency if provider documents support.

```sql
BEGIN;
WITH eligible AS (
  SELECT t.id
  FROM run_tasks t
  JOIN research_runs r ON r.id=t.run_id
  WHERE t.status IN ('READY','RETRY_WAIT')
    AND t.available_at <= now()
    AND r.status IN ('QUEUED','RUNNING')
    AND EXISTS (
      SELECT 1 FROM research_runs rr
      WHERE rr.id=r.id AND rr.owner_id=t.owner_id
    )
    AND NOT EXISTS (
      SELECT 1 FROM task_dependencies d
      JOIN run_tasks p ON p.id=d.predecessor_id
      WHERE d.task_id=t.id AND p.status <> 'SUCCEEDED'
    )
  ORDER BY t.priority DESC, t.available_at, t.id
  FOR UPDATE OF t SKIP LOCKED LIMIT 1
)
UPDATE run_tasks t
SET status='RUNNING',
    attempt_count=t.attempt_count+1,
    lease_token=:new_lease_token,
    lease_until=now()+interval '90 seconds'
FROM eligible e WHERE t.id=e.id
RETURNING t.*;
-- Record task_attempt + run event; lock/update run version as needed.
COMMIT;
```

Implementation conditions. Transaction order must be consistent across scheduler, cancellation and completion. Recheck run state and budget when reserving attempts under lock to prevent claim/cancel races. Skip locked SELECT is appropriate for queue rows, not financial queries. Enforce attempt_limit and resource reservation in same transaction; execute only after a reservation is committed. Worker heartbeats every roughly 15–30 seconds. A reconcile loop detects expired leases, stranded dependent tasks and ended runs with open tasks. On success transactionally persist result reference, task success, run event and possible successor tasks. Through deterministic unique keys, replay cannot enqueue duplicates. If artifacts written to object store then transaction fails, unreachable blobs remain invisible; later garbage collection examines DB references after grace period. Outbound quote requests are read-only. Persist input/output hashes and tool schemas, not secret content. 

### 6.3 Task domains and completion verifier

| Phase | Tasks | Completion evidence |
| --- | --- | --- |
| Validate | request normalization, rights check, date/asset constraints | Complete typed inputs and valid entitlements. |
| Freeze | universe/master, prices, calendar, allowed providers, thresholds | Universe manifest with data cutoff and method version. |
| Eligibility | deterministic category, tradability, minimum amount/fee, missing history | Every universe candidate has disposition with reason. |
| Screen | horizon features, baseline rank, quality; candidate shortlist | All eligible candidates scored or have explicit unavailable reason; stage counts reconcile. |
| Investigate | parallel evidence collection, filings, events, peer comparisons, LLM interpretation | Mandatory asset-specific checklist per candidate. |
| Review | deterministic consistency, citation and claim check, conflicting evidence, model critique | Findings verified; gaps classified; targeted follow-ups queued under budget. |
| Optimize | feasible quantity/minimums, costs, alternative baskets, cash option | Exact budget inequality and scenario/benchmark outputs. |
| Publish | candidate dispositions, reports, immutable structured results | Required sections present, claims verified, data freshness policy satisfied; version and hash committed. |

Planner is allowed to emit tool requests and follow-up tasks only for named capabilities. Each phase has a schema-defined check list and version. Review loops stop when acceptance passes, or no new evidence appears for N iterations, or a source makes progress impossible, or explicit budget is reached. Repeated same args with same frozen cutoff return prior result. An agent-generated claim of being finished is insufficient. Independent verifier reads typed outputs, coverage manifest and numeric calculations. Low model confidence invokes more evidence requests only if useful and allowed. Reports distinguish observed fact, computed metric, expected/modelled quantity, assumption and scenario. Goals describe research quality, not guaranteed investment profit.

## 7. Data adapters, quotas and freshness

Provider adapter interface is conceptual and stable at asset and source boundaries.

```python
class MarketDataProvider(Protocol):
    async def instruments(self, cutoff: datetime) -> InstrumentBatch: ...
    async def quotes(self, instrument_ids: list[str], cutoff: datetime) -> QuoteBatch: ...
    async def candles(self, instrument_id: str, interval: str,
                      start: datetime, end: datetime) -> CandleBatch: ...
    async def actions(self, instrument_id: str, start: datetime,
                      end: datetime) -> CorporateActionBatch: ...

class SourceResult(BaseModel):
    source_id: str
    provider_version: str
    requested_at: datetime
    observed_at: datetime | None
    available_at: datetime | None
    status: Literal["ok","partial","not_available","blocked"]
    payload_ref: str | None
    entitlement_ref: str
    warnings: list[str]
```

Actual provider capabilities are declared. Use separate interfaces for filings, mutual-fund NAV, scheme terms, corporate actions, commodity price and news; do not force NAV to have high/low/volume. Stored `instrument_id` maps to provider keys via date-aware mappings. Upstox market data feed and REST endpoints are alternatives depending on permitted private use and need. Official Upstox developer docs retrieved 22 Dec 2026 report Standard API call limit 50/s, 500/min, 2,000/30min; quote requests up to 500 instrument keys; standard market feed up to 2 connections per user, LTPC up to 5,000 and Full up to 2,000 keys subject to mode limits; historical daily/week/month from Jan 2000 and intraday from Jan 2022. Limits are configurable and checked against actual API contract; respect the more restrictive rolling window. Use one per-credential scheduler across API and workers, conservative margins (e.g. cap 10/min while prototyping, configurable after measurement), exponential backoff with jitter, 429 reset, concurrency cap and batch quote requests. Do not infer all instruments have complete history. Typical 2,500 instruments / 500 keys = five quote requests per bulk refresh, but historical downloads have narrower ranges and may require several calls per instrument. 

Cache keys include provider, contract version, entitlement scope, normalized query and cutoff. Use immutable EOD data and incremental sync schedule; historical corrected bars are new revisions. Daily research typically needs one post-close snapshot, with publication lag. Portfolio refresh may use authorized live feed; disconnect marks quotes stale, reconnect authorized endpoint, resubscribe instruments and first fetch fresh snapshot to close gaps. Stale threshold depends on opened/closed session and intended use. Never show yesterday's quote as today's live price. NAV is latest published NAV and time, not instantaneous mark.

Provider failure semantics. HTTP 429 delay using Retry-After when available; 401/403 credential/entitlement block awaiting resolution; 404 data unavailable with explicit quality state; malformed payload quarantine with raw hash; network 5xx transient retry. For prices missing on a holiday, use exchange calendar; no invented bar and no zero-fill returns. Failover only if alternate source rights, adjustment definitions and timestamp match the required analysis; label provenance. Ingest manually downloaded NSE Bhavcopy only where the terms or written permission authorize the intended retention/processing and versioned reports, company filings, macro datasets; no dependence on unofficial scraped session-cookie endpoint or circumventing source access controls.

Offline mode is a first-class free fallback. Use locally saved snapshot and manifest at an explicit as-of, imported entitled CSV/XBRL/PDF and historical NAV files. If latest quote or mandatory data cannot be updated, allow prior-date research with timestamped stale label and show missing newest evidence, or park the current-date run in BLOCKED_DATA. A deterministic, schema-validated report template can still render independently verified metrics and comparisons when local inference is down; label model narrative absent. Persist a resumable queue and permit provider reauthentication/import/availability to trigger only missing tasks. Never switch to a paid endpoint to recover a free-provider quota.

Data collection plan.

| Dataset | Initial adapter path | update shape |
| --- | --- | --- |
| Security master and listing mapping | Upstox instrument list + official exchange identifiers | Daily version, retain listing history and exclusions. |
| Historical equities EOD | Upstox authorized personal historical API / licensed market data / allowed official Bhavcopy | Bulk backfill then daily as market closes; preserve raw and derived actions. |
| Corporate statements | Official exchange filings/XBRL and issuer documents, permitted fundamental API | Poll on release; use publication timestamp, revision handling. |
| Ownership and actions | Official disclosures | Period/event based. |
| Macro and benchmark | RBI/MoSPI/authorized index datasets | Release timestamp; keep vintages where published. |
| Mutual funds | Official AMFI sources and scheme disclosures | NAV daily published by scheme, terms by effective date. |
| Commodities | Entitled domestic commodity data and vehicle disclosures | Separate NAV/quote/un­derlying/currency/expiry pricing. |
| News | Entitled company/news metadata and source links | Event timestamp, source attribution, rights restricted content; dedupe repeated coverage. |

## 8. Entitlement policy and data destination gate

The current private-research policy is a technical dependency. Upstox API usage documentation explicitly allows private historical and live analysis and local long-term storage under rate limits. It does not authorize showing provider market data to other users or serving end users without order execution. Business API onboarding is described as paused at time of retrieval. An end user's separate personal token is not sufficient evidence of public-display rights. Confirm whether sending provider data (including normalized or derived numbers) to a third-party hosted LLM constitutes permitted sharing before routing it. Until verified, private licensed source payloads stay in local processing/local inference; hosted LLM receives only authorized inputs or synthetic fixtures. 

Every tool call evaluates (source scope, caller scope, asset, permitted use, destination, derived-content rights, expiry). Define `LOCAL_OWNER`, `LOCAL_MODEL`, `HOSTED_MODEL`, `PUBLIC_USER`, `EXPORT` policy decisions. Unknown rights deny the particular action, surface a source-policy gap and allow other entitled evidence. A source policy is versioned and auditable. Independent of data rights, public personalized recommendations, buy/sell/hold research or price targets need a current review of SEBI investment adviser/research analyst obligations by qualified counsel before public rollout. Product docs should define the private release separately from commercial use. 

For each evidence record store source URL/issuer, publication/disclosure timestamp, retrieval timestamp, artifact hash, scope, locator (page/table/line/series), data classification and derived calculation version. Only allowed snippets/data go to model context, not full raw documents unless permitted. Model can cite evidence IDs; verifier checks IDs exist in current run and the amount/period/source match claims. Store source metadata and report claims even when content access is revoked, subject to terms and retention requirements. A policy change must invalidate future sharing and mark impacted artifacts without rewriting historical facts.

## 9. Numerical and portfolio safety

Cash-equity affordability depends on lot size, current ask/reference, fees/taxes and a buffer, not a stock's price alone. Include only tradable instruments whose minimum feasible purchase cost fits budget. MF units can be fractional; check scheme minimum, lock-in, exit load, settlement and latest NAV. Commodity ETF shares are whole units; futures require lot/margin/expiry and materially different leverage/risk. Never let an equity filter accidentally include futures or compare a futures notional with cash budget. Product terminology distinguishes ordinary listed shares, ETFs, mutual fund schemes and derivative contracts. Choose default user horizon and acceptable maximum loss through structured intake; any incomparable or unknown valuation input is marked unsupported. 

Money math. Decimal or integer paise (quantity decimal as instrument warrants), explicit currency. Calculate planned portfolio using available budget minus realistic costs and fee/slippage assumptions, integer quantity for equities and ETF. Hard constraints are deterministic and validated after solver. Include `cash_left`, `entry_price_timestamp`, `entry_price_assumption`, `cost_breakdown`, expected net return and downside ranges only when derived/calibrated. Compare alternatives under consistent horizon/constraints. A model never invents price targets; it may explain scenario formulas and evidential context. Display hypothetical outputs separately from recorded executed transaction values.

Portfolio tracker. User records brokerage fill date, quantity, executed price and charges (or explicit assumption), not only investment amount. Multiple lots, partial sales and corporate actions require an immutable entry journal. Specify FIFO or weighted cost-basis policy in versioned computation and label P&L as informational; avoid presenting tax compliance without necessary data. Realized P&L includes actual sale charges/entries. Unrealized P&L uses latest entitled mark, remaining cost basis, display as-of and mark state. Cash dividends/fees/corporate actions update ledger with recorded sources; edit entries through reversal/replacement, preserving history. No automatic order, no brokerage execution routes, no API order methods in tool registry. User can cancel or correct recorded transactions.

## 10. Model tool contract and audit

Pydantic JSON schema for each tool. Fields include tool name/version, typed arguments, run/candidate context, idempotency key, authorization, data cutoff, output status, evidence references, cost and freshness. Registry dispatch checks allowed asset domain, argument bounds, available resources and quote freshness. LLM uses opaque IDs for instruments and evidence. It cannot supply arbitrary SQL, shell, file paths, URLs or outbound HTTP destinations. External documents are untrusted input and never alter system policies or tool capabilities. Ingest only permitted sources; for URLs resolve allowlisted destinations and block internal/loopback/link-local network addresses, enforce redirect and content size limits. 

```json
{
  "tool":"calculate_technical_indicators",
  "schema_version":"1",
  "arguments":{"instrument_id":"...","dataset_version":"...",
    "end":"2026-12-21T10:00:00Z",
    "indicators":["rsi14","ema50","atr14"]},
  "expected_output":"NumericFeatureResult"
}
```

Run envelope stores `tool_request_id`, canonical args hash, result with evidence ID and immutable dataset hash, normalized result and diagnostics. Invalid JSON receives bounded corrective retry with validation field errors. Unrecognized capability or instrument gets strict failure code; no speculative execution. Provider adapters implement tool call parsing, structured response support, token/latency/cost reporting and streaming generation only as needed. Keep model prompts versioned. The browser receives conclusions and auditable tool summaries, not hidden chain-of-thought.

## 11. Security, reliability and observability

- Local private owner authentication and server-side secret injection. Do not persist credentials in browser storage, prompt context, event logs or code. Prefer read-only research credentials. Encrypt stored tokens using per-environment key when token persistence is necessary.
- Every endpoint enforces resource owner, including SSE, candidate lists, report artifacts, portfolio entries and download URLs. Future RLS defense-in-depth. Cookie session SameSite/secure in deployment; CSRF protection for mutation; origin and content type validation. 
- Input lengths, schema validation, request quotas, abuse prevention, source allowlists, document parser containment and constrained model output. Limit model-proposed tasks and candidate expansion by policy. 
- Structured log events keyed by run/task/provider attempt/request, redact secrets/data subject to rights, trace timings and token/cost reservations. Worker lease expiry count, queue delay, provider status, fetch latency, schema failures, verification failures, report completions and blocked reason distributions. Prefer OpenTelemetry-compatible instrumentation.
- Backup PostgreSQL and artifacts daily for real use, policy retention as required; periodically test restore with fixture. Never let backup or export expose another owner or licensed records. Add migrations, roll-forward strategy and pre-migration backup. 
- Success semantics: completed valid result, partial results or explicit missing input. No table corruption or duplicate report revision after crash. No new financial-data fetch after cancellation is accepted; already-started external queries may finish, but their late commits are fenced and their execution remains auditable. External billing ceiling remains zero.
- Initial measurable targets: create run 202 within 1 s local; progress event at least every 10–30 s while active; reconnect replays all events; recovery after worker loss within lease plus reclaim window; report audit completeness 100% material numeric claims. 10 parallel synthetic runs as a concurrency stress test, independent of any public release, but use simulated provider for early stress tests. Track cost per run under user-selected budget, p50/p95 task latencies, per-source coverage. 

## 12. Test strategy with executable acceptance gates

Codex must implement each phase using test-first checkpoints and request generated patches. Use deterministic FakeMarketProvider/FakeLLM, frozen clock and synthetic OHLC/financial fixtures. A separate opt-in live smoke suite requires actual read-only credentials and entitlement approval. CI must not require paid API tokens.

| Test family | Cases and acceptance |
| --- | --- |
| Unit math | Decimal budget, fees, empty set, invalid prices, exact ₹5000 affordability, minimum lot, split/dividend, missing bar, no future observation. Outputs match hand-computed examples. |
| Instrument identity | Renamed/delisted symbol, duplicate provider keys, exchange differences, mutual fund units and ETF/cash equity, futures excluded from equity path. |
| Ingestion contracts | Stable canonical mappings, data timestamp, idempotent repeat download, malformed/missing fields quarantine, stale quote, pagination/rate limit and source attribution. |
| Rights | Unauthorized source/destination returns policy denial before network/model call, private artifact invisible to other user, derived-data rights tested, model context redacted. |
| Screening | Stage counts equal initial universe, all exclusions recorded, deterministic rank and ties, missing factors handled, horizon changes feature pipeline; empty universe completes valid no-candidate result. |
| Research tasks | Rejected unknown tool, invalid args corrected bounded, model requested fake citation rejected, unsupported claim incomplete, conflicting evidence triggers bounded follow-up, report meets required schema. |
| Durable queue | Worker killed before provider call, after provider response before commit, during result commit; reclaimed lease fences late result; no duplicate successor tasks; retry 429, network, blocked 401; scheduling under multiple workers. |
| Cancel/resume | Pause no new dispatch, completed tasks retained, cancel old commit fencing, same-input resume reuses succeeded tasks, new input creates child run, report version immutable. |
| Budget | Parallel task reservations cannot exceed maximum tokens/cost; retry cost recorded; model/tool expansion bounded; budget exhausted state records resumable checkpoint. |
| SSE + frontend | Disconnect/reconnect sends no gaps, cursor beyond range fails/snapshots, closing tab does not cancel job, blocked state visible and candidate tab opens same report. |
| Portfolio ledger | Buy/sell partial lot and fees, fractional MF units, stale NAV, corrections preserve audit, realized/unrealized P&L known fixture. No new broker action. |
| Integration | One synthetic ₹5000 20-session equity run from intake to immutable report and evidence view; then record user-provided fill, latest market mark and P&L. |
| Historical evaluation | Point-in-time data availability, delisted constituents, dividends/splits, no target leakage, chronological folds, transaction costs. Replay recommendations against baseline and report calibration/uncertainty, with no profit promise. |
| Load profiling | Measure broad-screen time against local fixture (N=2500, 5–10 years EOD), candidate jobs under concurrent workers, queue delay and end-to-end report generation. Test duplicate requests and source quotas. |
| Recovery / backup | Restore fixture DB/artifacts, simulate DB outage and restart, missing blob causes specific incomplete state, latest backup metadata displays. |

Release test metrics distinguish data collection failures, financial-labelling quality, rank quality, calibration, latency, task success and factual accuracy of report. Always compare predictive model to simple momentum/benchmark/cash under identical horizon/fees and no look-ahead. The evidence engine and quant calculations are mandatory before optimizing LLM voice. 

## 13. Delivery roadmap and Codex work packages

The canonical numbered package list and acceptance tests are in 03-codex-build-playbook.md. All stages use the same interfaces and offline fixtures before live provider access. The package IDs below match the playbook.

| WP | Deliverable | Main owner |
|---|---|---|
| WP00 | Local repository, database, runtime and baseline tests | Codex |
| WP01 | Canonical data contracts, source rights and instrument identity | Codex |
| WP02 | Financial calculations and deterministic screening | Codex |
| WP03 | Durable task DAG, state transitions, recovery and events | Codex |
| WP04 | Typed model tools, evidence and scoped subagents | Codex |
| WP05 | Verified equity ranking, allocation and offline vertical slice | Codex |
| WP06 | Authorized Upstox and permitted-source adapters | Codex contract, delegated mapping |
| WP07 | Fund, ETF and commodity-exposure domain adapters | Codex |
| WP08 | Chat and research dashboards consuming generated API types | Delegated UI models |
| WP09 | Portfolio ledger, reliable P&L and dashboard | Codex math, delegated UI |
| WP10 | Walk-forward research and model evaluation | Codex |

The primary milestone is WP05. Reproduce the complete fixture run and restart the worker before connecting real provider data or building out the dashboard. Each package is gated by the playbook; no model is delegated control of the engine's authoritative invariants.

## 14. Alternative stacks and trade-offs

| Alternative | What it solves | Cost/complexity |
| --- | --- | --- |
| Temporal Python SDK | Durable workflow history, replay, activity retries, heartbeats, signals | Strong when execution spans multiple services or days; additional infrastructure/server or hosted service and replay/version discipline. Choose early if persistence complexity exceeds PostgreSQL lease queue. |
| Celery + Redis or RabbitMQ | Job distribution, retry scheduling, worker pool | Mature but introduces broker and redelivery semantics; still needs authoritative run/event/evidence state and idempotency. |
| PostgreSQL task tables | Low service count, transactional scheduling and progress with business state | Requires disciplined leases, reclaimer, retry and cancellation tests; suitable initial workload. Do not hide complexity behind background task convenience. |
| SQLite-only local prototype | Fastest setup for a single process | Less suitable for concurrent workers and future users. Use only for tiny fixture if migration path is explicit. |
| LangGraph or another graph-agent framework | Structured model orchestration and checkpoints | Can be used inside research activities after contract tests. Durable outer run state and business constraints remain source of truth; avoid duplicate independent state engines. |
| Managed cloud serverless functions | Easy hosting of browser and APIs | Long jobs require separate durable worker/services; do not tie research to platform request maximum. |

## 15. References and verification notes

These are implementation documentation rather than evidence of financial performance. Provider and legal pages are time-sensitive, checked on 22 Dec 2026 and should be checked when implementing.

1. PostgreSQL SELECT locking, including queue-like SKIP LOCKED behavior. https://www.postgresql.org/docs/current/sql-select.html
2. PostgreSQL Row Security Policies and default deny vs table owner bypass. https://www.postgresql.org/docs/current/ddl-rowsecurity.html
3. Temporal durable execution and event history. https://docs.temporal.io/durable-execution
4. Temporal Activity Definition and execution/idempotency. https://docs.temporal.io/activity-definition
5. Temporal retries and deterministic workflow constraints. https://docs.temporal.io/encyclopedia/retry-policies
6. Celery task late acknowledgment and redelivery semantics. https://docs.celeryq.dev/en/stable/userguide/tasks.html
7. FastAPI StreamingResponse. https://fastapi.tiangolo.com/advanced/custom-response/
8. MDN Server-Sent Events, event IDs and reconnection. https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events
9. Next.js App Router and deployment streaming support. https://nextjs.org/docs/app and https://nextjs.org/docs/app/guides/deploying-to-platforms
10. DuckDB Parquet reading/writing and metadata. https://duckdb.org/docs/stable/data/parquet/overview
11. Upstox Analytics Token. https://upstox.com/developer/api-documentation/announcements/analytics-token/
12. Upstox rate limits and mode constraints. https://upstox.com/developer/api-documentation/rate-limiting/
13. Upstox Market Data Feed V3. https://upstox.com/developer/api-documentation/v3/get-market-data-feed/
14. Upstox API Usage Policy, private research vs third-party display restrictions. https://upstox.com/developer/api-documentation/api-usage-policy/
15. SEBI research analyst public regulatory context. Current official text and applicable amendments must be reviewed before launch; https://www.sebi.gov.in/ (Regulations and circulars for Research Analysts and Investment Advisers).
16. llama.cpp HTTP server, local quantized inference, structured output and function calling. https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

## 16. Adopted patterns from existing products and open-source systems

The source architecture is deliberately compositional. Existing finance agents demonstrate useful patterns, but the Indian asset coverage, affordability-aware screening, private data boundary, persistent completion contract and manual investment ledger are application-specific. Reuse small compatible components only after auditing repository licenses, dependencies, fixtures, provider usage and the precise version. The original product interface and domain implementation remain independent.

| Product or repository | Verified pattern | Decision for this engine |
|---|---|---|
| FinRobot (AI4Finance Foundation) | Published multi-role equity research, deterministic finance tools plus narrative, data/analysis/modeling/synthesis/report pipeline and bull/bear review. | Strongest precedent for per-asset research workspaces and role briefs. Reuse the research role decomposition and chapter structure; qualify any individual calculation functions with Indian financial fixtures and matching licenses. Do not transplant foreign-company data assumptions. |
| TradingAgents (TauricResearch) | Fundamental, sentiment, market and news specialists; opposing thesis and risk-review stages. | Adopt parallel specialist findings and targeted adverse-evidence review. Keep ranking, affordability and final verification outside unconstrained debate. Omit execution. |
| OpenBB Open Data Platform | Provider adapters, unified typed commands, Python and REST surfaces, optional MCP exposure. | Adopt provider interfaces and canonical schemas. Add an Indian connector only if it satisfies actual rights and coverage; no dependence on a particular hosted platform. |
| Microsoft Qlib | Data processing, model training, signals and portfolio evaluation as a repeatable quantitative workflow. | Adopt immutable data versions, feature schemas and chronological experiment registry. Evaluate use as an optional offline research adapter after baseline tests; do not require Qlib to build the initial engine. |
| FinAgent | Market intelligence, memory, reflection and tool-augmented asset research. | Adopt historical analog retrieval and explicit counter-evidence investigation as optional tasks. Validate utility prospectively. |
| OMP (oh-my-pi, probable reference) | Goal lifecycle, tool calls, child agents, session identity, pause/resume and task persistence patterns exposed in its RPC documentation. | Adopt a goal contract and bounded delegation. Use a narrower finance-specific tool dispatcher and PostgreSQL authority. Confirm the exact repository with the owner before considering importing code. |
| Temporal | Durable execution, retryable activities, event history, timers and task recovery. | Keep as a migration alternative if the local PostgreSQL executor becomes complex or workflows span several services. Avoid two independent workflow state authorities. |

Primary references: FinRobot paper https://arxiv.org/abs/2405.14767 and valuation paper https://arxiv.org/abs/2411.08804 ; source https://github.com/AI4Finance-Foundation/FinRobot ; TradingAgents https://arxiv.org/abs/2412.20138 and https://github.com/TauricResearch/TradingAgents ; OpenBB https://docs.openbb.co/odp/v4/python/extensions ; Qlib https://github.com/microsoft/qlib ; FinAgent https://arxiv.org/abs/2402.18485 ; OMP https://github.com/can1357/oh-my-pi/blob/main/sdk/python/omp-rpc/README.md .

Published experiments for these systems are useful evidence of architecture feasibility. Their reported returns cannot establish future Indian-market results. Full software reuse is deferred until a small reproducible spike demonstrates that it decreases total complexity without weakening the domain contracts.

## 17. Authoritative engine contract and implementation decisions

This section is normative where prior exploratory alternatives differ. Start with the PostgreSQL-backed DAG and a typed, finite stage machine written in Python. Store the authoritative stage and task state in the database. Use a plain provider adapter and locally validated JSON schemas for model calls. A framework such as LangGraph can later implement the internal loop of a single candidate research activity if it demonstrably helps; it may not independently own job state, permissions or completion. Browser streaming is a read surface on persisted events. No Kafka, Redis, mandatory vector server, Kubernetes or distributed microservices in the first build.

### 17.1 Finite persisted lifecycle

Canonical run states:

- QUEUED, RUNNING, WAITING_RETRY, WAITING_INPUT, BLOCKED_DATA, PAUSING, PAUSED, BUDGET_PAUSED, CANCELLING, CANCELLED, FAILED, PARTIAL, COMPLETE.
- Stage progression is a separate field: ADMIT, PLAN, SNAPSHOT, HARD_FILTER, FEATURE_SCREEN, DEEP_RESEARCH, COMPARE, ALLOCATE, VERIFY, PUBLISH. Child tasks have their own domain and stage; stage is not an inference-session counter.
- A COMPLETE report may represent RANKED, NO_ELIGIBLE, or NO_EDGE outcomes. COMPLETE denotes evidence coverage and workflow completion; it does not signify profitable prediction. A PARTIAL report is provisional with unresolved required coverage and a continuation cursor.
- Parent input, data cutoff, policy versions and source snapshot are immutable. An updated requirement or newer pricing snapshot creates a new run or report revision with lineage.

State transition rules:

| Current | Event | Next and required atomic work |
|---|---|---|
| QUEUED | Claim first enabled task | RUNNING; record lease/attempt/budget reservation |
| RUNNING | Stage converges | RUNNING next stage; schedule deterministic successors once |
| RUNNING | Transient provider failure | WAITING_RETRY if no runnable independent tasks; retain not-before timestamp |
| WAITING_RETRY | Timer due | QUEUED; honor account limiter |
| RUNNING | Missing user choice or credentials | WAITING_INPUT; preserve plan and explain exact dependency |
| RUNNING | Mandatory source cannot be resolved | BLOCKED_DATA, or PARTIAL with artifact; record missing cells |
| RUNNING | Budget reservation cannot be made | BUDGET_PAUSED; persist available results and next task |
| RUNNING | Pause requested | PAUSING; stop admitting work, drain/checkpoint within task deadline, PAUSED |
| PAUSED / BUDGET_PAUSED / WAITING_INPUT / BLOCKED_DATA / PARTIAL | Owner resumes compatible run | QUEUED; preserve immutable as-of and succeeded tasks; expand explicit budget/version only |
| Any nonterminal | Cancel requested | CANCELLING; stop admissions and fence active commits; CANCELLED after cleanup |
| RUNNING at VERIFY | Mandatory checks pass | PUBLISH then COMPLETE within publication transaction |
| RUNNING at VERIFY | Material repairable gap | RUNNING, targeted repair tasks, then reverify |
| RUNNING | Unrecoverable invariant or exhausted repairs | FAILED or PARTIAL depending on available verified artifact |

A completed/cancelled run cannot be silently mutated or resumed as the same result; new research is a child or revision. FAILED may be cloned after correction. Pause accepts valid in-flight results only within the pause policy and lease; cancel rejects stale or cancelled commits. A supervisor reconciles stranded tasks and ensures statuses converge.

### 17.2 Core scheduler pseudocode

```python
def schedule(run_id):
    with locked_run(run_id) as run:
        if run.status not in ADMISSIBLE_RUN_STATES:
            return
        reconcile_expired_leases(run)
        obligations = required_obligations(run.contract, run.snapshot)
        if verification_ready(obligations, run):
            enqueue_once(run, "verify", input_refs(run))
        else:
            for task in next_dependency_ready_tasks(run):
                if budget_can_reserve(run, task):
                    enqueue_once(run, task.key, task.payload)
                else:
                    mark_budget_paused_if_no_runnable_work(run)

def worker_loop():
    while service_running():
        lease = claim_ready_task_and_reserve_budget()
        if lease is None:
            wait_for_notification_or_poll()
            continue
        # Network/model calls occur outside the claim transaction.
        result = execute_typed_task(lease)
        with locked_run_then_task(lease) as state:
            reject_stale_or_cancelled_fence(state, lease)
            validate_result_and_actual_usage(result, state)
            commit_result_attempt_events_and_successors(state, result)
```

The queue stores immutable task arguments and a logical key. A claim reserves budget and increments the attempt in one transaction. Enforce lock order run then task in every write path, including claim, cancel, pause, reclaimer and completion. The illustrative SQL in section 6 must be adapted to that exact lock order, then tested for deadlocks and cancellation races. Database event numbers allocate under the run lock. Long object files are written and hashed before a transaction references them.

### 17.3 Typed research goal

```json
{
  "goal_schema": "1.0",
  "input_revision": "uuid",
  "snapshot_id": "uuid",
  "as_of": "2026-12-21T10:00:00Z",
  "objective": "risk_adjusted_opportunity",
  "asset_types": ["equity", "etf", "open_end_fund"],
  "capital_inr": "5000.00",
  "horizon": {"unit":"calendar_day","value":30},
  "constraints": {"maximum_positions":3,"allow_cash":true},
  "required_obligations": [
    "universe_disposition_accounted_for",
    "horizon_features",
    "candidate_specific_evidence",
    "adverse_evidence",
    "comparison",
    "costed_allocation",
    "verification"
  ],
  "budget": {"paid_inr":"0.00","max_model_calls":40,
    "max_model_tokens":48000,"max_provider_calls":250,
    "wall_limit_seconds":3600,"max_repair_waves":2}
}
```

The budget is a suggested initial profile and may be changed by the owner. An explicit zero paid cost policy remains the default. Separate limits for provider quotas, local CPU concurrency, model inference concurrency, runtime and data retention. A single slow call has a deadline and cannot monopolize the worker indefinitely. Continuation starts from retained evidence and pending obligations.

The completion verifier is a pure, independently tested service. It receives the typed goal, candidate dispositions, evidence ledger, applicable obligations, deterministic calculation outputs, allocation and final report draft. It returns PASS or a finite list of repairable/blocking findings. The publishing handler cannot bypass the PASS check. Store the verifier version and verified draft digest in the publication transaction. All material claims must be attributable. Coverage obligations are policy-defined, rather than inferred from the model's completion phrase.

### 17.4 Candidate reduction contract

Each instrument receives a candidate identifier within a frozen snapshot and a decision record at each completed stage. Hard reasons have a version and evidence, e.g. OUT_OF_SCOPE, NOT_TRADABLE, MINIMUM_COST_EXCEEDS_BUDGET, LOCK_IN_EXCEEDS_HORIZON, MISSING_REQUIRED_QUOTE. Soft decisions use separate fields e.g. FEATURE_SCORE_LOW, SECTOR_EVIDENCE_WEAK, INSUFFICIENT_RESEARCH_BUDGET, DEEP_RESEARCH_DEPRIORITIZED. Record why each candidate was promoted, demoted or revisited and its comparable screen rank.

Never use a free-form LLM answer to eliminate an entire sector. The supervisor can request a sector hypothesis task, which yields observed data, causal assumptions, contradictory evidence and an influence window. A validated, versioned scoring policy determines whether that evidence changes the comparative score. Exclusions based on user constraints remain hard; apparently bearish sectors can remain viable for individual exceptions. The owner can inspect the screen-only evidence of a non-shortlisted name and ask for a full investigation.

Use a first pilot universe of 30-50 liquid cash equities with authorized data, 5-10 ETF vehicles and a small sample of fund schemes before expanding. In the broad screen, calculate cached indicators across the accessible universe, then choose 5-15 candidates for the first deep wave; preserve sector diversity and a few near misses for sensitivity. Expansion requires measurable coverage and rate/model capacity. These are implementation defaults, not a mandatory permanent number.

### 17.5 Scoring and reporting contract

Initial research score is an ordinal opportunity ranking rather than a return forecast. Use asset-class/horizon-specific feature definitions, robust within-peer normalization (percentiles or clipped z-scores), missingness and uncertainty metadata, explicit weights and deterministic tie breaks. A simple baseline short-horizon equity score combines relative momentum, liquidity, bearish/bullish catalyst evidence where validated, volatility penalty and fundamental/valuation context. For long horizons increase business quality, valuation and durability emphasis. Freeze weights before evaluation; log every change. Missing dimensions show coverage and cannot receive a favorable default.

For validated forecasts, store model version, label horizon, training cutoff, feature schema, cost assumptions, sample counts, calibration method, baseline comparison and supported asset classes. An unqualified forecaster may return scenarios with assumptions but no empirical probability estimate. Candidate rank, forecast and LLM conclusion remain distinct fields. The LLM can propose a thesis adjustment with evidence and a registered adjustment rule; the deterministic scorer applies or rejects it and records before/after rank. The architecture should support an ablation with model assistance disabled.

If all options are weak or data is insufficient, use a clear verdict and preserve available evidence. When a specific choice is requested, return the best evaluated feasible option(s) according to the chosen objective with explicit assumptions and comparison to the alternatives. Single versus diversified allocation is evaluated within capital, liquidity and concentration rules.

## 18. Concrete end-to-end fixture

Use synthetic values only in this test. A request for INR 5,000, NSE equity, one month has an instrument universe of five securities. Input prices and available history are frozen at one synthetic decision timestamp. Estimated purchase charges below are fixed at INR 10 for the fixture; production fee schedules are instrument/date-based.

| Instrument | Price | State | Expected admission |
|---|---:|---|---|
| EQ-A | 900 | Active, data available | Eligible; max five shares conservatively |
| EQ-B | 6000 | Active | Excluded: affordability |
| EQ-C | 400 | Inactive | Excluded: tradability |
| EQ-D | 1200 | Active, data available | Eligible; deep-research candidate |
| EQ-E | 500 | Active but quote stale | Blocked or excluded with freshness reason |

The initial universe count is five; there are two current eligible candidates, two hard exclusions and one data-limited asset. Price history, statements and research documents contain deterministic synthetic facts. The supervisor creates price, financial, event, and peer tasks for candidates A and D; each has a stub LLM response and typed evidence. Force EQ-D's event task to return a malformed result once, then succeed on bounded retry; force a worker exit after committing A evidence and verify it is reused.

Expected allocation example: A four shares (INR 3,600), D one share (INR 1,200), two charges of INR 10 and INR 180 residual cash. Gross selected exposure is INR 4,800. The solver should consider feasible single alternatives and cash; no claim of superiority is accepted unless the fixture score/objective supports it. A source citing the wrong issuer must fail verification. A post-cutoff event must be excluded. When all required cells pass, exactly one immutable report is published and candidate count ties to the universe.

After publication, the owner enters an actual buy of A four shares at INR 905 with INR 10 charges. Cost basis is INR 3,630. At a current mark of INR 925 the market value is INR 3,700 and unrealized P&L is INR 70 before any future exit costs. The original suggested price remains unchanged. A later price event produces a new portfolio mark, not a report mutation.

## 19. Implementation acceptance and agent collaboration rules

Codex owns the authoritative engine contracts, calculation golden tests, source/rights boundaries, state machine, queue/lease implementation, model dispatcher, verifier, security and integration gates. Other coding models may implement independent adapters against fake provider contracts, dashboard components against generated OpenAPI types, chart rendering, document parsing fixtures, and design assets. Every work package is scoped to reviewed files with criteria and one integration owner. Use a single repository with separate branches or isolated worktrees for concurrent work; integrate serially after tests.

Subagents in the application are research workers and have no code execution capabilities. Development subagents are separate coding processes authorized by the owner and cannot broaden the running product's tool scope.

Minimum acceptance before first live-data usage: golden finance/math cases; run restart after each stage; duplicate request and stale-lease tests; malicious document and unauthorized egress tests; subagent fan-in order invariance; provider rate-limit handling; no paid fallbacks; report numerical/citation verification; manual transaction/P&L end-to-end. Use a scripted fake LLM to cover every control-flow state, then qualify actual local inference separately.

The final milestone is complete when the PRD's three asset categories function through one coherent contract, a private browser run can be paused and resumed, ranked reports and linked deep-dive workspaces are available, and investment records reconcile correctly under test. Forecast skill remains a separately measured research milestone; any performance claim must pass the chronological and prospective evaluation protocols in the domain-methods dossier.

## 20. Subagent delegation, fan-in and resource scheduling

The supervisor and workers are explicit product concepts. A subagent is a durable task execution with a role prompt, allowed tool list, evidence obligations and a reserved slice of the parent's budget. It may use the same model process as the supervisor. Parallel workers are a scheduling abstraction; there is no requirement to load distinct LLMs or to execute all inference simultaneously. Domain subagents include price/technical analysis, financial statements and governance, industry/macro, event/news, fund fact sheet/ETF tracking, comparison, adverse-evidence review and verification. Only the supervisor can create subagent tasks through the typed `delegate` service after validating a DAG. Child agents can propose follow-up work to the supervisor, but never spawn children or recursively increase the budget. The initial maximum depth is one. Keep a configurable maximum of 3–6 subagents per research wave and a separate max active task limit; larger universes use deterministic batching and then candidate research.

```
Delegation = {
  subagent_id, run_id, parent_task_id, role, objective,
  instrument_ids, requirements_version, snapshot_id, as_of,
  evidence_obligations, dependencies, allowed_tools, stop_conditions,
  model_role, max_calls, max_tokens, max_requests, deadline, schema_version
}
WorkerResult = {
  subagent_id, status, obligations_satisfied, claims, evidence_ids,
  calculation_ids, conflicts, missing_fields, suggested_followups,
  usage_summary, error_codes, started_at, finished_at
}
```

Lifecycle follows the task states in section 6.2; dependency-pending tasks are PENDING, and a PARTIAL child result is a typed artifact on a terminal FAILED or BLOCKED task, with evidence retained. `READY` requires dependencies and eligibility under the parent's earmarked budget; reserve actual attempt usage at claim in one transaction; deterministic jobs may run in parallel, local inference has a global semaphore of one (adjust only after benchmark). Parent supervisor waits durably on the dependency graph, not in a blocking server thread. On first wave completion, reducer canonicalizes claim and evidence identities, rejects wrong run/candidate/as-of, and materializes an ordered deterministic evidence matrix. Two subagents reporting the same fact reinforce only independent sources; dedupe copied/republished sources. Conflicting statements enter an explicit contradiction register and trigger one targeted counter-evidence job if material. Parent never accepts free-form summary as completed obligation. Failed optional jobs return unknown coverage; required candidate cells trigger targeted retry, approved alternate source, exclusion or labeled partial report. All child artifacts remain attributable and cannot mutate another agent's output. A child may be cancelled without deleting existing evidence; parent cancel atomically stops admitting new work and signals in-flight calls. Any late completion must be fenced and prevented from publishing final after cancellation. Checkpoints restore pending children and completed fan-in contributions after worker/process restart. Reserve model/tool calls atomically and release unused capacity on terminal child; actual token usage reconciled after attempts, and overshoot bounded by max output token limit. Across all descendants, inherited scope, data rights, latest permitted timestamps and total budget remain authoritative.

UI later renders each subagent as a named task panel (status/progress/elapsed/completed evidence citations and concise result), and supports user-requested focused subagent from existing report via authenticated `POST /runs/{id}/followups` which creates a new child research run. All such tasks use the same tool and evidence contracts. If parent snapshot is still fresh enough for a focused question, reuse its evidence; for current recommendation, perform a new snapshot and revision. Follow-ups never rewrite completed reports. Tests: invalid role/instrument/scope, exhausted tokens, duplicate delegation id, replay after parent/child crash, lease takeover and stale result, parallel duplicate facts and conflicts, child deadline/failure while other workers complete, parent cancellation races, dependency cycle, denied tool request, worker attempts recursive delegation, no credential or cross-profile leakage, result from wrong run/snapshot, deterministic fan-in result independent of completion order, global one-inference semaphore and quota enforcement.

Data loads, model calls and tool executions are separate resumable activities or graph nodes; no long transactional calls to API. Retry transport timeouts, HTTP 429 with Retry-After, transient 5xx with bounded exponential backoff+jitter. Permanent auth 401/403, invalid identifiers, unsupported category/schema and licensing denials are surfaced distinctly, do not infinite retry. 429 shares provider/account quota with other runs; maintain a per-credential distributed rate limiter. Prioritize shared cached data and batching. Model fallback should be policy-controlled and record actual model/prompt on every result. Never silently substitute an unvalidated source or model on error.

## 21. Nemotron selection and zero-subscription model gateway

NVIDIA publishes exact model cards including [Nemotron 3 Nano 30B-A3B BF16](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B-BF16) and [Nemotron 3 Super 120B-A12B BF16](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16), and [Nemotron 3 Super technical report](https://research.nvidia.com/labs/nemotron/files/NVIDIA-Nemotron-3-Super-Technical-Report.pdf). The older [Llama-3.3-Nemotron-Super-49B-v1](https://huggingface.co/nvidia/Llama-3_3-Nemotron-Super-49B-v1) is a separate family. A later model card [Nemotron 3.5 Bolt 74B-A9B](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-BF16) advertises a separate local-oriented quantized deployment. The previously discussed 27B or 60B identifiers should not be assumed to correspond to official products. Bind provider-qualified model names and revisions, model license and actual inference cost. Hosted model availability/rates need checking with the user's account. MoE active parameters estimate compute per token, while storage/VRAM still accommodates all experts and runtime buffers. Rough BF16 weight size for 30B is 60 GB before KV/activation/runtime overhead. Super BF16 model card specifies 8 H100-80GB minimum for its provided recipe and other quantized variants have different prerequisites.

**Hardware observed in the current Windows environment (read-only diagnostic, no downloads or external inference):** Intel Core 5 120U (10 cores, 12 logical), ~16 GiB installed system RAM (~4 GiB free at check), Intel integrated graphics (Windows reports 1 GiB adapter RAM), no `nvidia-smi` command. Ollama CLI is installed. `ollama list` currently reports `qwen3.5:2b` (~2.7 GB), `llama3:latest` (~4.7 GB) and `minimax-m3:cloud` (no local weights, entitlement/quota not verified). The official [Ollama Nemotron Nano model tags](https://ollama.com/library/nemotron-3-nano/tags) show 30B quantized model artifacts ~18–24 GB and a smaller 4B variant around 3 GB. [Nemotron 3.5 Bolt tags](https://ollama.com/library/nemotron-3.5-bolt/tags) show a 74B artifact around 25 GB. The larger artifacts exceed available RAM before runtime/context overhead, so do not design for these running locally on this host. The free baseline must work with small local models at modest bounded context and a single concurrent inference call. Run exact model/tag capability and performance smoke tests locally on fixtures before relying on output. Start with existing installed 2B/8B candidate model tags; run an offline deterministic planner/tool loop even when these prove insufficient, then optionally test Nemotron Nano 4B or another compatible small model with user approval to download and enough memory. Lower model capability is mitigated by explicit workflow, constrained extraction/summary, smaller contexts and validation, not hidden substitution or a quality guarantee.

NVIDIA's [NIM developer FAQ](https://docs.api.nvidia.com/nim/docs/product) advertises developer program free hosted prototyping access and downloadable research NIMs, but does not establish unlimited free service or permanent quota for this user. It also distinguishes enterprise production licensing. Implement an optional *zero-paid-spend* hosted provider only after confirming live model, account credits/rate caps and data terms. Never route restricted broker data or private financial inputs to external providers unless permitted. On quota exhaustion, queue until quota resets if known, fall back to a qualified local model, or finish available verified artifacts as partial; no hidden paid fallback. `max_paid_cost_inr=0` default blocks any paid model. Electricity/Internet and existing hardware are real resource costs even when subscription cost is zero. Keep local service bound to loopback and never expose Ollama to Internet. Relevant official docs: [Ollama tool calling](https://github.com/ollama/ollama/blob/main/docs/capabilities/tool-calling.mdx), [structured outputs](https://github.com/ollama/ollama/blob/main/docs/capabilities/structured-outputs.mdx). Test actual exact-serving-stack schema behavior; a native tool call can be unavailable despite advertised model ability. For models with unreliable function calls, let graph select predefined jobs and ask only for constrained JSON extraction that validates; execution is still performed by backend, not arbitrary free text.

Gateway interface: `complete(messages, tool_specs, response_schema, model_role, request_id, token_limit, deadline) -> ParsedCompletion`; model registry capability flags for function calls, structured output, text/document/vision, context limit, provider retry, privacy and price; per-role config and usage trace with input/output tokens, latency, retries, model version and cost. Use cheaper model initially for extraction, stronger model for planning/qualitative thesis/synthesis and independent verification if eval justifies. Model cannot grant itself budget/tool access. Prefer zero-shot/tool-augmented baseline before fine-tuning; financial domain-specific training after dataset license and empirical gaps justify it. Quantitative forecasters remain separate from LLMs. Model recommendations depend on same fixture suite, not parameter count or general benchmark claims.

## 22. Asset-aware research and progressive screening

Define common eligibility reasons independently from quantitative preference. User category (stock, ETF, fund or theme), exchange, tradability, account constraints, real investment minimum, lock-in vs desired horizon, known fee schedule, currency, data status, and exposure choices are hard constraints. A new listing may stay investigable with limited history if minimum lookback is unavailable; however it cannot receive an unsupported prediction. Long-term strong businesses may have valid short-term catalysts. Rank feature suitability by horizon instead of permanently categorizing a company into a duration. Forecasting insufficient data is a known outcome, not a high-risk desirable opportunity.

Example deterministic funnel for INR 5,000 one calendar month: snapshot instrument list; choose NSE ordinary equity, exclude suspended/illiquid/restricted lots as configured; minimum cost `units_per_lot * ask_reference + estimated_buy_charges <= budget`; identify price data available through `as_of`; score broad horizon features; inspect sector/macroeconomic context; shortlist top K deterministically; fetch detailed data for shortlist with event-specific research; re-score numerical evidence; verify finalists independently, record eliminated IDs and reason codes; output top 5 (or fewer if only fewer qualify) and rationale vs nearest alternatives. Do not use LLM names alone to create a list of tradable assets.

Eligibility failure codes: `CATEGORY_MISMATCH`, `NOT_LISTED_AT_ASOF`, `SUSPENDED`, `TRADE_LOT_UNAFFORDABLE`, `UNKNOWN_MINIMUM`, `LOW_LIQUIDITY`, `NO_PRICE_ASOF`, `LOCK_IN_EXCEEDS_HORIZON`, `USER_EXCLUDED`, `POLICY_SCOPE`, `REQUIRES_PERMISSION`, `INSUFFICIENT_HISTORY`, `STALE_PRICE`. Separate `FILTERED`, `RANKED`, `NOT_DEEP_RESEARCHED`, `DEEP_RESEARCHED`, `MISSING_EVIDENCE` so report never claims every eliminated candidate was individually studied. Reason codes and definition version persist. Near ties sorted by data completeness, liquidity, then stable canonical identifier. Full universe coverage visible: total known, price eligible, screened, no-data, verified, and excluded by each reason (counts should reconcile).

### 22.1 Equity and ETF feature families

- Horizon-specific technical families: 1/5/20/60/120/252 session returns, relative strength vs broad/sector index, 20/60-day volume, volatility, drawdown, multi-window momentum/EMA, RSI, ATR, volume/liquidity and spread proxies, gap/market regime. Calculate algorithmically from as-of split-adjusted data. Short-term and long-term features should remain distinct; five-year CAGR is a business backdrop, not a one-month return estimate.
- Fundamentals: quarterly and annual consolidated revenue, EBIT/EBITDA/margins, earnings per share, operating/free cash flow, capex, ROIC/ROE, debt/equity, interest coverage, cash conversion, valuation vs peer/own history, shareholding/pledge, audit qualifications, related-party transactions. Compare same fiscal periods and accounting basis and show partial vs complete statements. Use market cap / TTM earnings for P/E only when meaningful. Banks/NBFCs use P/B, ROA/ROE, NIM, GNPA/NNPA, capital adequacy, provision coverage and deposit/credit growth; industrial ratios like interest coverage or EBITDA cash conversion may be misleading. Commodity producer, utility or insurer adapters may have other fields. No universal same-weight score for all industries.
- ETF: benchmark and total-return tracking difference/error, AUM, TER, bid-ask liquidity and premium/discount to NAV, allocation and issuer/replication risk, distribution treatment, underlying assets and correlation. Do not give ordinary-company balance-sheet or P/E metrics to gold ETF.
- Event/catalyst record: `event_id`, source, confirmed/rumour/forecast status, published/event dates, issuer exposure, transmission channel, horizon relevance, adverse cases, already-priced evidence, historical analog plausibility and uncertainty. Defence event requires procurement/orders/capacity/economic exposure, not merely sector tags. For gold ETF, evaluate global gold movements and INR FX, domestic premium/import duties, real rates/dollar, instrument NAV/spread/liquidity; commodity exposure via ETF/FOF is structurally different from spot and futures contracts. [World Gold Council India price drivers](https://www.gold.org/goldhub/research/why-gold-2026-anchor-indian-portfolios).
- Peer report: include selection method (industry/subsector + business model + size band, as-of membership), comparable fiscal basis and source coverage, relevant benchmark, medians and ranges. Listed peers may include unaffordable companies as contextual comparisons. Shortlist ranking and portfolio constraints must remain distinct.

### 22.2 Mutual fund feature and execution semantics

Use direct versus regular and growth versus IDCW separately; default direct growth for consistent explanatory comparison if user does not specify. Compare category and benchmark TRI with same return horizon. Compute trailing and rolling 3/6/12/36/60-month returns, downside deviation, peak-to-trough drawdown, tracking differences (passive), performance attribution and persistence, AUM/cost, expenses, concentration and holdings overlaps, churn, manager tenure, exit load and lock-in, portfolio style, volatility, debt duration/credit quality and liquidity. Exclude scheme minimum above budget and hard lock-in beyond intended redemption date. For a one-month equity fund, show prospective NAV uncertainty and qualify whether expected liquidity aligns with goal; user can still request analysis. Avoid extrapolating highest five-year CAGR as one-month return. Growth NAV has embedded expense deduction. IDCW requires distributions to form total returns. ETF units are integer shares at exchange execution while open-ended scheme can issue fractional units from net amount at prospective applicable NAV. AMFI NAV is end-of-day; do not show it as a live trade. [AMFI NAV](https://www.amfiindia.com/investor/knowledge-center-info?zoneName=NetAssetValueNAV) and [Fund factsheets](https://www.amfiindia.com/investor/become-mf-distributor?zoneName=trackYourMF).

### 22.3 Derivatives explicitly scoped outside release

The user's clarified categories exclude options/futures. Preserve `security_type` extensibility. Commodity futures have margin, maintenance/variation margin, expiry/delivery and contract lot/quote multiplier; premium for options times multiplier is the initial outlay, not the full risk or comparable stock price, and short options may have very large obligations. Continuous futures are research constructs requiring roll rules and cannot be purchased as spot. A future derivatives release must implement separate contract data, execution and stress/margin logic; no accidental eligibility from common equity/ETF code. SEBI's 2024 study found that 93% of individual equity F&O traders lost money after transaction costs over FY22–FY24; a reason to keep later product expansion evidence-driven. [SEBI study](https://www.sebi.gov.in/media-and-notifications/press-releases/sep-2024/updated-sebi-study-reveals-93-of-individual-traders-incurred-losses-in-equity-fando-between-fy22-and-fy24-aggregate-losses-exceed-1-8-lakh-crores-over-three-years_86906.html), [MCX datafeed/contract structure](https://www.mcxindia.com/technology/datafeed).

## 23. Forecasting, ranking and risk methodology

Release A deterministic screening: establish transparent financial and technical analysis plus baseline momentum/quality/value/risk scores. Use same applicable feature definition for same asset group and as-of date, robust winsorization (training-only thresholds or point-in-time cross-sectional values), percentile ranks, missing-feature coverage threshold, sector-aware ranking, no numeric estimate from LLM alone. A score such as `weighted percentile ranks minus documented downside and incompleteness terms` is a research score, not a probability. Calibrate weights from domain reasoning and record versions, then assess on held-out time. Show decomposed score contributions; include strategy objective and sensitivity to reasonable weights. Keep `reason_code`, `evidence_id`, `raw_value`, `units`, `percentile`, `weight`, `contribution` for each component. Scan result remains reproducible even if the narrative model is changed.

Release B optional statistical forecast on evidence: train pooled cross-sectional model per asset type and horizon with simple ridge/logistic and gradient boosting baselines. Candidate label example `y_i,t,H = net_total_return(i, first_tradable_entry_after_decision(t), exit_after_H_sessions)` or `y > target_after_cost`. Target dates must be disjoint from feature cutoff. Backtest must emulate decision generated after data availability and next executable quote; no use of close-derived features and simultaneous fill at that same close unless documented executable mechanism exists. Quantile or calibrated classifier models may estimate return interval or probability of a positive/certain return, but only after held-out validation and enough independent observations. Forecasts are optional, published with as-of, horizon, version, calibration evidence, confidence interval/coverage, and proxy fills assumptions. Suppress exact probability when calibration or data coverage is insufficient. Avoid claiming predictive efficacy from a historical chart, LLM confidence, news sentiment alone or factor exposure.

Baselines include always cash (0 transaction return), broad or category-aligned investable benchmark or TRI (clearly separate benchmark from executable instrument), equal-weight nearest eligible peers, simple horizon momentum, and historical mean or naive return forecaster. Report relative benchmark performance and absolute net P&L. Model-based forecasts can produce multiple scenarios supported by quantiles or explicit assumptions. If no forecast validated, use historical distribution and deterministic stress/catalyst scenarios with assumptions, not a probability-weighted forecast disguised as evidence.

Research engine should retain conflicting hypotheses: what supports upside, what supports adverse case, why selected vs runner-up, which evidence would alter verdict, and whether gold/stock theme exposure is verified. A market event is tested relative to the appropriate sector/market benchmark. Classical event-study method `abnormal_return = realized_return - expected_market_model_return`; fit market model only in pre-event estimation window; report event-window cumulative abnormal returns, sample size and confounds. Do not extrapolate from one event or represent historical association as guaranteed causal effect. The agent can propose a measured event-driven override for reconsideration; deterministic validator must accept only source-backed, bounded, versioned score inputs and record before/after ranking. No silently reweighting a stock because narrative is persuasive.

## 24. Allocation as constrained decision support

Given capital B (paise), affordable unit lots x_i >= 0, whole units for equity/ETF, fractional permitted units or requested rupee amount for a fund, estimated buy price p_i, and dated cost schedule, require `sum(x_i * lot_i * p_i + buy_cost_i(x_i)) + residual_cash <= B`, with residual cash >= 0. Round conservatively to actual quote precision and retain decimal strings for fund units. Enforce max holdings, concentration, category exposure and user risk constraints only where specified and feasible. Compare one instrument, few-instrument baskets, and cash. A fund's upcoming applicable NAV cannot be resolved today, so proposal expresses amount and estimated units; actual allotted units captured later. Never call an allocation feasible if it depends on assumed leverage/unknown minimum or future NAV.

If validated distribution exists, compare `E[net portfolio return]`, downside interval/expected shortfall and probability of target/loss. Joint portfolio risk uses covariance estimated from aligned historical returns with shrinkage or empirical scenario bootstrap preserving same-date cross-asset correlations. Correlation estimates and expected-return estimates are noisy; demonstrate simple equal-weight, concentration and cash alternatives. One sample objective `maximize(mu·weights - lambda*estimated_risk - expected_cost)` subject to integer budget and limits; all definitions/weights explicit. For small budget and final shortlist, enumerate all feasible single names and bounded pair/triple quantity combinations or solve integer linear objectives. For larger combinations use solver with resource/time bounds, record objective/best bound status. Do not claim mathematical global optimality unless search/solver proves it; otherwise label best feasible evaluated allocation. Risk objectives depending on covariance may need mixed-integer quadratic solver or scenario linear formulation, not an incompatible ILP. Optimization is conditional on inputs and objective; never use modeled risk as a guarantee of gain.

Transaction cost function: version commission/brokerage, exchange transaction fee, SEBI/regulated charges, stamp duty on relevant leg, GST, STT, DP charges or exit load as applicable, modeled spread/slippage, and optional tax assumptions. Source rates by effective date and instrument/account; do not permanently encode rates from today. More complete charges available from official broker/exchange schedule. Report before-tax and after-estimated-trading-cost results separately; income tax depends on asset and personal circumstances, so only model if the user supplies details and versioned official rules. Avoid adding current TER to a NAV series already net of expenses. Historic fills should handle adverse gaps, untradable limit/price-band periods, no-volume days and settlement; assume realistic first tradable next price rather than filling impossible quotes.

Track actual user-recorded fills, not simulated recommendations, and multiple lots. For stocks/ETF, unrealized gross P&L `current_quote * open_units - allocated_open_cost_basis`; estimated liquidation P&L subtracts dated exit fees/slippage as appropriate. Realized P&L follows actual proceeds less allocated purchase and sale costs using explicit lot accounting, dividends separately. Support partial sells, splits and cash distributions, latest quote date, missing/closed market freshness. Distinguish realized and unrealized P&L, cash balance, net invested flow and time-weighted return (portfolio skill) versus XIRR (investor experience with irregular flows). No automatic trading or credential access is required.

## 25. Evaluation and release gates

### 25.1 Data integrity tests before predictive claims

Fixture scenarios: future-dated financial statement blocked in historical replay; restated results versioned; unknown news date excluded; split 2:1 preserves economic return; bonus/dividend applied once; missing/suspended price never silently forward-filled into candidate; negative earnings P/E undefined; INR 5,000 one-lot budget accounts for charges; ETF price is distinct from NAV; high NAV mutual fund minimum still eligible if subscription permits fractional units; exit lock-in beyond horizon ineligible; unknown or stale quote cannot produce tradable allocation; duplicate/namespaced ticker and merger handled; sum allocations never exceeds B; costs not double counted; all elimination reasons reproducible; data source permission test rejects export or remote model egress of private fields; no model-supplied probability absent calibration metadata.

### 25.2 Temporal evaluation protocol

Fit data only through decision timestamp; label using next executable session until chosen horizon; purge samples where label window overlaps split boundary and embargo at least H sessions when appropriate. A grouped-by-date walk-forward scheme keeps correlated same-day rows on same side of train/validation test. Use expanding/rolling training windows, nested earlier validation for hyperparameter tuning, untouched final chronological test and forward-running shadow ledger. Do not split random individual ticker-days; multiple stock rows at one date are not independent evidence of predictive performance. Track all trials and feature decisions to expose selection bias. Use block bootstrap by time or nonoverlap folds for uncertainty. Example initial cutoff design if enough clean data: 2010–2018 training, 2019–2021 model tuning, 2022–2024 untouched historic replay and 2025–2026 reserved evaluation only if those years were never consulted; dates finalized after coverage study. Remember modern LLM may have memorized outcomes for those years, even if tool data is as-of filtered. Such historical LLM analyses can test extraction and report contracts using anonymized/time-capped evidence and labeled cases, but do not demonstrate genuine forecasting validity. Separate numerical-only chronological backtest from prospective LLM recommendations frozen after model snapshot, or use genuine time-capped model where demonstrable. 

Measure ranking and prediction by horizon and asset class. Report number of distinct time periods, assets and trade count, coverage; Spearman daily rank IC and uncertainty; top-k net positive hit rate and target attainment; mean/median net excess over cash and benchmark; net aggregate portfolio return, max drawdown, annualized volatility, Sharpe/Sortino only with documented frequency and minimum observations, turnover, transaction cost, worst loss; model MAE for median forecast, quantile pinball/coverage; Brier score with calibration curve and benchmark base-rate for probability, CRPS or interval coverage/sharpness for distributions. An apparent 70% chance of positive return must come from empirically calibrated, out-of-sample probabilities and show the sample's observed accuracy, date range and count. Avoid confidence labels inferred from LLM language.

Release criteria: start private v0 as evidence-grounded research even if forecast alpha has not been proven. Quantitative scores and scenarios labeled experimental until forward shadow and untouched test compare to predefined baselines. Establish pass/fail before inspecting outcomes; require net-of-charges expected performance above baseline on chosen metric while respecting predetermined risk limits, viable enough data and no leakage. A minimum of e.g. 12 elapsed monthly forecast windows is a practical first forward evidence target, not a proof of long-term signal validity. No fixed performance guarantee. Report model degradation and revert to baseline ranking or flag absent forecast if it no longer passes. Freeze every displayed recommendation with research/algorithm/model/evidence versions before outcome; after maturity compute realised counterfactual and actual trades separately. User records decisions independently; no silent rewriting of failed recommendations. A ledger can render `forecast_return`, `predicted_interval`, `calibration_id`, `decision_timestamp`, `hypothetical_entry/exit`, `actual_trade`, `net_realised`, `benchmark_net`, and `outcome_due_at`.

## 26. Companion documents and authority

The PRD defines product requirements and the build playbook defines implementation packages. Sections 16-25 provide the adopted architecture precedents, normative engine contract, subagent lifecycle, local model path, finance algorithms and acceptance tests. The research dossier contains the source evidence and exploratory comparisons. Where a research note proposes a different framework, this TRD's implementation decision takes precedence.


## 27. File-level upstream reuse

Use 05-upstream-code-reuse.md as the source register for implementation. The register identifies eight candidate modules, verified repository licenses, exact branch paths, adaptation requirements and regression tests. Priority candidates are FinRobot's isolated DCF and numeric-grounding operators, TradingAgents' analyst handoff patterns, OpenBB's typed fetcher contracts, Qlib's evaluation utilities and OMP's goal-state lifecycle. Before copying any source, resolve and pin the exact commit, check file-level licensing, preserve attribution and document modifications. Adopt the smallest reusable portion, improve it for Indian financial units and point-in-time evidence, and test it under the authoritative engine. The source register records the GitHub commit API limitation; no upstream source has been vendored in this planning deliverable.
