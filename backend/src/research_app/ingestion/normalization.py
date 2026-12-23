"""Normalization helpers: decimal precision, time zones, periods, units and fingerprints.

All parsing is strict and deterministic: JSON floats become ``Decimal`` (no binary-float
rounding), NaN/Infinity are rejected, timestamps must carry a timezone, date-only source
labels are conservatively bounded to end-of-day IST and monetary scale/unit metadata is
preserved rather than silently converted.
"""

from __future__ import annotations

import calendar
import gzip
import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from research_app.contracts import SourceObservation

from .errors import MalformedPayloadError

IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")
NSE_OPEN = time(9, 15)
NSE_CLOSE = time(15, 30)

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

DATE_FORMATS = ("%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d-%m-%Y", "%d/%m/%Y", "%b %d, %Y", "%b %Y")

SCALE_FACTORS = {
    "one": Decimal(1),
    "crore": Decimal(10000000),
    "lakh": Decimal(100000),
    "million": Decimal(1000000),
    "billion": Decimal(1000000000),
}


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_hex(text.encode("utf-8"))


def maybe_gunzip(raw: bytes) -> bytes:
    if raw[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(raw)
        except (OSError, EOFError) as exc:
            raise MalformedPayloadError("Payload is not valid gzip") from exc
    return raw


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Non-finite JSON number is not allowed: {value}")


def json_loads_strict(raw: bytes | str) -> Any:
    """Parse JSON preserving decimal floats, rejecting NaN/Infinity and decompressing gzip."""

    if isinstance(raw, bytes):
        data = maybe_gunzip(raw)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise MalformedPayloadError("Payload is not valid UTF-8") from exc
    elif isinstance(raw, str):
        text = raw
    else:
        raise MalformedPayloadError("Payload must be bytes or str")
    try:
        return json.loads(text, parse_float=Decimal, parse_constant=_reject_json_constant)
    except (ValueError, TypeError) as exc:
        raise MalformedPayloadError("Malformed JSON payload") from exc


def _jsonable(value: Any) -> Any:
    from pydantic import BaseModel

    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """Deterministic UTF-8 JSON bytes for hashing and content-addressed artifacts."""

    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def parse_aware_datetime(value: Any, *, field: str = "timestamp") -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise MalformedPayloadError(f"Missing datetime for {field}")
        try:
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise MalformedPayloadError(f"Invalid ISO datetime for {field}") from exc
    elif isinstance(value, date):
        dt = datetime.combine(value, time(0, 0), tzinfo=IST)
    elif isinstance(value, (int, Decimal, float)) and not isinstance(value, bool):
        return epoch_ms_to_datetime(value, field=field)
    else:
        raise MalformedPayloadError(f"Invalid datetime type for {field}")
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise MalformedPayloadError(f"Naive datetime is not allowed for {field}")
    return dt


def epoch_ms_to_datetime(value: Any, *, field: str = "timestamp") -> datetime:
    try:
        number = value if isinstance(value, Decimal) else parse_decimal(value, field=field)
        seconds = float(number / Decimal(1000))
        return datetime.fromtimestamp(seconds, tz=UTC)
    except MalformedPayloadError:
        raise
    except (InvalidOperation, ValueError, OverflowError, OSError) as exc:
        raise MalformedPayloadError(f"Invalid epoch-millisecond timestamp for {field}") from exc


def parse_date_label(value: Any, *, field: str = "date") -> date:
    if isinstance(value, datetime):
        return value.astimezone(IST).date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        raise MalformedPayloadError(f"Invalid date for {field}")
    text = " ".join(value.strip().split())
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise MalformedPayloadError(f"Unrecognized date format for {field}: {text!r}") from exc


def date_as_datetime(day: date, *, end_of_day: bool = False) -> datetime:
    if end_of_day:
        return datetime.combine(day, time(23, 59, 59, 999999), tzinfo=IST)
    return datetime.combine(day, time(0, 0), tzinfo=IST)


def parse_date_end_of_day_ist(value: Any, *, field: str = "date") -> datetime:
    """Conservative availability bound for a date-only provider label (end of IST day)."""

    return date_as_datetime(parse_date_label(value, field=field), end_of_day=True)


def parse_decimal(value: Any, *, field: str = "value", allow_negative: bool = True) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise MalformedPayloadError(f"Missing numeric value for {field}")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, float):
        result = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            raise MalformedPayloadError(f"Empty numeric value for {field}")
        try:
            result = Decimal(text)
        except InvalidOperation as exc:
            raise MalformedPayloadError(f"Invalid numeric value for {field}") from exc
    else:
        raise MalformedPayloadError(f"Invalid numeric type for {field}")
    if not result.is_finite():
        raise MalformedPayloadError(f"Non-finite numeric value for {field}")
    if not allow_negative and result < 0:
        raise MalformedPayloadError(f"Negative numeric value not allowed for {field}")
    return result


