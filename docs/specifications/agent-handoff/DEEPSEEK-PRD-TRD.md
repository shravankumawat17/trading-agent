# DeepSeek — Indian financial data platform

Assigned harness: OpenCode | Assigned model: DeepSeek V4.1 Flash | Lane: DATA

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md), [original PRD](../01-product-requirements.md), [original TRD](../02-technical-requirements.md) sections 3, 5, 7–8, 20 and 22, and [financial research dossier](../04-research-evidence.md). Wait for Codex's G0 frozen contracts before implementation.

## Part A. Product requirements

### A1. Outcome

Build the authorized financial data layer required by the research engine. It discovers and resolves eligible Indian instruments, obtains historical and current data, retrieves relevant financial and research observations, normalizes them into reliable point-in-time facts and makes them available to the engine with explicit provenance, freshness, rights and coverage. The app's data sources must remain replaceable and testable.

The owner should be able to obtain price history, market marks, financial statements, related events and peer data for an eligible stock, and equivalent NAV/terms and underlying exposure for funds/ETFs, with the collected information traceable to its original published source.

### A2. Functional requirements

| ID | Requirement |
|---|---|
| D-01 | Resolve supported NSE cash equities, ETFs, mutual fund schemes/plan/option and commodity vehicles using canonical identities supplied by G0. Preserve provider keys, historical aliases, segment and validity. |
| D-02 | Implement documented Upstox private read-only provider interfaces for supported historical candles, quote snapshots, instruments, fundamentals, corporate actions and news where available and authorized. |
| D-03 | Support bulk ingestion/backfill, incremental refresh, pagination, date windows, batching, quotas, retries, explicit freshness and retrieval metadata. |
| D-04 | Normalize currency, paise, quantities, financial scale, statement scope/period, source timestamps and adjusted/raw series without destructive overwrites. |
| D-05 | Preserve raw source references/hash and immutable normalized artifacts/revisions. Provide deterministic idempotent import and data quality reports. |
| D-06 | Provide permitted manual/official imports for NAV, company filings, macro/benchmark and commodity reference data; add automation only where exact source terms permit. |
| D-07 | Expose provider capability/unsupported statuses, malformed quarantine, missing fields/history, stale observation, entitlement restrictions and retryable error distinctions. |
| D-08 | Produce local fixture-driven provider contract tests with representative records for all supported asset classes. |
| D-09 | Deliver a secure local operator path to smoke-test one authorized live instrument later without exposing market payloads or keys to the hosted coding model. |

### A3. User-facing stories

- As an investor, I can search for the correct Indian instrument even when ticker, exchange or scheme names are ambiguous.
- As a researcher, I can request an as-of dataset that preserves what was available when a decision was made.
- As an app user, I can see whether a current mark is a live quote, prior close, stale observation, or last published NAV.
- As an analyst, I can distinguish missing information from zero, an unavailable endpoint from an empty dataset, and a revised statement from an original record.

### A4. Exclusions and ownership

Do not choose investment rankings, forecasts, calculations or portfolio combinations. Do not alter engine state, shared DB schema, auth, model tools, report verification or browser UI. Codex owns source rights enforcement and DB/migrations. Your adapter layer supplies source-capability, entitlement metadata, raw and normalized data via the reviewed storage interfaces. Finance calculations belong to Nemotron.

## Part B. Technical requirements

### B1. Boundary and files

G0 defines actual import paths. Expected ownership: backend/src/research_app/ingestion/, provider-specific identity mapping under the approved instrument-adapter subtree, data-only tests and fixture payloads, and handoffs/data/. Shared instrument/evidence types, schema versions, DB migration files, API routes, auth, rights decisions and root lockfiles are Codex-owned. Propose a reviewed contract change when existing types are inadequate.

The layer must support a typed provider protocol such as:

```python
class MarketProvider(Protocol):
    async def instruments(self, request: InstrumentQuery) -> ProviderResult: ...
    async def history(self, request: CandleQuery) -> ProviderResult: ...
    async def quotes(self, request: QuoteQuery) -> ProviderResult: ...
    async def corporate_actions(self, request: ActionQuery) -> ProviderResult: ...
```

Use exact G0 contracts. Similar typed adapters cover statements, funds, filings, benchmark/macro and news. Each result includes status, data source/version, observed/publication/retrieval time, artifact reference, entitlement, quality and missing fields. Return typed errors rather than raw provider exceptions.

### B2. Source acquisition plan

