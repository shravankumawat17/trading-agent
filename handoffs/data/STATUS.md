# DATA lane handoff status

- **Lane:** DATA (D0–D6, DATA-01–DATA-10)
- **Branch / worktree:** `lane/data` at `C:/Users/shrav/.codex/worktrees/stock-g0-data/stock-predictor`
- **Baseline:** `g0-contract-v1` tag, contract version `1.0.0`, base commit `9e43a201b05dc63a892c67678582addb84ea55d3`
- **Harness / model:** OpenCode, DeepSeek V4.1 Flash (`deepseek-v4.1-flash-free` free entry); no billed/paid fallback configured or used. The free quota hit one `FreeUsageLimitError` during parallel build; work resumed manually with the same free entry.
- **Contract version used:** `1.0.0` (frozen G0 `research_app.contracts` / `research_app.protocols` imported unchanged)
- **Scope:** only `backend/src/research_app/{ingestion,instruments}/`, `backend/tests/data/`, `handoffs/data/`. No edits to shared contracts, root `fixtures/`, lockfiles, migrations, routes or other worktrees.
- **Live validation:** **PENDING** (owner-local consented execution required; no owner credentials used during coding).

## D0–D6 checklist

| Step | Status | Evidence |
|---|---|---|
| D0 G0 contract conformance, capability/source-policy inventory | Done | `ingestion/rights.py` (`SOURCE_POLICIES`, `capability_matrix()`, `policy_summary()`), `ingestion/errors.py`; tests `test_rights_policy_capability_matrix_and_manual_import_restrictions`, `test_adapter_implements_exact_baseline_protocol_types` |
| D1 Instrument/alias/provider mapping + synthetic discovery fixture | Done | `instruments/registry.py`, `instruments/adapters/upstox.py`; `test_instrument_identity.py` (cross-exchange duplicate symbol, aliases/renames/delisting, scheme plan/option variants, quarantine of provider rows) |
| D2 Documented Upstox EOD/quote adapter, HTTP fixtures, rate/backoff, local smoke entrypoint | Done (offline) | `ingestion/upstox.py`, `ingestion/http.py`, `ingestion/candles.py`, `ingestion/smoke.py`; `test_http_adapter_rights.py` uses `httpx.MockTransport` only |
| D3 Corporate/fundamental/action/news observations and parser fixtures | Done | `ingestion/parsers/upstox.py` (candles, quotes, income statement, key ratios, corporate actions, news); `test_parsers_pipeline.py` |
| D4 AMFI/NAV, filings, macro/benchmark/commodity manual imports + missing-data behavior | Done | `ingestion/parsers/manual.py`, `ingestion/manual.py`, `ingestion/rights.py`, `instruments/calendar.py`; `test_parsers_pipeline.py`, `test_calendar_marks.py` |
| D5 Reproducible artifact/snapshot pipeline, incremental sync, status/coverage, optional marks | Done | `ingestion/artifacts.py`, `ingestion/pipeline.py`, `ingestion/marks.py`; `test_parsers_pipeline.py`, `test_calendar_marks.py` |
| D6 Data contract suite, documentation, handoff, integration review | Done | `backend/tests/data/` (41 DATA tests), handoff files, offline commands green |

## Acceptance matrix status

| ID | Status | Notes |
|---|---|---|
| DATA-01 | Done | Duplicate symbol across exchanges requires exchange; renamed aliases keep validity windows; suspended/delisted/inactive/unknown keys typed; fund plan/option variants distinct. |
| DATA-02 | Done | Exact Decimal OHLC normalization, bounds/volume/time checks quarantine bad rows; duplicate request is logical no-op (same content-addressed artifact, no new observations/revisions). |
| DATA-03 | Done | Statement/corporate-action facts expose only when `available_at <= as_of` and `retrieved_at <= as_of`; unknown publication dates flagged and excluded from replay; changed source creates revision 2 with history retained. |
| DATA-04 | Done | Calendar reports missing/suspended/holiday/weekend/pre-open/closed; quote freshness labels stale/closed; latest NAV distinguishes missing/stale from zero; `MarkTracker` keeps stale marks across disconnect/reconnect. |
| DATA-05 | Done | Fund NAV (`kind="nav"`), ETF exchange quotes (`kind="quote"`), commodity reference (`kind="commodity_reference"` / `reference:` ids) are separately typed; no equity-only NAV or fake candle fields. |
| DATA-06 | Done | Timeout/429/401/403/404/5xx classification, rolling-window limiter (50/s, 500/min, 2000/30min), Retry-After honoring, bounded attempts/backoff, 500-key quote batch cap, 30-key news cap, cancellation before egress, history date-window chunking. |
| DATA-07 | Done | Source policy and host allow-list enforced before token access/HTTP; manual-only sources reject network egress; destination checks (`local_storage`, `local_model`, `hosted_model`, `owner_display`, `export`) fail closed; artifact rights intersect; secrets redacted from errors and smoke output. |
| DATA-08 | Done | Raw bytes content-addressed `sha256:<digest>`; evidence id resolves to artifact digest/locator; normalized artifact bundle stored; changed source value creates revision 2 and new snapshot digest/version, old revision kept. |
| DATA-09 | Done (offline) | 41 DATA tests + G0 baseline suite pass offline with mock transport; adapter imported via exact `research_app.contracts` / `research_app.protocols` types. |
| DATA-10 | **Blocked pending owner credentials/consent** | `python -m research_app.ingestion.smoke --instrument <id> --owner-consent` performs one consented live read using `UPSTOX_ANALYTICS_TOKEN`; without consent/token it returns a typed blocked outcome and makes zero network calls. Live run not performed. |

