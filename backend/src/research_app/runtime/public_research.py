"""Public Yahoo Finance (.NS/.BO) market context adapter for hosted AI research."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import httpx

from research_app.contracts import EvidenceRef, InstrumentIdentity, Rights

_YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=1mo&interval=1d"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; RupeeLens/1.0)"}


def _yahoo_ticker(inst: InstrumentIdentity) -> str | None:
    symbol = (inst.symbol or "").strip().upper()
    if not symbol:
        return None
    suffix = ".BO" if (inst.exchange or "").upper() == "BSE" else ".NS"
    return f"{symbol}{suffix}"


def _fetch_one(inst: InstrumentIdentity, now: datetime, timeout: float) -> tuple[str, EvidenceRef] | None:
    ticker = _yahoo_ticker(inst)
    if not ticker:
        return None
    url = _YAHOO_CHART_URL.format(ticker=ticker)
    try:
        with httpx.Client(timeout=timeout, headers=_HEADERS) as client:
            resp = client.get(url)
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
        result = (payload.get("chart") or {}).get("result") or []
        if not result:
            return None
        meta = result[0].get("meta") or {}
        price = meta.get("regularMarketPrice")
        if price is None:
            return None

        prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
        high_52w = meta.get("fiftyTwoWeekHigh")
        low_52w = meta.get("fiftyTwoWeekLow")
        volume = meta.get("regularMarketVolume")

        change_str = ""
        if isinstance(price, (int, float)) and isinstance(prev_close, (int, float)) and prev_close:
            pct = ((price - prev_close) / prev_close) * 100.0
            change_str = f", 1mo_chg={pct:+.2f}%"

        digest = hashlib.sha256(f"{ticker}:{price}:{now.date().isoformat()}".encode()).hexdigest()[:16]
        ev_id = f"ev:yahoo:{digest}"
        ev = EvidenceRef(
            evidence_id=ev_id,
            source_id="public_yahoo",
            artifact_id=f"yahoo:{ticker}",
            digest=digest,
            locator=url,
            retrieved_at=now,
            rights=Rights(
                source_id="public_yahoo",
                local_model=True,
                hosted_model=True,
                export=True,
            ),
        )
        line = (
            f"- {ticker} ({inst.name}): INR {price}"
            f"{change_str}"
            f"{f', 52w_range={low_52w}-{high_52w}' if low_52w and high_52w else ''}"
            f"{f', vol={volume}' if volume else ''}"
            f" [source=public_yahoo, evidence={ev_id}]"
        )
        return line, ev
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return None


def fetch_public_research_quotes(
    instruments: list[InstrumentIdentity],
    *,
    timeout: float = 3.5,
) -> tuple[list[str], list[EvidenceRef]]:
    """Fetch public Yahoo Finance (.NS/.BO) snapshots permitted for hosted LLM research."""
    targets = instruments[:5]
    if not targets:
        return [], []
    now = datetime.now(UTC)
    lines: list[str] = []
    evidence_refs: list[EvidenceRef] = []

    with ThreadPoolExecutor(max_workers=min(4, len(targets))) as pool:
        for item in pool.map(lambda inst: _fetch_one(inst, now, timeout), targets):
            if item is not None:
                line, ev = item
                lines.append(line)
                evidence_refs.append(ev)

    return lines, evidence_refs