| Source | Initial implementation | Validation |
|---|---|---|
| Upstox read-only Analytics Token | Documented instrument master, EOD price history, batch quote, supported company fundamentals/news/actions. Optional owner-local WebSocket mark adapter once core REST works. | Verify exact endpoint, auth token scope, schema, limits and field semantics against current official documentation and synthetic contract fixtures. |
| AMFI schemes and NAV | Sanctioned manual import using official downloadable data, with permitted local acquisition decision. Preserve scheme code, plan/option and NAV publication. | Do not assume public website access grants automated bulk retention; check terms. |
| Company filings | Authorized document/XBRL/PDF imports from official exchange or investor relations source where terms permit. Record filing broadcast/publication time and statement scope. | No reverse-engineered NSE website API. Automation requires verified acquisition rights. |
| Benchmarks and macro | Permitted RBI, MoSPI, NSE Index or other public/sanctioned data import. | Version release date, units and revisions. |
| Commodity context | Permitted underlying prices/currency series and actual investable ETF/fund vehicle observations. | Distinguish benchmark value, vehicle market price and NAV. |
| News | Upstox recent data where supported; permitted news metadata from appropriate authorized sources. | Duplicate, source/date, entity linking, short provider retention, absent long archives; do not scrape copyrighted full text. |

Provider capabilities change. Current source docs report Upstox historical daily/week/month coverage from 2000 and minute/hour from Jan 2022 (individual instruments differ), 50/s, 500/min, 2,000/30 min standard requests, up to 500 quote keys and feed connection/mode limits. Validate current docs and actual entitled account behavior before enabling live path. Implement rate configuration across rolling windows and per credential. Use EOD first for research/backtests. Avoid unnecessary intraday bulk data.

Official documentation:

