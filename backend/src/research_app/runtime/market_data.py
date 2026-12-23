"""Worker data selection with explicit live authorization and no fixture fallback."""

from __future__ import annotations

import asyncio
import hashlib
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from research_app.contracts import AssetSeries, AssetType, Candle, DatasetSnapshot, DataStatus, ResearchRequest
from research_app.ingestion.artifacts import LocalArtifactStore
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.normalization import json_loads_strict
from research_app.ingestion.pipeline import DataPipeline
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.ingestion.upstox import UpstoxAdapter
from research_app.ingestion.upstox_auth import UpstoxAuthManager, load_ignored_env_file
from research_app.screening.engine import DEFAULT_BUY_FEE_INR

_CATALOG_CACHE: tuple[float, list] | None = None
_CATALOG_TTL_SECONDS = 300.0


def clear_catalog_cache() -> None:
    global _CATALOG_CACHE
    _CATALOG_CACHE = None


def auth_manager() -> UpstoxAuthManager:
    load_ignored_env_file()
    root = Path(__file__).resolve().parents[4]
    token_path = Path(os.getenv("UPSTOX_TOKEN_STORE") or str(root / ".local" / "upstox" / "token.json"))
    return UpstoxAuthManager(token_store_path=token_path)


async def upstox_snapshot(request: ResearchRequest, adapter: UpstoxAdapter) -> DatasetSnapshot:
    """Acquire named instruments. Unsupported universes fail explicitly."""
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
    # Detailed history is fetched only for the bounded affordable shortlist.
    prices = {o.instrument_id: o for o in quotes.observations if o.kind == "quote"}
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
    shortlisted = sorted(affordable, key=lambda i: i.instrument_id)[:20]
    observations = []
    for instrument in shortlisted:
        history = await adapter.history(instrument, request.as_of - timedelta(days=365), request.as_of, "days/1")
        if history.status not in {DataStatus.OK, DataStatus.PARTIAL}:
            raise ValueError(
                f"Upstox historical data unavailable for {instrument.instrument_id}: {history.error or history.status.value}"
            )
        observations.extend(history.observations)
    observations.extend(quotes.observations)
    # Never allow facts observed or published after the requested cutoff into research.
    observations = [
        o
        for o in observations
        if o.available_at is not None and o.available_at <= request.as_of and o.observed_at <= request.as_of
    ]
    if not observations:
        raise ValueError("No Upstox observations available at the requested cutoff")
    digest = hashlib.sha256("".join(sorted(o.evidence.digest for o in observations)).encode()).hexdigest()
    return DatasetSnapshot(
        snapshot_id=f"upstox:{digest[:16]}",
        as_of=request.as_of,
        digest=digest,
        instruments=instruments,
        observations=observations,
        synthetic=False,
    )


def worker_snapshot(request: ResearchRequest, fixture_data) -> DatasetSnapshot:
    load_ignored_env_file()
    provider = os.getenv("DATA_PROVIDER", "synthetic")
    if provider == "synthetic":
        return fixture_data.snapshot(request)
    if provider != "upstox":
        raise ValueError("Unsupported DATA_PROVIDER")

    async def acquire():
        async with market_adapter() as adapter:
            return await upstox_snapshot(request, adapter)

    return asyncio.run(acquire())


@asynccontextmanager
async def market_adapter():
    load_ignored_env_file()
    if os.getenv("UPSTOX_OWNER_CONSENT") != "1":
        raise ValueError("Upstox acquisition requires UPSTOX_OWNER_CONSENT=1")
    manager = auth_manager()
    if not manager.get_active_token():
        raise ValueError("Upstox authorization required")
    root = Path(__file__).resolve().parents[4]
    client = ProviderHTTPClient(
        policy=UPSTOX_POLICY, token_provider=manager.get_active_token, timeout_seconds=15.0, max_attempts=2
    )
    adapter = UpstoxAdapter(client, pipeline=DataPipeline(LocalArtifactStore(root / ".local" / "upstox" / "artifacts")))
    try:
        yield adapter
    finally:
        await adapter.aclose()


async def market_catalog(adapter):
    global _CATALOG_CACHE
    now_mono = time.monotonic()
    if _CATALOG_CACHE is not None and now_mono - _CATALOG_CACHE[0] < _CATALOG_TTL_SECONDS:
        return _CATALOG_CACHE[1]
    result = await adapter.instruments(datetime.now(UTC))
    if result.status not in {DataStatus.OK, DataStatus.PARTIAL} or not result.instruments:
        raise ValueError(f"Upstox instrument catalog unavailable: {result.error or result.status.value}")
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
