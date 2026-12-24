"""Live stock fluctuations, free market/AI news, and AI-synthesized alert messages."""

from __future__ import annotations

import hashlib
import html
import os
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Literal
from urllib.parse import quote_plus

import httpx
from pydantic import BaseModel, ConfigDict, Field

from research_app.ingestion.upstox_auth import load_ignored_env_file
from research_app.models.gateway import ModelGatewayError, gateway_from_environment

NotificationCategory = Literal["fluctuation", "ai_brief", "news", "ai_news"]
NotificationSeverity = Literal["high", "medium", "info"]
NotificationDirection = Literal["up", "down", "neutral"]

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; RupeeLens/1.0)"}
_YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=5d&interval=1d"

# Free, zero-key RSS feeds for Indian equities, macro, and AI/tech news.
_RSS_FEEDS: tuple[tuple[str, NotificationCategory, str], ...] = (
    (
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "news",
        "Economic Times Markets",
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus("Nifty OR Sensex OR NSE OR RBI stock market India")
        + "&hl=en-IN&gl=IN&ceid=IN:en",
        "news",
        "Google News · India Markets",
    ),
    (
        "https://news.google.com/rss/search?q="
        + quote_plus("AI stocks OR Nvidia OR OpenAI OR Indian IT AI TCS Infosys")
        + "&hl=en-IN&gl=IN&ceid=IN:en",
        "ai_news",
        "Google News · AI & Tech",
    ),
)

# Benchmark indices + liquid NSE large-caps for live fluctuation alerts.
_WATCHED_TICKERS: tuple[tuple[str, str, str, str | None], ...] = (
    ("^NSEI", "NIFTY 50", "NSE Benchmark Index", None),
    ("^BSESN", "SENSEX", "BSE Benchmark Index", None),
    ("RELIANCE.NS", "RELIANCE", "Reliance Industries", "eq:NSE:INE002A01018"),
    ("TCS.NS", "TCS", "Tata Consultancy Services", "eq:NSE:INE467B01029"),
    ("HDFCBANK.NS", "HDFCBANK", "HDFC Bank", "eq:NSE:INE040A01034"),
    ("INFY.NS", "INFY", "Infosys", "eq:NSE:INE009A01021"),
    ("ICICIBANK.NS", "ICICIBANK", "ICICI Bank", "eq:NSE:INE090A01021"),
    ("SBIN.NS", "SBIN", "State Bank of India", "eq:NSE:INE062A01020"),
    ("TATAMOTORS.NS", "TATAMOTORS", "Tata Motors", "eq:NSE:INE155A01022"),
    ("BHARTIARTL.NS", "BHARTIARTL", "Bharti Airtel", "eq:NSE:INE397D01024"),
)

_FEED_CACHE: tuple[float, dict[str, Any]] | None = None
_FEED_CACHE_TTL_SECONDS = 90.0
_AI_BRIEF_CACHE: tuple[float, NotificationItem] | None = None
_AI_BRIEF_TTL_SECONDS = 300.0
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class NotificationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: NotificationCategory
    severity: NotificationSeverity = "info"
    direction: NotificationDirection = "neutral"
    title: str
    summary: str
    symbol: str | None = None
    instrument_id: str | None = None
    price_inr: str | None = None
    change_pct: float | None = None
    source: str
    url: str | None = None
    published_at: datetime


class NotificationFeedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[NotificationItem] = Field(default_factory=list)
    generated_at: datetime
    sources: list[str] = Field(default_factory=list)
    ai_provider: str
    has_news_api: bool = False
    news_api_provider: str | None = None


def _clean_text(raw: str | None, *, max_len: int = 240) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    stripped = _HTML_TAG_RE.sub(" ", unescaped)
    collapsed = " ".join(stripped.split())
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 1].rstrip() + "…"


