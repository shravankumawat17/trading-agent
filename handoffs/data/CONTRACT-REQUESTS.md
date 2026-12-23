# DATA lane contract requests

Contract baseline used: `g0-contract-v1`, version `1.0.0`. No shared contract, protocol, lockfile, migration or route changes were made by the DATA lane.

## Blocking requests

None. The frozen G0 `ProviderQuery`, `ProviderResult`, `SourceObservation`, `EvidenceRef`, `Rights`, `InstrumentIdentity`, `DatasetSnapshot`, `ArtifactStore`, `MarketDataAdapter` and `FinancialDataAdapter` interfaces were sufficient for the offline implementation.

## Optional non-blocking requests for CORE review

1. **ProviderQuery extra parameters (optional):** `ProviderQuery` currently has `capability`, `as_of`, `instrument_ids`, `start`, `end`, `interval`, `cursor`. The Upstox adapter exposes `fundamentals(time_period=..., statement_type=...)`, `key_ratios()`, `corporate_actions()` and `news(page_number=..., page_size=...)` as typed methods, and `query()` uses defaults for fundamentals/news. If CORE wants all parameterized calls routable through the frozen `FinancialDataAdapter.query()` protocol, add an optional `parameters: dict[str, str] = {}` field to `ProviderQuery` (or explicit `time_period` / `statement_type` / `page_size` fields). This is not required for current behavior.
2. **MarketDataAdapter optional capability methods (optional):** `MarketDataAdapter` requires `instruments`, `history`, `quotes`, `query`; `UpstoxAdapter` additionally implements `corporate_actions`, `fundamentals`, `key_ratios`, `news`, and `aclose`. If other lanes need to invoke those via the protocol rather than the concrete adapter, consider adding them as optional protocol methods or a separate `ResearchDataAdapter` protocol. No runtime change is needed offline.
3. **Rights metadata for filing-derived data (observation only):** `filings_manual` defaults to `local_model=False` until the owner confirms filing-specific model permission. CORE's runtime entitlement layer should allow the owner to grant that flag after attestation. Raw evidence resolution already falls back to `owner_display` when `local_model` is not entitled.

No dependency or migration change is requested: implementation uses already-locked `httpx`, `pydantic`, standard library, and no new database tables.