## Verified source decisions (checked 2026-12-23)

- **Upstox read-only Analytics Token API:** documented endpoints implemented only for instruments JSON, v3 historical candles, v2 market-quote quotes, v2 fundamentals income-statement/key-ratios/corporate-actions, and v2 news. Rate limits configured at 50/s, 500/min, 2,000/30min. Historical span maxima chunked (1 month for 1–15 minute bars, 1 quarter for longer minutes/hours, 1 decade for days). Private usage policy permits local storage/private analysis/local ML; redistribution, sharing with other users, export, and hosted-model processing are disabled (`hosted_model=False`, `export=False`). Fund `nav`/`fund_terms`, filings, macro, benchmark, commodity reference are explicitly unsupported by this adapter.
- **AMFI NAV:** manual owner import only; no automated download/bulk retention; 90-day historical request window validated only as a helper for owner-side selection; NAV is published EOD value, not a live price; local storage/local model/owner display allowed, hosted/export denied.
- **Filings / NSE / RBI / MoSPI / NSE Index / commodity reference / owner-attested:** manual import only with automation disabled. NSE terms page timed out during verification, so NSE website automation stays disabled and only owner-authorized manual extracts are accepted. Reference series use non-investable `macro:` / `benchmark:` / `reference:` namespaces.
- **No NSE scraping, no undocumented endpoints, no paid calls, no broker orders, no live payloads in repo/logs/prompts.**

## Commands verified

```text
uv run --project backend pytest -q
52 passed, 1 skipped, 1 warning in 1.31s
# skipped: backend/tests/db/test_postgres_foundation.py (TEST_DATABASE_URL required for live PostgreSQL integration)

uv run --project backend ruff check backend/src backend/tests backend/migrations
All checks passed!

uv run --project backend ruff format --check backend/src backend/tests backend/migrations
56 files already formatted
```

## Blockers and exact resume actions

1. **DATA-10 live smoke (pending, not a code blocker):** owner must run locally with their own Analytics Token and explicit consent:
   `$env:UPSTOX_ANALYTICS_TOKEN="<owner-local-token>"; uv run --project backend python -m research_app.ingestion.smoke --instrument eq:NSE:<ISIN> --owner-consent`
   This writes only redacted availability/coverage JSON (no raw payloads). Do not commit the token or output containing account data.
2. **NSE terms verification:** automated NSE access remains disabled; if the owner later wants automated official imports, re-verify current NSE terms and submit a CORE-reviewed policy update before enabling network acquisition.
3. **Fundamental publication timestamps:** Upstox income-statement responses omit filing timestamps; facts are flagged `PUBLICATION_TIME_UNKNOWN` and excluded from historical replay until an authorized filing import supplies availability. Resolve via owner-authorized filing/statement import including `published_at`.
4. **Live provider coverage differences:** actual per-instrument Upstox history/entitlement coverage is unverified until DATA-10 runs. Offline fixtures must not be read as live coverage.

## Handoff files

- `handoffs/data/STATUS.md` (this file)
- `handoffs/data/TEST-RESULTS.md`
- `handoffs/data/CAPABILITY-MATRIX.md`
- `handoffs/data/CONTRACT-REQUESTS.md`
- `handoffs/data/THIRD-PARTY.md`
- Implementation commit: `db5303380bf1114741ce9be341c309b27b4d267f` (`feat(data): implement DATA lane ingestion, identity, rights and tests`, branch `lane/data`). The final branch head is the docs commit immediately following it that records this SHA.