def _safe_http_url(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = raw.strip()
    if candidate.startswith(("https://", "http://")):
        return candidate
    return None


def _parse_pub_date(raw: str | None, fallback: datetime) -> datetime:
    if not raw:
        return fallback
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except (TypeError, ValueError):
        return fallback


def _stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(f"{prefix}:{key}".encode()).hexdigest()[:14]
    return f"{prefix}:{digest}"


def _fetch_ticker_fluctuation(
    entry: tuple[str, str, str, str | None],
    now: datetime,
    timeout: float,
) -> NotificationItem | None:
    ticker, symbol, name, instrument_id = entry
    url = _YAHOO_CHART_URL.format(ticker=quote_plus(ticker))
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
        prev_close = meta.get("chartPreviousClose") or meta.get("previousClose")
        if not isinstance(price, (int, float)) or not isinstance(prev_close, (int, float)) or prev_close <= 0:
            return None

        change_pct = round(((price - prev_close) / prev_close) * 100.0, 2)
        abs_pct = abs(change_pct)
        direction: NotificationDirection = "up" if change_pct > 0.05 else "down" if change_pct < -0.05 else "neutral"
        severity: NotificationSeverity = "high" if abs_pct >= 2.0 else "medium" if abs_pct >= 0.75 else "info"

        high_52w = meta.get("fiftyTwoWeekHigh")
        low_52w = meta.get("fiftyTwoWeekLow")
        market_time = meta.get("regularMarketTime")
        published_at = (
            datetime.fromtimestamp(int(market_time), tz=UTC)
            if isinstance(market_time, (int, float))
            else now
        )

        is_index = ticker.startswith("^")
        price_str = f"{price:,.2f}" if is_index else f"INR {price:,.2f}"
        sign_str = f"{change_pct:+.2f}%"
        verb = "rallied" if change_pct >= 1.5 else "gained" if change_pct > 0 else "slipped" if change_pct > -1.5 else "dropped"

        range_note = ""
        if isinstance(high_52w, (int, float)) and isinstance(low_52w, (int, float)) and high_52w > low_52w:
            pos = (price - low_52w) / (high_52w - low_52w)
            if pos >= 0.95:
                range_note = " Trading near its 52-week high."
            elif pos <= 0.08:
                range_note = " Trading near its 52-week low."

        title = f"{symbol} {verb} {sign_str} ({price_str})"
        summary = (
            f"{name} moved {sign_str} from previous close {prev_close:,.2f} to {price_str}."
            f"{range_note}"
        )

        return NotificationItem(
            id=_stable_id("fluct", f"{ticker}:{published_at.date().isoformat()}:{round(change_pct, 1)}"),
            category="fluctuation",
            severity=severity,
            direction=direction,
            title=title,
            summary=summary,
            symbol=symbol,
            instrument_id=instrument_id,
            price_inr=f"{price:.2f}" if not is_index else None,
            change_pct=change_pct,
            source="Yahoo Finance",
            url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}",
            published_at=published_at,
        )
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return None


