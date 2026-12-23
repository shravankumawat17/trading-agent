"""Indian cash-market calendar, quote freshness and NAV state semantics.

The calendar is deterministic and fixture-driven (holidays / special sessions are
inputs, never scraped or inferred from undocumented endpoints). Missing trading days
are reported with reasons instead of forward-filled or zero-filled.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal

from research_app.contracts import DataStatus, SourceObservation

from ..ingestion.normalization import IST, NSE_CLOSE, NSE_OPEN, parse_decimal

MarketState = Literal["open", "pre_open", "closed", "weekend", "holiday", "data_unavailable"]


@dataclass(frozen=True)
class MarketStatus:
    state: MarketState
    is_trading_day: bool
    is_open: bool
    reason: str
    session_open: datetime | None = None
    session_close: datetime | None = None


@dataclass(frozen=True)
class QuoteFreshness:
    status: DataStatus
    quality_flags: list[str]
    market_state: MarketState
    age_seconds: float | None

    @property
    def is_live(self) -> bool:
        return self.status == DataStatus.OK and not any(
            flag.startswith(("market_closed", "market_pre_open")) for flag in self.quality_flags
        )


class MarketCalendar:
    """NSE/BSE cash-market calendar with explicit holiday and special-session fixtures."""

    def __init__(
        self,
        *,
        holidays: set[date] | None = None,
        special_sessions: dict[date, tuple[time, time]] | None = None,
        missing_sessions: set[date] | None = None,
        suspended_instruments: set[str] | None = None,
        open_time: time = NSE_OPEN,
        close_time: time = NSE_CLOSE,
    ) -> None:
        self.holidays = set(holidays or set())
        self.special_sessions = dict(special_sessions or {})
        self.missing_sessions = set(missing_sessions or set())
        self.suspended_instruments = set(suspended_instruments or set())
        self.open_time = open_time
        self.close_time = close_time

    def _session_times(self, day: date) -> tuple[time, time]:
        return self.special_sessions.get(day, (self.open_time, self.close_time))

    def is_trading_day(self, day: date) -> bool:
        if day.weekday() >= 5:
            return False
        return day not in self.holidays and day not in self.missing_sessions

    def session_dates(self, start: date, end: date) -> list[date]:
        if end < start:
            return []
        days: list[date] = []
        cursor = start
        while cursor <= end:
            if self.is_trading_day(cursor):
                days.append(cursor)
            cursor += timedelta(days=1)
        return days

    def missing_session_dates(self, observed: set[date], start: date, end: date) -> list[date]:
        return [day for day in self.session_dates(start, end) if day not in observed]

    def status_at(self, moment: datetime) -> MarketStatus:
        local = moment.astimezone(IST)
        day = local.date()
        if day.weekday() >= 5:
            return MarketStatus("weekend", False, False, "WEEKEND")
        if day in self.holidays:
            return MarketStatus("holiday", False, False, "TRADING_HOLIDAY")
        if day in self.missing_sessions:
            return MarketStatus("data_unavailable", False, False, "EXCHANGE_DATA_UNAVAILABLE")
        open_time, close_time = self._session_times(day)
        session_open = datetime.combine(day, open_time, tzinfo=IST)
        session_close = datetime.combine(day, close_time, tzinfo=IST)
        if local < session_open:
            return MarketStatus("pre_open", True, False, "PRE_OPEN", session_open, session_close)
        if local <= session_close:
            return MarketStatus("open", True, True, "OPEN", session_open, session_close)
        return MarketStatus("closed", True, False, "CLOSED", session_open, session_close)

    def last_trading_day(self, on_or_before: date) -> date | None:
        cursor = on_or_before
        for _ in range(30):
            if self.is_trading_day(cursor):
                return cursor
            cursor -= timedelta(days=1)
        return None

    def missing_bar_reason(self, instrument_id: str, bar_date: date) -> str:
        """Explain a missing bar without inventing a zero-volume/zero-price row."""

        if instrument_id in self.suspended_instruments:
            return "INSTRUMENT_SUSPENDED"
        if bar_date.weekday() >= 5:
            return "WEEKEND"
        if bar_date in self.holidays:
            return "TRADING_HOLIDAY"
        if bar_date in self.missing_sessions:
            return "EXCHANGE_DATA_UNAVAILABLE"
        return "NO_TRADE_RECORDED"

    def classify_quote(
        self,
        observed_at: datetime | None,
        as_of: datetime,
        *,
        instrument_id: str | None = None,
        stale_after: timedelta = timedelta(minutes=15),
    ) -> QuoteFreshness:
        market = self.status_at(as_of)
        if instrument_id is not None and instrument_id in self.suspended_instruments:
            return QuoteFreshness(DataStatus.BLOCKED, ["instrument_suspended"], market.state, None)
        if observed_at is None:
            return QuoteFreshness(DataStatus.MISSING, ["missing_quote"], market.state, None)
        age = (as_of - observed_at).total_seconds()
        if age < 0:
            return QuoteFreshness(DataStatus.BLOCKED, ["quote_after_as_of"], market.state, age)
        observed_local = observed_at.astimezone(IST)
        as_of_local = as_of.astimezone(IST)
        if market.is_open:
            if observed_local.date() != as_of_local.date() or as_of - observed_at > stale_after:
                return QuoteFreshness(DataStatus.STALE, ["stale_quote"], market.state, age)
            return QuoteFreshness(DataStatus.OK, [], market.state, age)
        if market.state == "pre_open":
            # Before today's open, only the immediately preceding completed session is a
            # valid prior-close mark; an older session is stale and same-day pre-open
            # ticks are not a live quote. The prior close is never reported as live.
            if observed_local.date() == as_of_local.date():
                return QuoteFreshness(
                    DataStatus.STALE, ["stale_quote", "market_pre_open_prior_session"], market.state, age
                )
            prior_session = self.last_trading_day(as_of_local.date() - timedelta(days=1))
            if prior_session is not None and observed_local.date() == prior_session:
                return QuoteFreshness(DataStatus.OK, ["market_pre_open_last_session_close"], market.state, age)
            return QuoteFreshness(DataStatus.STALE, ["stale_quote"], market.state, age)
        last_session = self.last_trading_day(as_of_local.date())
        if last_session is not None and observed_local.date() == last_session:
            return QuoteFreshness(DataStatus.OK, ["market_closed_last_session_close"], market.state, age)
        return QuoteFreshness(DataStatus.STALE, ["stale_quote"], market.state, age)


def latest_nav_state(
    observations: list[SourceObservation],
    as_of: datetime,
    *,
    max_age: timedelta | None = timedelta(days=7),
) -> dict[str, Any]:
    """Select the latest published NAV as-of; never confuse missing with zero."""

    eligible: list[SourceObservation] = []
    for obs in observations:
        if obs.kind != "nav":
            continue
        if obs.available_at is None or obs.available_at > as_of:
            continue
        reference = obs.period_end or obs.observed_at
        if reference > as_of:
            continue
        if obs.retrieved_at > as_of:
            continue
        eligible.append(obs)
    if not eligible:
        return {
            "status": DataStatus.MISSING,
            "nav": None,
            "period_end": None,
            "quality_flags": ["no_nav_published_for_as_of", "nav_not_realtime_price"],
            "evidence_id": None,
            "missing": True,
        }
    latest = max(
        eligible,
        key=lambda obs: (obs.period_end or obs.observed_at, obs.observed_at, obs.revision),
    )
    value: Decimal | None = latest.value
    flags = list(latest.quality_flags)
    if "nav_not_realtime_price" not in flags:
        flags.append("nav_not_realtime_price")
    status = latest.status
    if value is None or value <= Decimal(0):
        status = DataStatus.MISSING
        flags.append("invalid_nav_value")
        value = None
    reference = latest.period_end or latest.observed_at
    if max_age is not None and status == DataStatus.OK and as_of - reference > max_age:
        status = DataStatus.STALE
        flags.append("stale_nav")
    return {
        "status": status,
        "nav": value,
        "period_end": latest.period_end or latest.observed_at,
        "quality_flags": flags,
        "evidence_id": latest.evidence.evidence_id,
        "missing": value is None,
    }


def parse_nav_observation_value(value: Any) -> Decimal:
    nav = parse_decimal(value, field="nav")
    if nav <= 0:
        raise ValueError("NAV must be positive")
    return nav.quantize(Decimal("0.0001"))


__all__ = [
    "MarketCalendar",
    "MarketState",
    "MarketStatus",
    "QuoteFreshness",
    "latest_nav_state",
    "parse_nav_observation_value",
]
