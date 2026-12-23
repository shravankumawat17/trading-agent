"""Documented Upstox historical-candle interval rules and date-range chunking."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .normalization import IST, date_as_datetime


def _date_end_ist(day: date) -> datetime:
    return date_as_datetime(day, end_of_day=True)


CandleUnit = Literal["minutes", "hours", "days", "weeks", "months"]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CandleInterval(_StrictModel):
    unit: CandleUnit
    interval: int

    @property
    def canonical(self) -> str:
        return f"{self.unit}/{self.interval}"


def parse_candle_interval(value: str) -> CandleInterval:
    parts = value.strip().split("/")
    if len(parts) != 2 or not parts[1].isdigit():
        raise ValueError("interval must use '<unit>/<n>' format, e.g. 'days/1'")
    unit, interval = parts[0].lower(), int(parts[1])
    if unit == "minutes":
        if not 1 <= interval <= 300:
            raise ValueError("minutes interval must be between 1 and 300")
    elif unit == "hours":
        if not 1 <= interval <= 5:
            raise ValueError("hours interval must be between 1 and 5")
    elif unit in {"days", "weeks", "months"}:
        if interval != 1:
            raise ValueError(f"{unit} interval must be 1")
    else:
        raise ValueError("unsupported candle unit")
    return CandleInterval(unit=unit, interval=interval)


def candle_coverage_start(interval: CandleInterval) -> date:
    if interval.unit in {"minutes", "hours"}:
        return date(2022, 1, 1)
    return date(2000, 1, 1)


def candle_period_end(timestamp: datetime, interval: CandleInterval) -> datetime:
    """Return the conservative end of the candle's labeled period.

    Daily/weekly/monthly bars are exposed only after their labeled period ends, so a
    decision cutoff mid-session cannot accidentally see an incomplete period. Intraday
    periods end after the interval duration.
    """

    if interval.unit == "minutes":
        return timestamp + timedelta(minutes=interval.interval)
    if interval.unit == "hours":
        return timestamp + timedelta(hours=interval.interval)
    local_date = timestamp.astimezone(IST).date()
    if interval.unit == "days":
        return _date_end_ist(local_date)
    if interval.unit == "weeks":
        return _date_end_ist(local_date + timedelta(days=6))
    last_day = calendar.monthrange(local_date.year, local_date.month)[1]
    return _date_end_ist(date(local_date.year, local_date.month, last_day))


def _shift_months(day: date, months: int) -> date:
    month_index = day.year * 12 + (day.month - 1) + months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def split_candle_range(interval: CandleInterval, start: date, end: date) -> list[tuple[date, date]]:
    """Split an inclusive date range into chunks within documented request maxima.

    Documented limits: 1 month for 1-15 minute bars, 1 quarter for longer minutes and
    hours, 1 decade for daily bars, and no configured span limit for weeks/months.
    """

    if end < start:
        raise ValueError("end date must not be before start date")
    if interval.unit in {"weeks", "months"}:
        return [(start, end)]
    if interval.unit == "minutes" and interval.interval <= 15:
        max_months = 1
    elif interval.unit == "minutes" or interval.unit == "hours":
        max_months = 3
    else:  # days
        max_months = 120
    chunks: list[tuple[date, date]] = []
    cursor_end = end
    while cursor_end >= start:
        window_start = _shift_months(cursor_end, -max_months) + timedelta(days=1)
        chunk_start = max(start, window_start)
        chunks.append((chunk_start, cursor_end))
        if chunk_start <= start:
            break
        cursor_end = chunk_start - timedelta(days=1)
    chunks.reverse()
    return chunks
