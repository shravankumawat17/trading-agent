"""Worker data selection with explicit live authorization and no fixture fallback."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from research_app.contracts import AssetSeries, AssetType, Candle, DatasetSnapshot, DataStatus, InstrumentIdentity, ResearchRequest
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
_CATALOG_TTL_SECONDS = 3600.0
_CATALOG_DISK_TTL_SECONDS = 21600.0
_CATALOG_LOCK = threading.Lock()
_QUOTE_CACHE: dict[str, tuple[float, dict]] = {}
_QUOTE_TTL_SECONDS = 60.0

FEATURED_INDIAN_IDS: tuple[str, ...] = (
    "eq:NSE:INE002A01018",  # Reliance Industries
    "eq:NSE:INE467B01029",  # TCS
    "eq:NSE:INE040A01034",  # HDFC Bank
    "eq:NSE:INE009A01021",  # Infosys
    "eq:NSE:INE155A01022",  # Tata Motors
    "eq:NSE:INE423A01024",  # Adani Enterprises
    "eq:NSE:INE090A01021",  # ICICI Bank
    "eq:NSE:INE062A01020",  # State Bank of India
    "eq:NSE:INE397D01024",  # Bharti Airtel
    "eq:NSE:INE154A01025",  # ITC
    "eq:NSE:INE018A01030",  # Larsen & Toubro
    "eq:NSE:INE742F01042",  # Adani Ports
    "eq:NSE:INE081A01020",  # Tata Steel
    "eq:NSE:INE238A01034",  # Axis Bank
    "eq:NSE:INE237A01028",  # Kotak Mahindra Bank
    "eq:NSE:INE030A01027",  # Hindustan Unilever
    "eq:NSE:INE296A01024",  # Bajaj Finance
    "eq:NSE:INE044A01036",  # Sun Pharma
    "eq:NSE:INE280A01028",  # Titan
    "eq:NSE:INE585B01010",  # Maruti Suzuki
    "eq:NSE:INE752E01010",  # Power Grid
    "eq:NSE:INE021A01026",  # Asian Paints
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


def _catalog_disk_path() -> Path:
    root = Path(__file__).resolve().parents[4]
    return root / ".local" / "upstox" / "catalog_cache.json"


def _load_catalog_from_disk() -> list[InstrumentIdentity] | None:
    path = _catalog_disk_path()
    if not path.is_file():
        return None
    try:
        age = time.time() - path.stat().st_mtime
        if age > _CATALOG_DISK_TTL_SECONDS:
            return None
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list) or not raw:
            return None
        return [InstrumentIdentity.model_validate(item) for item in raw]
    except Exception:  # noqa: BLE001
        return None


def _save_catalog_to_disk(instruments: list) -> None:
    path = _catalog_disk_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = [i.model_dump(mode="json") for i in instruments]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(path)
    except Exception:  # noqa: BLE001
        pass


async def market_catalog(adapter):
    global _CATALOG_CACHE
    # Only cache when using the real UpstoxAdapter so test mock adapters never leak across tests.
    use_cache = isinstance(adapter, UpstoxAdapter)
    now_mono = time.monotonic()
    if use_cache and _CATALOG_CACHE is not None and now_mono - _CATALOG_CACHE[0] < _CATALOG_TTL_SECONDS:
        METRICS.inc("cache.catalog.hit")
        return _CATALOG_CACHE[1]
    if use_cache:
        with _CATALOG_LOCK:
            now_mono = time.monotonic()
            if _CATALOG_CACHE is not None and now_mono - _CATALOG_CACHE[0] < _CATALOG_TTL_SECONDS:
                METRICS.inc("cache.catalog.hit")
                return _CATALOG_CACHE[1]
            disk_items = _load_catalog_from_disk()
            if disk_items is not None:
                METRICS.inc("cache.catalog.disk_hit")
                _CATALOG_CACHE = (now_mono, disk_items)
                return disk_items
    METRICS.inc("cache.catalog.miss")
    result = await adapter.instruments(datetime.now(UTC))
    if result.status not in {DataStatus.OK, DataStatus.PARTIAL} or not result.instruments:
        raise ValueError(f"Upstox instrument catalog unavailable: {result.error or result.status.value}")
    if use_cache:
        with _CATALOG_LOCK:
            _CATALOG_CACHE = (time.monotonic(), result.instruments)
            _save_catalog_to_disk(result.instruments)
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

            # Extract 1D net_change / previous close from raw Upstox quote artifacts when available.
            raw_deltas: dict[str, tuple[str, str]] = {}
            for aid in res.artifact_ids:
                try:
                    raw_text = adapter.pipeline.artifacts.get(aid, "owner_display")
                    payload = json_loads_strict(raw_text)
                    data_map = payload.get("data") if isinstance(payload, dict) else None
                    if not isinstance(data_map, dict):
                        continue
                    for _k, qrow in data_map.items():
                        if not isinstance(qrow, dict):
                            continue
                        last_p = qrow.get("last_price")
                        net_chg = qrow.get("net_change")
                        ohlc = qrow.get("ohlc") if isinstance(qrow.get("ohlc"), dict) else {}
                        prev_close = ohlc.get("close")
                        token = qrow.get("instrument_token") or _k
                        if last_p is None:
                            continue
                        last_f = float(last_p)
                        pct: float | None = None
                        if net_chg is not None and last_f > 0:
                            net_f = float(net_chg)
                            base_p = last_f - net_f
                            if base_p > 0:
                                pct = (net_f / base_p) * 100.0
                        elif prev_close is not None:
                            prev_f = float(prev_close)
                            if prev_f > 0:
                                pct = ((last_f - prev_f) / prev_f) * 100.0
                        if pct is not None:
                            sign = "+" if pct > 0 else ""
                            direction = "up" if pct > 0 else ("down" if pct < 0 else "flat")
                            label = f"{sign}{pct:.2f}%"
                            raw_deltas[str(token)] = (label, direction)
                            if qrow.get("symbol"):
                                raw_deltas[str(qrow["symbol"])] = (label, direction)
                except Exception:  # noqa: BLE001
                    continue

            for obs in res.observations:
                if obs.kind != "quote" or obs.value is None:
                    continue
                target_inst = by_id.get(obs.instrument_id)
                upstox_key = target_inst.provider_keys.get("upstox") if target_inst else None
                sym_key = target_inst.symbol if target_inst else None
                delta = (
                    raw_deltas.get(upstox_key or "")
                    or raw_deltas.get(sym_key or "")
                    or ("—", "flat")
                )
                entry = {
                    "latest_price_inr": str(obs.value),
                    "status": obs.status.value,
                    "quote_status": "current" if obs.status.value == "ok" else obs.status.value,
                    "observed_at": obs.observed_at.isoformat(),
                    "change_label": delta[0],
                    "change_dir": delta[1],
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


# ---------------------------------------------------------------------------
# Public NSE/BSE market data fallback (used when Postgres / Upstox OAuth is
# not configured yet, so Indian stocks & charts work out-of-the-box locally).
# ---------------------------------------------------------------------------

PUBLIC_INDIAN_UNIVERSE: tuple[dict[str, str], ...] = (
    {"instrument_id": "eq:NSE:INE002A01018", "symbol": "RELIANCE", "yahoo": "RELIANCE.NS", "name": "Reliance Industries", "asset_type": "equity", "sector": "Energy & Petrochemicals"},
    {"instrument_id": "eq:NSE:INE467B01029", "symbol": "TCS", "yahoo": "TCS.NS", "name": "Tata Consultancy Services", "asset_type": "equity", "sector": "IT Services"},
    {"instrument_id": "eq:NSE:INE040A01034", "symbol": "HDFCBANK", "yahoo": "HDFCBANK.NS", "name": "HDFC Bank", "asset_type": "equity", "sector": "Private Banking"},
    {"instrument_id": "eq:NSE:INE009A01021", "symbol": "INFY", "yahoo": "INFY.NS", "name": "Infosys", "asset_type": "equity", "sector": "IT Services"},
    {"instrument_id": "eq:NSE:INE090A01021", "symbol": "ICICIBANK", "yahoo": "ICICIBANK.NS", "name": "ICICI Bank", "asset_type": "equity", "sector": "Private Banking"},
    {"instrument_id": "eq:NSE:INE062A01020", "symbol": "SBIN", "yahoo": "SBIN.NS", "name": "State Bank of India", "asset_type": "equity", "sector": "Public Banking"},
    {"instrument_id": "eq:NSE:INE397D01024", "symbol": "BHARTIARTL", "yahoo": "BHARTIARTL.NS", "name": "Bharti Airtel", "asset_type": "equity", "sector": "Telecom"},
    {"instrument_id": "eq:NSE:INE154A01025", "symbol": "ITC", "yahoo": "ITC.NS", "name": "ITC Limited", "asset_type": "equity", "sector": "FMCG"},
    {"instrument_id": "eq:NSE:INE018A01030", "symbol": "LT", "yahoo": "LT.NS", "name": "Larsen & Toubro", "asset_type": "equity", "sector": "Infrastructure & Engineering"},
    {"instrument_id": "eq:NSE:INE238A01034", "symbol": "AXISBANK", "yahoo": "AXISBANK.NS", "name": "Axis Bank", "asset_type": "equity", "sector": "Private Banking"},
    {"instrument_id": "eq:NSE:INE237A01028", "symbol": "KOTAKBANK", "yahoo": "KOTAKBANK.NS", "name": "Kotak Mahindra Bank", "asset_type": "equity", "sector": "Private Banking"},
    {"instrument_id": "eq:NSE:INE030A01027", "symbol": "HINDUNILVR", "yahoo": "HINDUNILVR.NS", "name": "Hindustan Unilever", "asset_type": "equity", "sector": "FMCG"},
    {"instrument_id": "eq:NSE:INE296A01024", "symbol": "BAJFINANCE", "yahoo": "BAJFINANCE.NS", "name": "Bajaj Finance", "asset_type": "equity", "sector": "NBFC & Financial Services"},
    {"instrument_id": "eq:NSE:INE044A01036", "symbol": "SUNPHARMA", "yahoo": "SUNPHARMA.NS", "name": "Sun Pharma", "asset_type": "equity", "sector": "Pharmaceuticals"},
    {"instrument_id": "eq:NSE:INE280A01028", "symbol": "TITAN", "yahoo": "TITAN.NS", "name": "Titan Company", "asset_type": "equity", "sector": "Consumer Discretionary"},
    {"instrument_id": "eq:NSE:INE585B01010", "symbol": "MARUTI", "yahoo": "MARUTI.NS", "name": "Maruti Suzuki India", "asset_type": "equity", "sector": "Automobiles"},
    {"instrument_id": "eq:NSE:INE752E01010", "symbol": "POWERGRID", "yahoo": "POWERGRID.NS", "name": "Power Grid Corp", "asset_type": "equity", "sector": "Utilities & Power"},
    {"instrument_id": "eq:NSE:INE021A01026", "symbol": "ASIANPAINT", "yahoo": "ASIANPAINT.NS", "name": "Asian Paints", "asset_type": "equity", "sector": "Materials & Paints"},
    {"instrument_id": "eq:NSE:INE155A01022", "symbol": "TATAMOTORS", "yahoo": "TATAMOTORS.NS", "name": "Tata Motors", "asset_type": "equity", "sector": "Automobiles"},
    {"instrument_id": "eq:NSE:INE081A01020", "symbol": "TATASTEEL", "yahoo": "TATASTEEL.NS", "name": "Tata Steel", "asset_type": "equity", "sector": "Metals & Mining"},
    {"instrument_id": "eq:NSE:INE075A01022", "symbol": "WIPRO", "yahoo": "WIPRO.NS", "name": "Wipro", "asset_type": "equity", "sector": "IT Services"},
    {"instrument_id": "eq:NSE:INE860A01027", "symbol": "HCLTECH", "yahoo": "HCLTECH.NS", "name": "HCL Technologies", "asset_type": "equity", "sector": "IT Services"},
    {"instrument_id": "etf:NSE:INF204KB14I2", "symbol": "NIFTYBEES", "yahoo": "NIFTYBEES.NS", "name": "Nippon India ETF Nifty 50 BeES", "asset_type": "etf", "sector": "Index ETF"},
    {"instrument_id": "cetf:NSE:INF204KB17I5", "symbol": "GOLDBEES", "yahoo": "GOLDBEES.NS", "name": "Nippon India ETF Gold BeES", "asset_type": "commodity_etf", "sector": "Gold ETF"},
)

_PUBLIC_QUOTE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_PUBLIC_SERIES_CACHE: dict[str, tuple[float, AssetSeries]] = {}
_PUBLIC_SERIES_TTL_SECONDS = 180.0
_YAHOO_CHART_BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
_PUBLIC_HEADERS = {"User-Agent": "RupeeLens/1.0 (+http://127.0.0.1:3000)"}


def _fetch_public_quote(item: dict[str, str]) -> dict[str, Any]:
    iid = item["instrument_id"]
    now_mono = time.monotonic()
    cached = _PUBLIC_QUOTE_CACHE.get(iid)
    if cached is not None and (now_mono - cached[0]) < _QUOTE_TTL_SECONDS:
        return cached[1]

    import httpx

    url = f"{_YAHOO_CHART_BASE}/{item['yahoo']}?range=5d&interval=1d"
    try:
        with httpx.Client(timeout=4.0, headers=_PUBLIC_HEADERS) as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not isinstance(result, dict):
            return {}
        meta = result.get("meta") or {}
        price = meta.get("regularMarketPrice")
        prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
        if not isinstance(price, (int, float)) or price <= 0:
            return {}
        change_label = "—"
        change_dir = "flat"
        if isinstance(prev_close, (int, float)) and prev_close > 0:
            pct = ((float(price) - float(prev_close)) / float(prev_close)) * 100.0
            sign = "+" if pct > 0 else ""
            change_label = f"{sign}{pct:.2f}%"
            change_dir = "up" if pct > 0 else ("down" if pct < 0 else "flat")
        entry = {
            "latest_price_inr": f"{float(price):.2f}",
            "status": "ok",
            "quote_status": "current",
            "observed_at": datetime.now(UTC).isoformat(),
            "change_label": change_label,
            "change_dir": change_dir,
            "source_id": "yahoo_finance",
        }
        _PUBLIC_QUOTE_CACHE[iid] = (now_mono, entry)
        return entry
    except Exception:  # noqa: BLE001
        return {}


def public_list_instruments(
    *,
    q: str = "",
    exchange: str = "all",
    asset_type: str = "all",
    page: int = 1,
    page_size: int = 50,
    with_quotes: bool = False,
    paginate: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    """Serve major NSE equities/ETFs with live Yahoo Finance quotes when Postgres/Upstox isn't active."""
    from concurrent.futures import ThreadPoolExecutor

    ql = q.strip().lower()
    filtered = [
        item
        for item in PUBLIC_INDIAN_UNIVERSE
        if (asset_type == "all" or item["asset_type"] == asset_type)
        and (exchange == "all" or f":{exchange.upper()}:" in item["instrument_id"])
        and (
            not ql
            or ql in item["instrument_id"].lower()
            or ql in item["name"].lower()
            or ql in item["symbol"].lower()
            or ql in item["sector"].lower()
        )
    ]

    total = len(filtered)
    safe_page = max(1, page)
    safe_size = max(1, min(100, page_size))
    page_items = filtered[(safe_page - 1) * safe_size : safe_page * safe_size] if paginate else filtered

    quotes: dict[str, dict[str, Any]] = {}
    if with_quotes and page_items:
        with ThreadPoolExecutor(max_workers=min(8, len(page_items))) as pool:
            for item, qinfo in zip(page_items, pool.map(_fetch_public_quote, page_items), strict=False):
                if qinfo:
                    quotes[item["instrument_id"]] = qinfo

    now_iso = datetime.now(UTC).isoformat()
    out = []
    for item in page_items:
        qinfo = quotes.get(item["instrument_id"], {})
        out.append(
            {
                "instrument_id": item["instrument_id"],
                "symbol": item["symbol"],
                "name": item["name"],
                "asset_type": item["asset_type"],
                "sector": item["sector"],
                "exchange": "NSE",
                "currency": "INR",
                "active": True,
                "latest_price_inr": qinfo.get("latest_price_inr"),
                "status": qinfo.get("status", "missing"),
                "quote_status": qinfo.get("quote_status", "missing"),
                "change_label": qinfo.get("change_label", "—"),
                "change_dir": qinfo.get("change_dir", "flat"),
                "as_of": qinfo.get("observed_at", now_iso),
                "source_id": qinfo.get("source_id", "yahoo_finance"),
                "synthetic": False,
            }
        )

    if paginate:
        return {
            "items": out,
            "total": total,
            "page": safe_page,
            "page_size": safe_size,
            "total_pages": max(1, (total + safe_size - 1) // safe_size),
        }
    return out


def public_asset_series(asset_id: str) -> AssetSeries | None:
    """Fetch 1Y daily OHLCV candles from Yahoo Finance for an NSE instrument."""
    from decimal import Decimal

    import httpx

    now_mono = time.monotonic()
    cached = _PUBLIC_SERIES_CACHE.get(asset_id)
    if cached is not None and (now_mono - cached[0]) < _PUBLIC_SERIES_TTL_SECONDS:
        return cached[1]

    item = next((i for i in PUBLIC_INDIAN_UNIVERSE if i["instrument_id"] == asset_id), None)
    if item is None:
        return None

    url = f"{_YAHOO_CHART_BASE}/{item['yahoo']}?range=1y&interval=1d"
    try:
        with httpx.Client(timeout=6.0, headers=_PUBLIC_HEADERS) as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not isinstance(result, dict):
            return None
        timestamps = result.get("timestamp") or []
        quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []

        candles: list[Candle] = []
        for idx, ts in enumerate(timestamps):
            o = opens[idx] if idx < len(opens) else None
            h = highs[idx] if idx < len(highs) else None
            l = lows[idx] if idx < len(lows) else None
            c = closes[idx] if idx < len(closes) else None
            v = volumes[idx] if idx < len(volumes) else None
            if None in (ts, o, h, l, c):
                continue
            candles.append(
                Candle(
                    timestamp=datetime.fromtimestamp(int(ts), tz=UTC),
                    open=Decimal(f"{float(o):.2f}"),
                    high=Decimal(f"{float(h):.2f}"),
                    low=Decimal(f"{float(l):.2f}"),
                    close=Decimal(f"{float(c):.2f}"),
                    volume=int(v) if isinstance(v, (int, float)) else 0,
                )
            )
        if not candles:
            return None
        series = AssetSeries(
            instrument_id=asset_id,
            as_of=datetime.now(UTC),
            series_type="candles",
            candles=candles,
            synthetic=False,
        )
        _PUBLIC_SERIES_CACHE[asset_id] = (now_mono, series)
        return series
    except Exception:  # noqa: BLE001
        return None
