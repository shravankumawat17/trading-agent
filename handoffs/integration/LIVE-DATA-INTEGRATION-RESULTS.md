# Market-data integration — 23 December 2026

## Implemented

- Worker DATA_PROVIDER selection supports synthetic or authorized Upstox acquisition. API and worker use the same persistent ignored OAuth token file, configurable with UPSTOX_TOKEN_STORE. The worker CLI explicitly loads its ignored environment before selecting providers.
- Broad cash-equity/ETF discovery resolves the provider instrument catalog, applies category and user exclusions, obtains quotes using the adapter's batching/rate-limiting, and screens affordability. Daily history is fetched for at most 20 affordable instruments in canonical-ID order. Explicit requested IDs are supported. Sector classification and mutual-fund NAV acquisition are still unsupported in this Upstox path and fail explicitly.
- Daily charts acquire source OHLC history and reconstruct actual open/high/low/close/volume from stored raw artifacts. Candle closes are never substituted for all OHLC fields. Both ascending and descending provider candle responses retain original source locators. Quotes keyed by exchange/symbol are resolved through instrument_token when present.
- Portfolio summary fetches current provider quotes for ledger instruments, persists dated marks to PostgreSQL and calls the existing FIFO valuation kernel. Missing/stale marks return unavailable valuation rather than silently treating cost basis as current price. Integrated UI uses backend instrument identities and distinguishes provider marks from synthetic examples.
- Worker snapshots feed actual screening/quant, verifier and report publication. Long snapshot acquisition renews its task lease. Historical candles cannot substitute for a missing mandatory quote. Source evidence preserves its synthetic/live provenance.
- Frontend research uses a current cutoff in integrated mode. Demo presets keep their fixed cutoff. Charts, instrument navigation and portfolio selectors consume the backend catalog. Existing synthetic comparison content remains confined to demo mode where adjusted.
- Generated TypeScript was regenerated from checked-in OpenAPI. The prior missing Upstox endpoint declarations were actual schema drift, not just CRLF. check:api now exits zero.

## Executed verification

| Check | Result |
|---|---|
| Fresh PostgreSQL migrations plus complete backend suite via infra/postgres-local.ps1 -Action TestAll -Port 55432 | 93 passed, one existing Starlette deprecation warning |
| Additional PostgreSQL regression for missing live portfolio mark | 1 passed |
| Offline integration, DATA and QUANT suites | 72 passed, one existing warning |
| Backend lint on modified files | Passed |
| Frontend typecheck and lint | Passed |
| Regenerate API client then npm run check:api | Passed |
| Frontend node tests | 3 passed |
| Frozen production frontend build (webpack) | Passed |
| Browser → Next.js proxy → FastAPI → PostgreSQL → research worker → Upstox adapter → report | Passed with explicitly mocked upstream HTTP |
| Source OHLC rendered by browser, portfolio value 3700.00 / P&L 70.00, no page errors | Passed with mocked upstream HTTP |
| Existing run survives restart of QA API/worker process | Passed through HTTP after process restart |

The additional mark regression was added after the 93-test full run and executed independently against PostgreSQL. Counts above refer to separate overlapping suites; they must not be summed as unique test coverage.

The QA harness uses the real API, PostgreSQL repositories, queue/worker tick, DATA adapter, QUANT services, verifier and frontend. Only the HTTP transport to Upstox is mocked, and the model is fake. In this harness the API and worker loop share one process; restart stops and restarts both together. This verifies data plumbing and durable state, not real exchange access or autonomous model quality. No authenticated live market request was made.

Concurrent frontend redesign edits arrived in the main checkout during verification. The initial running build became inconsistent. To preserve that work and avoid conflicting .next artifacts, browser QA used a frozen copy at .local/market-qa-frontend, linked to installed dependencies. Turbopack rejects that dependency junction, so the frozen build used webpack. Earlier normal-project Turbopack compilation also passed. The normal startup command currently emits a Next.js standalone-output warning; QA used next start successfully. No deployment qualification was attempted.

## Evidence

- market-data-qa/results.json — five actual browser/API assertions, run ID and report outcome.
- market-data-qa/research.png, chart.png, portfolio.png — actual 1440px browser captures with mocked source data.
- market-data-qa/frontend-source-hashes.json — frozen frontend source hashes, because the owner has concurrent UI edits.
- backend/tests/integration/test_worker_upstox_wiring.py — provider dispatch, broad acquisition, OHLC, callback escaping and descending-order regressions.
- backend/tests/db/test_upstox_portfolio_marks.py — missing-mark valuation regression on PostgreSQL.
- backend/tests/integration/upstox_flow_harness.py and verify_upstox_browser.py — reproducible local QA harness and browser driver. The harness is test-only and must never be advertised as a live source.

## Live activation and remaining limits

At verification, auth_manager.status() reported authorization_required and there was no active access token. A live exchange-to-report acceptance test is therefore BLOCKED by manual owner authorization. A connected-settings badge alone cannot certify live research.

After rotating the previously shared secret, complete the existing Upstox login in Settings using the registered callback. Configure both API and worker with DATA_PROVIDER=upstox, UPSTOX_OWNER_CONSENT=1, SEED_GOLDEN_FIXTURE=0, the same DATABASE_URL and the same UPSTOX_TOKEN_STORE if they run from different worktrees. UPSTOX_ENV_FILE can select the owner's ignored configuration. MODEL_PROVIDER=fake remains suitable to verify live data without hosted inference charges. Start migrations, API and worker using the existing repair handoff commands, then start the frontend with BACKEND_URL targeting that API. No secrets should enter browser code or tracked files.

Live mutual-fund/commodity-fund NAV, sector classification and full fundamental/news research still require appropriate additional sources. Broad screening currently uses transparent deterministic rules; its history subset is bounded and selected by canonical ID, not a validated expected-return model. Portfolio marks require fresh quotes for all referenced ledger instruments. Current catalog entries may show quote unavailable until quoted/researched. Full universe latency under real rate limits, real OAuth access and current provider entitlement remain unmeasured.

Changes are local and uncommitted alongside the owner's concurrent frontend work. Temporary QA HTTP services were stopped after verification; isolated synthetic test databases and ignored QA build artifacts are retained for reproducibility. No push, deployment, paid inference, brokerage order or authenticated live Upstox request was performed.