def _fetch_rss_feed(
    feed: tuple[str, NotificationCategory, str],
    now: datetime,
    timeout: float,
    limit: int = 8,
) -> list[NotificationItem]:
    url, category, source_label = feed
    try:
        with httpx.Client(timeout=timeout, headers=_HEADERS, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
    except (httpx.HTTPError, ET.ParseError, ValueError):
        return []

    items: list[NotificationItem] = []
    for node in root.findall(".//item")[:limit]:
        title = _clean_text(node.findtext("title"), max_len=140)
        if not title:
            continue
        link = _safe_http_url(node.findtext("link"))
        desc = _clean_text(node.findtext("description"), max_len=220)
        pub_dt = _parse_pub_date(node.findtext("pubDate"), now)
        source_el = node.find("source")
        publisher = _clean_text(source_el.text, max_len=40) if source_el is not None and source_el.text else source_label

        lower = f"{title} {desc}".lower()
        severity: NotificationSeverity = (
            "high"
            if any(k in lower for k in ("rbi", "sebi", "crash", "surge", "record", "fed", "rate", "earnings", "nvidia", "openai"))
            else "medium"
        )
        direction: NotificationDirection = (
            "up"
            if any(k in lower for k in ("surge", "rally", "gain", "jump", "record high", "beat", "bull"))
            else "down"
            if any(k in lower for k in ("fall", "drop", "slump", "crash", "plunge", "selloff", "cut"))
            else "neutral"
        )

        items.append(
            NotificationItem(
                id=_stable_id(category, link or title),
                category=category,
                severity=severity,
                direction=direction,
                title=title,
                summary=desc or f"Reported by {publisher}.",
                symbol="AI & TECH" if category == "ai_news" else "MARKET",
                source=publisher,
                url=link,
                published_at=pub_dt,
            )
        )
    return items


def _fetch_optional_news_api(now: datetime, timeout: float) -> tuple[list[NotificationItem], str | None]:
    """Use optional free-tier FINNHUB_API_KEY or GNEWS_API_KEY if configured in .env."""
    finnhub_key = (os.getenv("FINNHUB_API_KEY") or "").strip()
    if finnhub_key:
        try:
            with httpx.Client(timeout=timeout, headers=_HEADERS) as client:
                resp = client.get(
                    "https://finnhub.io/api/v1/news",
                    params={"category": "general", "token": finnhub_key},
                )
                resp.raise_for_status()
                rows = resp.json()
            items: list[NotificationItem] = []
            if isinstance(rows, list):
                for row in rows[:8]:
                    headline = _clean_text(str(row.get("headline") or ""), max_len=140)
                    if not headline:
                        continue
                    ts = row.get("datetime")
                    pub_dt = datetime.fromtimestamp(int(ts), tz=UTC) if isinstance(ts, (int, float)) else now
                    items.append(
                        NotificationItem(
                            id=_stable_id("finnhub", str(row.get("id") or headline)),
                            category="news",
                            severity="medium",
                            direction="neutral",
                            title=headline,
                            summary=_clean_text(str(row.get("summary") or ""), max_len=220) or "Finnhub market update.",
                            symbol="GLOBAL",
                            source=f"Finnhub · {_clean_text(str(row.get('source') or 'Market'), max_len=30)}",
                            url=_safe_http_url(str(row.get("url") or "")),
                            published_at=pub_dt,
                        )
                    )
            return items, "finnhub"
        except (httpx.HTTPError, ValueError, TypeError):
            pass

    gnews_key = (os.getenv("GNEWS_API_KEY") or "").strip()
    if gnews_key:
        try:
            with httpx.Client(timeout=timeout, headers=_HEADERS) as client:
                resp = client.get(
                    "https://gnews.io/api/v4/search",
                    params={"q": "India stock market OR AI", "lang": "en", "max": 8, "apikey": gnews_key},
                )
                resp.raise_for_status()
                payload = resp.json()
            items = []
            for row in (payload.get("articles") or [])[:8]:
                title = _clean_text(str(row.get("title") or ""), max_len=140)
                if not title:
                    continue
                pub_raw = str(row.get("publishedAt") or "")
                try:
                    pub_dt = datetime.fromisoformat(pub_raw).astimezone(UTC)
                except ValueError:
                    pub_dt = now
                src_name = _clean_text(str((row.get("source") or {}).get("name") or "GNews"), max_len=35)
                items.append(
                    NotificationItem(
                        id=_stable_id("gnews", str(row.get("url") or title)),
                        category="news",
                        severity="medium",
                        direction="neutral",
                        title=title,
                        summary=_clean_text(str(row.get("description") or ""), max_len=220) or f"Reported by {src_name}.",
                        symbol="MARKET",
                        source=f"GNews · {src_name}",
                        url=_safe_http_url(str(row.get("url") or "")),
                        published_at=pub_dt,
                    )
                )
            return items, "gnews"
        except (httpx.HTTPError, ValueError, TypeError):
            pass

    return [], None


def build_ai_market_brief(
    fluctuations: list[NotificationItem],
    news_items: list[NotificationItem],
    *,
    focus: str | None = None,
    now: datetime | None = None,
    use_llm: bool = True,
) -> tuple[NotificationItem, str]:
    """Synthesize a concise AI market & news brief using the configured model gateway."""
    load_ignored_env_file()
    now_utc = now or datetime.now(UTC)
    provider = (os.getenv("MODEL_PROVIDER") or "fake").strip().lower()

    top_moves = sorted(fluctuations, key=lambda x: abs(x.change_pct or 0.0), reverse=True)[:5]
    top_news = news_items[:5]

    moves_text = "\n".join(f"- {m.title}" for m in top_moves) or "- No live stock moves fetched yet."
    news_text = "\n".join(f"- [{n.source}] {n.title}" for n in top_news) or "- No recent headlines fetched."
    focus_note = f"User focus: {focus.strip()}\n" if focus and focus.strip() else ""

    prompt = (
        "You are Outvis Market Pulse, an Indian equity and AI-sector alert assistant.\n"
        f"{focus_note}"
        "Live market fluctuations:\n"
        f"{moves_text}\n\n"
        "Recent headlines:\n"
        f"{news_text}\n\n"
        "Write a crisp 3-bullet alert summary (max 90 words total) highlighting: "
        "1) key Indian index/stock move, 2) most important market or AI news catalyst, "
        "3) what an investor should watch next. Plain text bullets only."
    )

    summary_text = ""
    used_provider = provider
    if use_llm and provider != "fake":
        try:
            gateway = gateway_from_environment()
            model_result, usage = gateway.generate(prompt)
            candidate = (model_result.summary or "").strip()
            if candidate and not candidate.startswith("[fake-") and not model_result.synthetic:
                summary_text = candidate
                used_provider = usage.provider
        except (ModelGatewayError, OSError, ValueError, RuntimeError):
            used_provider = f"{provider}-fallback"

    if not summary_text:
        lead_move = top_moves[0].title if top_moves else "Indian markets steady"
        lead_news = top_news[0].title if top_news else "Monitoring macro and AI sector catalysts"
        focus_prefix = f"Focus ({focus.strip()}): " if focus and focus.strip() else ""
        summary_text = (
            f"{focus_prefix}Top move: {lead_move}. "
            f"Key headline: {lead_news}. "
            "Review Market Explorer or run an AI Research session for deeper fundamental & allocation checks."
        )

    avg_move = sum((m.change_pct or 0.0) for m in top_moves) / len(top_moves) if top_moves else 0.0
    direction: NotificationDirection = "up" if avg_move > 0.1 else "down" if avg_move < -0.1 else "neutral"
    title = (
        f"AI Brief · {focus.strip()}"
        if focus and focus.strip()
        else "AI Market & News Pulse"
    )
    brief = NotificationItem(
        id=_stable_id("ai_brief", f"{now_utc.isoformat()}:{focus or 'default'}"),
        category="ai_brief",
        severity="high",
        direction=direction,
        title=title,
        summary=_clean_text(summary_text, max_len=520),
        symbol="AI BRIEF",
        source=f"RupeeLens AI ({used_provider})",
        published_at=now_utc,
    )
    return brief, used_provider


def get_notification_feed(
    *,
    category: str = "all",
    limit: int = 30,
    refresh: bool = False,
    timeout: float = 3.5,
) -> NotificationFeedResponse:
    """Return live stock fluctuations, free market/AI news, and an AI brief."""
    global _FEED_CACHE, _AI_BRIEF_CACHE
    load_ignored_env_file()
    now = datetime.now(UTC)
    now_mono = time.monotonic()

    if not refresh and _FEED_CACHE is not None and (now_mono - _FEED_CACHE[0]) < _FEED_CACHE_TTL_SECONDS:
        cached = _FEED_CACHE[1]
        items: list[NotificationItem] = cached["items"]
        filtered = items if category == "all" else [it for it in items if it.category == category]
        return NotificationFeedResponse(
            items=filtered[:limit],
            generated_at=cached["generated_at"],
            sources=cached["sources"],
            ai_provider=cached["ai_provider"],
            has_news_api=cached["has_news_api"],
            news_api_provider=cached["news_api_provider"],
        )

    fluctuations: list[NotificationItem] = []
    news_items: list[NotificationItem] = []
    optional_items: list[NotificationItem] = []
    news_api_provider: str | None = None

    with ThreadPoolExecutor(max_workers=8) as pool:
        fluct_futures = [pool.submit(_fetch_ticker_fluctuation, entry, now, timeout) for entry in _WATCHED_TICKERS]
        rss_futures = [pool.submit(_fetch_rss_feed, feed, now, timeout) for feed in _RSS_FEEDS]
        opt_future = pool.submit(_fetch_optional_news_api, now, timeout)

        for fut in fluct_futures:
            res = fut.result()
            if res is not None:
                fluctuations.append(res)
        for fut in rss_futures:
            news_items.extend(fut.result())
        optional_items, news_api_provider = opt_future.result()

    news_items.extend(optional_items)

    # Sort fluctuations by absolute move magnitude, news by recency.
    fluctuations.sort(key=lambda x: abs(x.change_pct or 0.0), reverse=True)
    news_items.sort(key=lambda x: x.published_at, reverse=True)

    if not refresh and _AI_BRIEF_CACHE is not None and (now_mono - _AI_BRIEF_CACHE[0]) < _AI_BRIEF_TTL_SECONDS:
        ai_brief = _AI_BRIEF_CACHE[1]
        ai_provider = (os.getenv("MODEL_PROVIDER") or "fake").strip().lower()
    else:
        ai_brief, ai_provider = build_ai_market_brief(fluctuations, news_items, now=now, use_llm=False)
        _AI_BRIEF_CACHE = (now_mono, ai_brief)

    combined: list[NotificationItem] = [ai_brief]
    combined.extend(fluctuations)
    combined.extend(news_items)

    sources = sorted({it.source for it in combined})
    _FEED_CACHE = (
        now_mono,
        {
            "items": combined,
            "generated_at": now,
            "sources": sources,
            "ai_provider": ai_provider,
            "has_news_api": news_api_provider is not None,
            "news_api_provider": news_api_provider,
        },
    )

    filtered = combined if category == "all" else [it for it in combined if it.category == category]
    return NotificationFeedResponse(
        items=filtered[:limit],
        generated_at=now,
        sources=sources,
        ai_provider=ai_provider,
        has_news_api=news_api_provider is not None,
        news_api_provider=news_api_provider,
    )
