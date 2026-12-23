# DATA lane capability and coverage matrix

Policy version: `2026-12-23` (verified 2026-12-23). Generated from `research_app.ingestion.rights.capability_matrix()` and `policy_summary()`.

## Source × capability state

States: `supported`, `partial`, `manual_import_only`, `unsupported`, `blocked`.

| capability | amfi | commodity_reference | filings_manual | mospi | nse_index | owner_attested | rbi_dbie | synthetic | upstox |
|---|---|---|---|---|---|---|---|---|---|
| instruments | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | partial |
| history | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | supported |
| quotes | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | supported |
| corporate_actions | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | supported |
| fundamentals | unsupported | unsupported | manual_import_only | unsupported | unsupported | unsupported | unsupported | supported | partial |
| fund_terms | unsupported | unsupported | unsupported | unsupported | unsupported | manual_import_only | unsupported | supported | unsupported |
| filings | unsupported | unsupported | manual_import_only | unsupported | unsupported | manual_import_only | unsupported | supported | unsupported |
| news | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | partial |
| benchmark | unsupported | unsupported | unsupported | unsupported | manual_import_only | manual_import_only | manual_import_only | supported | unsupported |
| macro | unsupported | unsupported | unsupported | manual_import_only | unsupported | manual_import_only | manual_import_only | supported | unsupported |
| nav | manual_import_only | unsupported | unsupported | unsupported | unsupported | unsupported | unsupported | supported | unsupported |
| commodity_reference | unsupported | manual_import_only | unsupported | unsupported | unsupported | manual_import_only | unsupported | supported | unsupported |

`synthetic` is test-only fixture coverage and never represents live market coverage.

## Acquisition and rights summary

| Source | Method | Automation | Local storage | Local model | Hosted model | Owner display | Export | Terms status |
|---|---|---|---|---|---|---|---|---|
| `upstox` | documented_api | yes (allow-listed hosts only) | yes | yes | no | yes | no | verified against official docs 2026-12-23 |
| `amfi` | manual_import | no | yes | yes | no | yes | no | manual owner import only |
| `filings_manual` | manual_import | no | yes | no (pending filing-specific model permission) | no | yes | no | manual owner import only; NSE terms page timed out, no scraping |
| `rbi_dbie` | manual_import | no | yes | yes | no | yes | no | manual owner import only |
| `mospi` | manual_import | no | yes | yes | no | yes | no | manual owner import only |
| `nse_index` | manual_import | no | yes | yes | no | yes | no | manual owner import only; no scraping |
| `commodity_reference` | manual_import | no | yes | yes | no | yes | no | owner-attested manual import |
| `owner_attested` | manual_import | no | yes | yes | no | yes | no | owner attestation required |
| `synthetic` | synthetic | n/a (no network) | yes | yes | no | yes | no | test-only |

Destination scope is enforced fail-closed by `ingestion.rights.check_destination`, `ingestion.rights.enforce_acquisition`, and `ingestion.artifacts` (`LocalArtifactStore` / `MemoryArtifactStore`), including narrowing stored rights to the intersection on duplicate content.

## Upstox documented endpoints implemented

- `GET https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz` (BOD instrument master)
- `GET https://api.upstox.com/v3/historical-candle/{instrument_key}/{unit}/{interval}/{to_date}/{from_date}`
- `GET https://api.upstox.com/v2/market-quote/quotes?instrument_key={keys}`
- `GET https://api.upstox.com/v2/fundamentals/{isin}/income-statement?type={type}&time_period={time_period}&fs=true`
- `GET https://api.upstox.com/v2/fundamentals/{isin}/key-ratios`
- `GET https://api.upstox.com/v2/fundamentals/{isin}/corporate-actions`
- `GET https://api.upstox.com/v2/news?category=instrument_keys&instrument_keys={keys}&page_number={page}&page_size={size}`

Configured Upstox request limits: 50/s, 500/min, 2,000/30 min (all enforced together as rolling windows), max 3 attempts with bounded exponential backoff and jitter, `Retry-After` capped at 120 s, timeout 10 s default (15 s smoke), response size cap 25 MiB, 500 keys per quote batch, 30 keys per news batch, news pages 1–100, history span chunking (1 month for 1–15 minute bars; 1 quarter for longer minute/hour bars; 1 decade for daily bars).

## Asset-class coverage (offline contract coverage)