def normalize_money(value: Any, source_unit: Any = "INR", *, field: str = "amount") -> tuple[Decimal, str, str]:
    """Return ``(value, unit, scale)`` for a monetary amount.

    Raw provider amounts keep their declared scale (for example crore) with ``unit='INR'``.
    Paise inputs are converted exactly to INR. Unknown units are rejected/quarantined.
    """

    amount = parse_decimal(value, field=field)
    if not isinstance(source_unit, str) or not source_unit.strip():
        raise MalformedPayloadError(f"Missing monetary unit for {field}")
    unit = source_unit.strip().lower().replace("₹", "").replace(".", "")
    if unit in {"inr", "rs", "rupee", "rupees"}:
        return amount, "INR", "one"
    if unit == "paise":
        return amount / Decimal(100), "INR", "one"
    if unit in {"crore", "cr"}:
        return amount, "INR", "crore"
    if unit in {"lakh", "lakhs", "lac", "lacs"}:
        return amount, "INR", "lakh"
    if unit in {"million", "mn"}:
        return amount, "INR", "million"
    if unit in {"billion", "bn"}:
        return amount, "INR", "billion"
    raise MalformedPayloadError(f"Unsupported monetary unit for {field}: {source_unit!r}", code="INVALID_UNIT")


def scale_to_inr(value: Decimal, scale: str) -> Decimal:
    try:
        factor = SCALE_FACTORS[scale]
    except KeyError as exc:
        raise MalformedPayloadError(f"Unknown monetary scale: {scale!r}", code="INVALID_UNIT") from exc
    return value * factor


def parse_percent_or_ratio(value: Any, *, field: str = "value") -> tuple[Decimal, str]:
    if isinstance(value, str) and value.strip().endswith("%"):
        return parse_decimal(value.strip()[:-1], field=field), "percent"
    return parse_decimal(value, field=field), "ratio"


def _add_months(day: date, months: int) -> date:
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    day_limit = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, day_limit))


def parse_period_label(value: Any, *, time_period: str = "yearly", field: str = "period") -> tuple[datetime, datetime]:
    """Convert a statement period label (for example ``Mar 2025``) to start/end datetimes."""

    if not isinstance(value, str) or not value.strip():
        raise MalformedPayloadError(f"Invalid period label for {field}")
    parts = value.strip().replace(",", " ").split()
    if len(parts) != 2:
        raise MalformedPayloadError(f"Unrecognized period label for {field}: {value!r}")
    first, second = parts
    month = _MONTHS.get(first.lower()[:3])
    year: int | None = None
    if month is not None and second.isdigit():
        year = int(second)
    elif first.isdigit():
        year = int(first)
        month = _MONTHS.get(second.lower()[:3])
    if month is None or year is None or not (1900 <= year <= 2200):
        raise MalformedPayloadError(f"Unrecognized period label for {field}: {value!r}")
    end_day = date(year, month, calendar.monthrange(year, month)[1])
    period_end = datetime.combine(end_day, time(23, 59, 59, 999999), tzinfo=IST)
    if time_period == "quarterly":
        start_month_date = _add_months(date(year, month, 1), -2)
    elif time_period in {"yearly", "annual", "year"}:
        start_month_date = _add_months(date(year, month, 1), -11)
    else:
        raise MalformedPayloadError(f"Unsupported time_period for {field}: {time_period!r}")
    period_start = datetime.combine(start_month_date, time(0, 0), tzinfo=IST)
    return period_start, period_end


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def observation_fingerprint(observation: SourceObservation) -> str:
    """Content fingerprint used for idempotent import (explicitly ignores retrieval/revision)."""

    payload = {
        "instrument_id": observation.instrument_id,
        "kind": observation.kind,
        "value": str(observation.value) if observation.value is not None else None,
        "text_value": observation.text_value,
        "unit": observation.unit,
        "scale": observation.scale,
        "statement_scope": observation.statement_scope,
        "adjustment_basis": observation.adjustment_basis,
        "provider_record_id": observation.provider_record_id,
        "period_start": observation.period_start.isoformat() if observation.period_start else None,
        "period_end": observation.period_end.isoformat() if observation.period_end else None,
        "observed_at": observation.observed_at.isoformat(),
        "available_at": observation.available_at.isoformat() if observation.available_at else None,
        "status": observation.status.value,
        "source_id": observation.evidence.source_id,
        "quality_flags": sorted(observation.quality_flags),
    }
    return sha256_hex(canonical_json_bytes(payload))


__all__ = [
    "DATE_FORMATS",
    "IST",
    "NSE_CLOSE",
    "NSE_OPEN",
    "SCALE_FACTORS",
    "canonical_json_bytes",
    "date_as_datetime",
    "epoch_ms_to_datetime",
    "json_loads_strict",
    "maybe_gunzip",
    "normalize_money",
    "observation_fingerprint",
    "parse_aware_datetime",
    "parse_date_end_of_day_ist",
    "parse_date_label",
    "parse_decimal",
    "parse_percent_or_ratio",
    "parse_period_label",
    "scale_to_inr",
    "sha256_hex",
    "sha256_text",
    "slugify",
]
