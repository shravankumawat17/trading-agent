"""Worker data selection with explicit live authorization and no fixture fallback."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from research_app.contracts import AssetSeries, AssetType, Candle, DatasetSnapshot, DataStatus, ResearchRequest
from research_app.ingestion.artifacts import LocalArtifactStore
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.normalization import json_loads_strict
from research_app.ingestion.pipeline import DataPipeline
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.ingestion.upstox import UpstoxAdapter
from research_app.ingestion.upstox_auth import UpstoxAuthManager, load_ignored_env_file
from research_app.observability import METRICS
from research_app.screening.engine import DEFAULT_BUY_FEE_INR

_CATALOG_CACHE: tuple[float, list] | None = None
_CATALOG_TTL_SECONDS = 300.0
_QUOTE_CACHE: dict[str, tuple[float, dict]] = {}
_QUOTE_TTL_SECONDS = 60.0

FEATURED_INDIAN_IDS: tuple[str, ...] = (
    "eq:NSE:INE002A01018",  # Reliance Industries
    "eq:NSE:INE467B01029",  # TCS
    "eq:NSE:INE040A01034",  # HDFC Bank
    "eq:NSE:INE009A01021",  # Infosys
    "eq:NSE:INE090A01021",  # ICICI Bank
    "eq:NSE:INE062A01020",  # State Bank of India
    "eq:NSE:INE397D01024",  # Bharti Airtel
    "eq:NSE:INE154A01025",  # ITC
    "eq:NSE:INE018A01030",  # Larsen & Toubro
    "eq:NSE:INE238A01034",  # Axis Bank
    "eq:NSE:INE237A01028",  # Kotak Mahindra Bank
    "eq:NSE:INE030A01027",  # Hindustan Unilever
    "eq:NSE:INE296A01024",  # Bajaj Finance
    "eq:NSE:INE044A01036",  # Sun Pharma
    "eq:NSE:INE280A01028",  # Titan
    "eq:NSE:INE585B01010",  # Maruti Suzuki
    "eq:NSE:INE752E01010",  # Power Grid
    "eq:NSE:INE021A01026",  # Asian Paints
    "eq:NSE:INE155A01022",  # Tata Motors
    "eq:NSE:INE081A01020",  # Tata Steel
)


def clear_catalog_cache() -> None:
    global _CATALOG_CACHE
    _CATALOG_CACHE = None
    _QUOTE_CACHE.clear()


def cache_stats() -> dict[str, Any]:
    """Return process-local TTL cache status for readiness and observability."""
    now_mono = time.monotonic()
    catalog_valid = _CATALOG_CACHE is not None and (now_mono - _CATALOG_CACHE[0]) < _CATALOG_TTL_SECONDS
    quote_valid = sum(1 for ts, _ in _QUOTE_CACHE.values() if (now_mono - ts) < _QUOTE_TTL_SECONDS)
    return {
        "backend": "in_process_ttl",
        "catalog": {
            "cached": catalog_valid,
            "count": len(_CATALOG_CACHE[1]) if _CATALOG_CACHE is not None else 0,
            "ttl_seconds": _CATALOG_TTL_SECONDS,
        },
        "quotes": {
            "cached_valid": quote_valid,
            "total_entries": len(_QUOTE_CACHE),
            "ttl_seconds": _QUOTE_TTL_SECONDS,
        },
    }


def auth_manager() -> UpstoxAuthManager:
    load_ignored_env_file()
    root = Path(__file__).resolve().parents[4]
    token_path = Path(os.getenv("UPSTOX_TOKEN_STORE") or str(root / ".local" / "upstox" / "token.json"))
    return UpstoxAuthManager(token_store_path=token_path)


def resolve_effective_cutoff(requested_as_of: datetime, *, now: datetime | None = None) -> datetime:
    """Resolve one durable UTC research cutoff for live vs historical requests.

    - Future timestamps (> now + 2m) are rejected.
    - Recent live requests (within 5m of now) advance the effective cutoff to `max(requested_as_of, now)`.
    - Historical requests preserve `requested_as_of` exactly.
    """
    now_utc = (now or datetime.now(UTC)).astimezone(UTC)
    req_utc = requested_as_of.astimezone(UTC)
    if req_utc > now_utc + timedelta(minutes=2):
        raise ValueError("Requested as_of timestamp cannot be in the future")
    if req_utc >= now_utc - timedelta(minutes=5):
        return max(req_utc, now_utc)
    return req_utc


async def upstox_snapshot_with_meta(
    request: ResearchRequest,
    adapter: UpstoxAdapter,
    *,
    effective_cutoff: datetime | None = None,
) -> tuple[DatasetSnapshot, dict[str, Any]]:
    """Acquire named instruments and return `(DatasetSnapshot, acquisition_meta)`."""
    supported = {AssetType.EQUITY, AssetType.ETF, AssetType.COMMODITY_ETF}
    if not set(request.asset_types).issubset(supported):
        raise ValueError("Upstox snapshot does not support fund NAV; select a configured fund provider")
    if request.sectors:
        raise ValueError("Sector filtering is not supported by this Upstox snapshot implementation")
    master = await adapter.instruments(request.as_of)
    if master.status not in {DataStatus.OK, DataStatus.PARTIAL} or not master.instruments:
        raise ValueError(f"Upstox instrument acquisition unavailable: {master.error or master.status.value}")
    wanted = set(request.instrument_ids) - set(request.excluded_instruments)
    instruments = [
        i
        for i in master.instruments
        if i.asset_type in request.asset_types
        and i.instrument_id not in request.excluded_instruments
        and (not request.instrument_ids or i.instrument_id in wanted)
    ]
    if wanted and {i.instrument_id for i in instruments} != wanted:
        raise ValueError("Requested Upstox identities are missing or unsupported")
    if not instruments:
        raise ValueError("No instruments match the requested universe")
    quotes = await adapter.quotes(instruments, request.as_of)
    if quotes.status not in {DataStatus.OK, DataStatus.PARTIAL}:
        raise ValueError(f"Upstox quotes unavailable: {quotes.error or quotes.status.value}")
    # Broad discovery screens the complete requested cash universe using batched quotes.
    # Stage 1 bounded history selection uses measurable criteria: explicit user selection,
    # featured liquid cash names, quote freshness, and affordable capital headroom.
    prices = {o.instrument_id: o for o in quotes.observations if o.kind == "quote"}
    featured_rank = {iid: idx for idx, iid in enumerate(FEATURED_INDIAN_IDS)}
    affordable = [
        i
        for i in instruments
        if i.active
        and i.instrument_id in prices
        and prices[i.instrument_id].status == DataStatus.OK
        and "OBSERVED_AT_RETRIEVAL_FALLBACK" not in (prices[i.instrument_id].quality_flags or [])
        and prices[i.instrument_id].value is not None
        and prices[i.instrument_id].value * i.lot_size + DEFAULT_BUY_FEE_INR <= request.capital_inr
    ]
    shortlisted = sorted(
        affordable,
        key=lambda i: (
            0 if i.instrument_id in wanted else 1,
            0 if i.instrument_id in featured_rank else 1,
            featured_rank.get(i.instrument_id, 9999),
            -prices[i.instrument_id].observed_at.timestamp(),
            float(prices[i.instrument_id].value * i.lot_size),
            i.instrument_id,
        ),
    )[:20]
    resolved_cutoff = (
        effective_cutoff.astimezone(UTC) if effective_cutoff is not None else resolve_effective_cutoff(request.as_of)
    )
    hist_start = resolved_cutoff - timedelta(days=365)
    window_label = f"{hist_start.date().isoformat()}..{resolved_cutoff.date().isoformat()}"
    observations = []
    history_failures: list[dict[str, str]] = []
    for instrument in shortlisted:
        history = await adapter.history(instrument, hist_start, resolved_cutoff, "days/1")
        if history.status in {DataStatus.OK, DataStatus.PARTIAL}:
            observations.extend(history.observations)
        if history.status != DataStatus.OK:
            history_failures.append(
                {
                    "instrument_id": instrument.instrument_id,
                    "window": window_label,
                    "outcome": history.status.value,
                    "error_category": "HISTORY_PARTIAL"
                    if history.status == DataStatus.PARTIAL
                    else "HISTORY_UNAVAILABLE",
                    "disposition": "reduced_coverage_quote_fee_only" if history.status != DataStatus.OK else "full",
                }
            )
    observations.extend(quotes.observations)
    # Never allow facts observed or published after the effective cutoff into research.
    observations = [
        o
        for o in observations
        if o.available_at is not None and o.available_at <= resolved_cutoff and o.observed_at <= resolved_cutoff
    ]
    if not observations:
        raise ValueError("No Upstox observations available at the requested cutoff")
    digest = hashlib.sha256("".join(sorted(o.evidence.digest for o in observations)).encode()).hexdigest()
    snapshot = DatasetSnapshot(
        snapshot_id=f"upstox:{digest[:16]}",
        as_of=resolved_cutoff,
        requested_as_of=request.as_of,
        digest=digest,
        instruments=instruments,
        observations=observations,
        synthetic=False,
    )
    client = getattr(adapter, "client", None)
    usage = (
        client.usage_summary()
        if client is not None and hasattr(client, "usage_summary")
        else {
            "attempts": 2 + len(shortlisted),
            "succeeded": 2 + len(shortlisted) - len(history_failures),
            "throttled": 0,
            "timed_out": 0,
            "failed": len(history_failures),
            "retries": 0,
        }
    )
    meta = {
        "provider": "upstox",
        "history_window": window_label,
        "shortlisted_count": len(shortlisted),
        "provider_usage": usage,
        "history_failures": history_failures,
    }
    return snapshot, meta


async def upstox_snapshot(request: ResearchRequest, adapter: UpstoxAdapter) -> DatasetSnapshot:
    """Acquire named instruments. Unsupported universes fail explicitly."""
    snap, _ = await upstox_snapshot_with_meta(request, adapter)
    return snap


def worker_snapshot_with_meta(
    request: ResearchRequest,
    fixture_data,
    *,
    effective_cutoff: datetime | None = None,
    before_request: Any = None,
) -> tuple[DatasetSnapshot, dict[str, Any]]:
    load_ignored_env_file()
    provider = os.getenv("DATA_PROVIDER", "synthetic")
    if provider == "synthetic":
        snap = fixture_data.snapshot(request)
        if effective_cutoff is not None:
            snap = snap.model_copy(update={"as_of": effective_cutoff.astimezone(UTC), "requested_as_of": request.as_of})
        return snap, {
            "provider": "synthetic",
            "history_window": "fixture_only",
            "shortlisted_count": 0,
            "provider_usage": {
                "attempts": 0,
                "succeeded": 0,
                "throttled": 0,
                "timed_out": 0,
                "failed": 0,
                "retries": 0,
            },
            "history_failures": [],
        }
    if provider != "upstox":
        raise ValueError("Unsupported DATA_PROVIDER")

    async def acquire():
        async with market_adapter(before_request=before_request) as adapter:
            return await upstox_snapshot_with_meta(request, adapter, effective_cutoff=effective_cutoff)

    return asyncio.run(acquire())


def worker_snapshot(request: ResearchRequest, fixture_data) -> DatasetSnapshot:
    snap, _ = worker_snapshot_with_meta(request, fixture_data)
    return snap


@asynccontextmanager
async def market_adapter(*, before_request: Any = None):
    load_ignored_env_file()
    if os.getenv("UPSTOX_OWNER_CONSENT") != "1":
        raise ValueError("Upstox acquisition requires UPSTOX_OWNER_CONSENT=1")
    manager = auth_manager()
    if not manager.get_active_token():
        raise ValueError("Upstox authorization required")
    root = Path(__file__).resolve().parents[4]
    client = ProviderHTTPClient(
        policy=UPSTOX_POLICY,
        token_provider=manager.get_active_token,
        timeout_seconds=15.0,
        max_attempts=2,
        before_request=before_request,
    )
    adapter = UpstoxAdapter(client, pipeline=DataPipeline(LocalArtifactStore(root / ".local" / "upstox" / "artifacts")))
    try:
        yield adapter
    finally:
        await adapter.aclose()


async def market_catalog(adapter):
    global _CATALOG_CACHE
    # Only cache when using the real UpstoxAdapter so test mock adapters never leak across tests.
    use_cache = isinstance(adapter, UpstoxAdapter)
    now_mono = time.monotonic()
    if use_cache and _CATALOG_CACHE is not None and now_mono - _CATALOG_CACHE[0] < _CATALOG_TTL_SECONDS:
        METRICS.inc("cache.catalog.hit")
        return _CATALOG_CACHE[1]
    METRICS.inc("cache.catalog.miss")
    result = await adapter.instruments(datetime.now(UTC))
    if result.status not in {DataStatus.OK, DataStatus.PARTIAL} or not result.instruments:
        raise ValueError(f"Upstox instrument catalog unavailable: {result.error or result.status.value}")
    if use_cache:
        _CATALOG_CACHE = (now_mono, result.instruments)
    return result.instruments


def catalog():
    async def acquire():
        async with market_adapter() as adapter:
            return await market_catalog(adapter)

    return asyncio.run(acquire())


def current_quotes(instrument_ids):
    async def acquire():
        async with market_adapter() as adapter:
            instruments = [i for i in await market_catalog(adapter) if i.instrument_id in instrument_ids]
            if len(instruments) != len(set(instrument_ids)):
                raise ValueError("Unknown portfolio instrument")
            result = await adapter.quotes(instruments, datetime.now(UTC))
            if result.status not in {DataStatus.OK, DataStatus.PARTIAL}:
                raise ValueError("Upstox marks unavailable")
            return result.observations

    return asyncio.run(acquire())


def asset_series(instrument_id):
    async def acquire():
        async with market_adapter() as adapter:
            instrument = next((i for i in await market_catalog(adapter) if i.instrument_id == instrument_id), None)
            if instrument is None:
                return None
            now = datetime.now(UTC)
            result = await adapter.history(instrument, now - timedelta(days=365), now, "days/1")
            if result.status not in {DataStatus.OK, DataStatus.PARTIAL}:
                raise ValueError("Upstox chart history unavailable")
            from research_app.ingestion.parsers import parse_upstox_candles

            candles = {}
            for artifact_id in result.artifact_ids:
                raw = adapter.pipeline.artifacts.get(artifact_id, "owner_display")
                payload = json_loads_strict(raw)
                if not isinstance(payload.get("data"), dict) or "candles" not in payload["data"]:
                    continue
                parsed = parse_upstox_candles(
                    payload,
                    instrument_id=instrument_id,
                    interval="days/1",
                    source_url="https://api.upstox.com/v3/historical-candle",
                    retrieved_at=now,
                    newest_first=None,
                )
                for bar in parsed.records:
                    if bar.period_end <= now:
                        candles[bar.timestamp] = Candle(
                            timestamp=bar.timestamp,
                            open=bar.open,
                            high=bar.high,
                            low=bar.low,
                            close=bar.close,
                            volume=bar.volume,
                        )
            return AssetSeries(
                instrument_id=instrument_id,
                as_of=now,
                series_type="candles",
                candles=sorted(candles.values(), key=lambda c: c.timestamp),
                synthetic=False,
            )

    return asyncio.run(acquire())


def live_quotes_with_observations(instrument_ids: list[str]) -> tuple[dict[str, dict], list]:
    """Fetch and briefly cache live Upstox quotes plus raw SourceObservations with real EvidenceRefs."""
    now_mono = time.monotonic()
    result_map: dict[str, dict] = {}
    missing_ids: list[str] = []
    for iid in instrument_ids:
        cached = _QUOTE_CACHE.get(iid)
        if cached is not None and now_mono - cached[0] < _QUOTE_TTL_SECONDS:
            METRICS.inc("cache.quote.hit")
            result_map[iid] = cached[1]
        else:
            METRICS.inc("cache.quote.miss")
            missing_ids.append(iid)

    observations_out: list = []

    if not missing_ids:
        return result_map, observations_out

    async def acquire():
        async with market_adapter() as adapter:
            all_insts = await market_catalog(adapter)
            by_id = {i.instrument_id: i for i in all_insts}
            targets = [by_id[iid] for iid in missing_ids if iid in by_id]
            if not targets:
                return
            now = datetime.now(UTC)
            res = await adapter.quotes(targets[:500], now)
            observations_out.extend(res.observations)
            for obs in res.observations:
                if obs.kind != "quote" or obs.value is None:
                    continue
                entry = {
                    "latest_price_inr": str(obs.value),
                    "status": obs.status.value,
                    "quote_status": "current" if obs.status.value == "ok" else obs.status.value,
                    "observed_at": obs.observed_at.isoformat(),
                    "change_label": "—",
                    "change_dir": "flat",
                    "evidence_id": obs.evidence.evidence_id if obs.evidence else None,
                    "evidence_ref": obs.evidence.model_dump(mode="json") if obs.evidence else None,
                    "source_id": obs.evidence.source_id if obs.evidence else "upstox",
                }
                _QUOTE_CACHE[obs.instrument_id] = (time.monotonic(), entry)
                result_map[obs.instrument_id] = entry

    try:
        asyncio.run(acquire())
    except (OSError, ValueError, RuntimeError) as exc:
        # Preserve already-cached quotes; unquoted instruments remain explicit ("missing")
        logging.getLogger(__name__).warning("Live quote batch partially unavailable: %s", exc)
    return result_map, observations_out


def live_quotes_map(instrument_ids: list[str]) -> dict[str, dict]:
    """Fetch and briefly cache live Upstox quotes for a small page of instrument IDs."""
    quotes, _ = live_quotes_with_observations(instrument_ids)
    return quotes


def match_instruments_for_text(query_text: str, limit: int = 8) -> list:
    """Resolve Indian stocks mentioned in free-text chat, or fall back to NSE leaders."""
    all_insts = catalog()
    by_id = {i.instrument_id: i for i in all_insts}
    tokens = [t.strip(".,?!:;()[]\"'").lower() for t in query_text.split() if len(t.strip(".,?!:;()[]\"'")) >= 3]
    stop = {
        "the",
        "and",
        "for",
        "with",
        "what",
        "which",
        "are",
        "nse",
        "bse",
        "stock",
        "stocks",
        "share",
        "shares",
        "india",
        "indian",
        "invest",
        "investment",
        "should",
        "buy",
        "sell",
        "inr",
        "rupees",
        "month",
        "months",
        "year",
        "years",
        "today",
        "live",
        "current",
        "analyze",
        "compare",
        "price",
        "market",
        "about",
        "tell",
        "please",
        "give",
        "best",
        "good",
        "key",
        "risk",
        "risks",
        "moderate",
        "high",
        "low",
        "budget",
    }
    keywords = [t for t in tokens if t not in stop]
    featured_rank = {fid: idx for idx, fid in enumerate(FEATURED_INDIAN_IDS)}
    scored: list[tuple[int, int, int, str, object]] = []
    if keywords:
        for inst in all_insts:
            sym = (inst.symbol or "").lower()
            name_lower = inst.name.lower()
            hay = f"{inst.instrument_id.lower()} {sym} {name_lower}"
            if not any(kw in hay for kw in keywords):
                continue
            name_words = set(name_lower.split())
            if sym in keywords or inst.instrument_id.lower() in keywords:
                score = 0
            elif inst.instrument_id in featured_rank:
                score = 1
            elif any(kw in name_words for kw in keywords):
                score = 2
            else:
                score = 3
            scored.append(
                (
                    score,
                    featured_rank.get(inst.instrument_id, 999999),
                    0 if ":NSE:" in inst.instrument_id else 1,
                    inst.instrument_id,
                    inst,
                )
            )
    scored.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    matched: list = []
    seen: set[str] = set()
    for _, _, _, _, inst in scored:
        if inst.instrument_id not in seen:
            matched.append(inst)
            seen.add(inst.instrument_id)
        if len(matched) >= limit:
            break
    if not matched:
        for fid in FEATURED_INDIAN_IDS:
            if fid in by_id and fid not in seen:
                matched.append(by_id[fid])
                seen.add(fid)
            if len(matched) >= limit:
                break
    return matched
