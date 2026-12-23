# DATA lane test results

Executed on Windows in `C:/Users/shrav/.codex/worktrees/stock-g0-data/stock-predictor` on 2026-12-23 with `uv 0.13.16` / Python 3.11.9 (`backend/.venv`).

## Commands and observed output

```text
> uv run --project backend pytest -q
..........................................s..........                     [100%]
============================== warnings summary ===============================
backend\.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\Users\shrav\.codex\worktrees\stock-g0-data\stock-predictor\backend\.venv\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
52 passed, 1 skipped, 1 warning in 1.31s

> uv run --project backend pytest -q -rs
...
=========================== short test summary info ============================
SKIPPED [1] backend\tests\db\test_postgres_foundation.py:16: TEST_DATABASE_URL required for live PostgreSQL integration
52 passed, 1 skipped, 1 warning in 1.30s

> uv run --project backend ruff check backend/src backend/tests backend/migrations
All checks passed!

> uv run --project backend ruff format --check backend/src backend/tests backend/migrations
56 files already formatted
```

The one skipped test is the pre-existing G0 PostgreSQL integration test; it requires `TEST_DATABASE_URL` for a local PostgreSQL service and is unrelated to the DATA lane. All DATA tests are offline and pass.

## DATA test inventory (41 tests in `backend/tests/data/`)

### `test_instrument_identity.py` (DATA-01)
- `test_duplicate_symbol_across_exchanges_requires_exchange`
- `test_asset_classification_and_provider_file_quarantine`
- `test_renamed_alias_validity_suspended_and_delisted`
- `test_fund_plan_option_variants_are_not_collapsed`

### `test_parsers_pipeline.py` (DATA-02/03/05/08/09)
- `test_candle_parser_normalizes_exact_decimals_and_period_end`
- `test_candle_parser_quarantines_malformed_and_bounds_errors`
- `test_candle_interval_rules_and_chunking`
- `test_idempotent_ingestion_and_source_revision_evidence` (raw digest/locator resolution, logical idempotency, revision 2 retained, as-of snapshot selection)
- `test_income_statement_scope_scale_publication_and_point_in_time` (as-of replay excludes unknown publication time; revisions retained)
- `test_key_ratios_corporate_actions_and_news_parsing`
- `test_quotes_parser_validates_and_quarantines`
- `test_amfi_nav_parser_and_manual_import_service`
- `test_financial_facts_and_filings_manual_imports` (unit/scale/scope/period, unknown publication flag, owner-display evidence resolution, denied destination)
- `test_manual_series_import_groups_capabilities_and_rejects_investable_ids`
- `test_artifact_store_digest_and_rights_intersection`
- `test_pipeline_cancellation_before_storage`

### `test_http_adapter_rights.py` (DATA-06/07/09/10)
- `test_chunked_and_rate_limiter_rolling_windows`
- `test_http_client_policy_host_and_token_checks_precede_egress`
- `test_http_client_missing_token_cancel_and_response_cap`
- `test_http_client_retries_timeouts_429_and_5xx_with_backoff`
- `test_http_status_classification_table` (9 parametrized cases: 400/401/403/404/408/418/429/500/503)
- `test_http_401_redacts_token_and_does_not_retry`
- `test_redaction_and_retry_after_parsing`
- `test_adapter_instruments_history_quotes_and_failures`
- `test_adapter_history_chunks_and_cancels_without_egress`
- `test_adapter_quotes_batch_cap_500_and_stale_classification`
- `test_rights_policy_capability_matrix_and_manual_import_restrictions`
- `test_smoke_requires_consent_credentials_and_reports_blocked_outcomes`
- `test_adapter_helpers_and_identity_map`
- `test_adapter_implements_exact_baseline_protocol_types` (imports exact G0 `contracts`/`protocols`; no network)

### `test_calendar_marks.py` (DATA-04/05)
- `test_calendar_states_sessions_and_missing_bar_reasons`
- `test_quote_freshness_stale_closed_preopen_suspended_and_future`
- `test_latest_nav_state_never_confuses_missing_with_zero_or_stale`
- `test_mark_tracker_stale_across_disconnect_and_reconnect`

## Test design / safety properties

- All HTTP tests use `httpx.MockTransport` or injected fake callables; no test performs live network I/O.
- Tests use synthetic payloads and canonical synthetic IDs only; no real tokens, holdings, account data or market payloads are present.
- SECRET redaction assertions verify tokens do not appear in exception messages or smoke outcome JSON.
- Provider coverage in tests is **synthetic contract coverage**, not a claim of live Upstox/AMFI coverage.