| Asset class | Identity | Price history | Quote/mark | NAV/fund terms | Fundamentals/actions/news | Notes |
|---|---|---|---|---|---|---|
| NSE cash equity | Yes (`eq:NSE:<ISIN>`, exchange/segment, aliases) | Yes (Upstox candles) | Yes (batch quotes, freshness) | N/A | Income statement + key ratios + corporate actions + recent news via Upstox; statement facts/filings via manual import | Balance sheet/cash flow/shareholding not implemented in this slice (declared unsupported) |
| ETF | Yes (`eq:NSE:...` with ETF asset type) | Yes | Yes | NAV via AMFI manual crosswalk if mapped | Corporate actions/news via Upstox; facts via manual import | ETF exchange price and fund NAV remain distinct facts |
| Mutual fund scheme | Yes (`mf:<code>:<PLAN>:<OPTION>` preserving plan/option variants) | N/A (typed unsupported at Upstox) | N/A | NAV via AMFI manual import; terms declared unsupported (owner-attested placeholders not parsed into typed fact yet) | N/A | NAV never represented as realtime price |
| Commodity ETF | Yes (curated commodity symbol hints; ETF classification) | Yes | Yes | As ETF | As equity/ETF where applicable | Underlying benchmark separate from vehicle |
| Commodity fund | Yes (fund identity) | N/A | N/A | NAV via AMFI manual import | N/A | No fake candle fields |
| Commodity reference | Non-investable `reference:` series ID | N/A | N/A | N/A | Manual `commodity_reference` series import | Never registered as investable instrument |
| Macro / benchmark | Non-investable `macro:` / `benchmark:` series IDs | N/A | N/A | N/A | Manual series import with release/vintage/units | Missing release time flagged, excluded from replay |

## Acceptance criteria → implementation/test mapping

| Criterion | Implementation | Executable evidence |
|---|---|---|
| DATA-01 identity/alias/status | `instruments/registry.py`, `instruments/adapters/upstox.py` | `test_instrument_identity.py` |
| DATA-02 normalization/quarantine/idempotency | `ingestion/normalization.py`, `ingestion/parsers/*`, `ingestion/records.py`, `ingestion/pipeline.py` | `test_parsers_pipeline.py` candle/quote/idempotency tests |
| DATA-03 point-in-time & revisions | `ingestion/pipeline.py` (`replay_eligibility`, `build_snapshot`, revision store), parsers flags | `test_income_statement_scope_scale_publication_and_point_in_time`, `test_key_ratios_corporate_actions_and_news_parsing`, `test_idempotent_ingestion_and_source_revision_evidence` |
| DATA-04 missing/stale/closed/NAV | `instruments/calendar.py`, `ingestion/marks.py`, `upstox.quotes` freshness labels | `test_calendar_marks.py`, `test_adapter_quotes_batch_cap_500_and_stale_classification` |
| DATA-05 fund vs ETF vs commodity typing | `instruments/registry.py`, `ingestion/parsers/manual.py`, `ingestion/records.py` | `test_fund_plan_option_variants_are_not_collapsed`, `test_amfi_nav_parser_and_manual_import_service`, `test_manual_series_import_groups_capabilities_and_rejects_investable_ids` |
| DATA-06 HTTP reliability | `ingestion/errors.py`, `ingestion/http.py`, `ingestion/candles.py`, `ingestion/upstox.py` | `test_http_adapter_rights.py` client/adapter/batch/chunk/cancel tests |
| DATA-07 rights/destinations/redaction | `ingestion/rights.py`, `ingestion/artifacts.py`, `ingestion/errors.py` | `test_rights_policy_capability_matrix_and_manual_import_restrictions`, `test_http_client_policy_host_and_token_checks_precede_egress`, `test_artifact_store_digest_and_rights_intersection` |
| DATA-08 digest/evidence/revision snapshot | `ingestion/artifacts.py`, `ingestion/pipeline.py` | `test_idempotent_ingestion_and_source_revision_evidence`, `test_financial_facts_and_filings_manual_imports` |
| DATA-09 offline contract suite | `backend/tests/data/` | `pytest -q` (52 passed, 1 skipped) + ruff checks |
| DATA-10 owner-local smoke | `ingestion/smoke.py` | `test_smoke_requires_consent_credentials_and_reports_blocked_outcomes`; live run blocked pending owner token/consent |