- [Upstox Analytics token](https://upstox.com/developer/api-documentation/announcements/analytics-token/)
- [Historical Candles V3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/)
- [Instruments](https://upstox.com/developer/api-documentation/instruments/)
- [Full market quote](https://upstox.com/developer/api-documentation/get-full-market-quote/)
- [Market feed V3](https://upstox.com/developer/api-documentation/v3/get-market-data-feed/)
- [Fundamentals](https://upstox.com/developer/api-documentation/announcements/company-fundamentals-api/)
- [News](https://upstox.com/developer/api-documentation/get-news/)
- [Rate Limits](https://upstox.com/developer/api-documentation/rate-limiting/)
- [Private data usage policy](https://upstox.com/developer/api-documentation/api-usage-policy/)
- [NSE terms](https://www.nseindia.in/static/nse-terms-of-use)
- [AMFI NAV download](https://www.amfiindia.com/net-asset-value/nav-download)
- [AMFI terms](https://www.amfiindia.com/terms-of-use)
- [RBI DBIE](https://data.rbi.org.in/)

### B3. Data model, normalization and integrity

Instrument records have stable canonical ID, asset type, identifiers, name/symbol history, ISIN as available, exchange/segment or scheme plan/option, currency, validity, listing status, tradable quantities, trading calendar and source terms. Never join by ticker alone. Delisting, rename, symbol reuse, cross-exchange listing and scheme variants require explicit resolution.

For candles retain trading date/time and timezone, open/high/low/close/volume and revision. Validate high/low bounds, nonnegative volume, time ordering, duplicates, missing/suspended bars, currency, raw vs adjusted flag and corporate-action references; do not forward-fill invented trades. Financial observations preserve statement consolidated/standalone, fiscal period, actual filing/publication time, retrieved time, monetary scale/unit (INR/lakh/crore), source row locator, revisions and missing flags. Fundamentals parser must not infer undisclosed values or manufacture dates. Store observed time, availability time and retrieval separately.

Funds preserve actual latest published NAV and scheme identifiers, terms/minimum/exit load/lock-in where available. NAV is not a real-time market price. ETF exchange quote and fund underlying NAV are distinct facts. Commodity benchmark has its own reference source/currency and is not the investable unit.

Normalize into typed observations and immutable snapshots with raw artifact digest, source URL/provider schema, source-row key, parser version, quality checks and entitlement. Use content-address/hash deduplication and idempotency key based on provider/query, cutoff/revision and schema. Reimports create explicit new versions on changed source, not silently overwrite original. Use G0 storage/artifact abstractions; no new independent DB or unreviewed migration.

### B4. Reliability and budgets

Use bounded HTTP timeouts, per-provider/credential rate limiting, cache normalized query results scoped to owner/rights/cutoff, batch instruments, split date ranges according to documented endpoint maxima. 429 backs off honoring Retry-After; transient transport/5xx retry with jitter and caps; invalid tokens/403 block; unsupported 404/shape errors return typed missing/quarantined status. Missing market day requires calendar context. Provider fallback only where authorized, compatible and visible in provenance.

WebSocket is optional for portfolio marks after REST path tests. Subscribe only permitted keys, handle connection loss, reconnect/resubscribe and fresh snapshot, mark stale during gaps. A reconnect must never reinterpret the last stale tick as fresh. Avoid repeated downloads/shared quota starvation; expose ingestion progress and coverage through Codex-approved interfaces.

### B5. Data rights and testing

Enforce acquisition through shared source policy and destination scope. Every provider's permitted uses, acquisition method, retention, local model permissions, display/export restrictions and terms source must be declared. Do not assume a free API permits redistribution, remote model processing, training publication or scraping. Keep live payloads, real holdings and token out of hosted coding-model prompts and logs.

Use synthetic fixtures only during agent coding. Build a command/operator procedure for one consented owner-local smoke test with local data storage and redacted outcome. Do not authenticate, repeatedly fetch or download the owner's entire live dataset on your coding session's initiative.

### B6. Upstream reuse

Inspect OpenBB V5 typed fetcher and historical standard model from the [reuse register](../05-upstream-code-reuse.md). Copy narrow compatible source only after inspecting pinned revision and license and preserving notices; adapt for canonical India identity, time semantics, source rights and quality flags. Do not inherit unsupported providers or paid dependencies. Document each adapted file in third-party provenance and your handoff. Ask Codex to review dependency changes.

## Part C. Implementation plan

| Step | Output |
|---|---|
| D0 | G0 contract conformance, inventory provider capabilities and source-policy metadata |
| D1 | Instrument/alias/provider mapping and synthetic discovery fixture |
| D2 | Documented Upstox EOD/quote adapter, HTTP fixtures, rate/backoff and local smoke entrypoint |
| D3 | Corporate/fundamental/action/news observations and parser fixtures |
| D4 | AMFI/NAV, filings, macro/benchmark and commodity imports; capabilities and missing-data behavior |
| D5 | Reproducible artifact/snapshot pipeline, incremental sync, status/coverage and optional marks adapter |
| D6 | Data contract suite, documentation, handoff and integration review |

### Acceptance matrix

- DATA-01: distinguish duplicate symbol across exchange and scheme variants, renamed/delisted instrument, inactive or unknown key.
- DATA-02: valid OHLC series normalizes exactly, invalid units/bounds and malformed payload quarantine; duplicate requests are logically idempotent.
- DATA-03: only as-of-available statement/corporate event exposed to historical replay; revisions retained; unknown publication date visibly flagged.
- DATA-04: missing/suspended market day, stale quote, closed market and latest NAV distinguish nonavailability from zero.
- DATA-05: fund vs ETF vs commodity reference correctly typed, no equity-only NAV or fake candle fields.
- DATA-06: HTTP timeout/429/401/403/404/5xx retry classification, caps, batching, cancellation and deterministic fixture tests.
- DATA-07: unauthorized source/destination rejects before network/egress; secrets redacted in errors and logs.
- DATA-08: raw digest and evidence locator resolve from normalized fact; changed source revision creates new snapshot/version.
- DATA-09: all provider contract fixtures and data test commands pass offline; integration adapter imports the exact baseline types.
- DATA-10: owner-local live smoke procedure verifies one entitled instrument and reports actual availability and coverage, or explicitly remains blocked pending credentials/permission. Fixture implementation is still complete for the offline lane.

## Part D. Skills and tooling

Use OpenCode's model picker to confirm the available DeepSeek V4.1 Flash entry and actual free quota. Required: local terminal, editor, Git, Python, pytest, HTTP fixture/mock capability, official docs browsing. Recommended skills: API-contract testing, Python data validation, data pipeline testing, systematic debugging and verification-before-completion. If these are unavailable as named skills, follow the acceptance checklist directly. Optional MCP: primary documentation lookup only. Local test database access uses G0 service contract; no remote DB or financial brokerage MCP.

Deliver handoffs/data/STATUS.md, TEST-RESULTS.md, coverage/capability matrix, migration/contract requests if necessary, provenance if reused code, and final local branch commit. Report explicitly whether live validation is still pending; never conflate synthetic contract checks with real provider coverage.
