"""Shared strict parser helpers.

Parsers never guess missing values: malformed rows become ``QuarantinedRecord``
entries with a stable reason code and fragment digest, while well-formed rows are
normalized into strict typed records.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from ..errors import MalformedPayloadError
from ..normalization import (
    IST,
    parse_aware_datetime,
    parse_date_end_of_day_ist,
    parse_date_label,
)
from ..records import NormalizedRecord, QuarantinedRecord, fragment_digest

PARSER_VERSION = "data-2026-12-23.1"

_DATE_ONLY = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$|^\d{1,2}[-/]\d{1,2}[-/]\d{4}$")


@dataclass
class ParseResult:
    records: list[NormalizedRecord] = field(default_factory=list)
    quarantined: list[QuarantinedRecord] = field(default_factory=list)

    def extend(self, other: ParseResult) -> None:
        self.records.extend(other.records)
        self.quarantined.extend(other.quarantined)

    @property
    def ok(self) -> bool:
        return bool(self.records)

    @property
    def quality_flags(self) -> list[str]:
        flags: set[str] = set()
        for record in self.records:
            flags.update(getattr(record, "quality_flags", ()))
        return sorted(flags)


def quarantine(
    *,
    source_id: str,
    locator: str,
    reason_code: str,
    detail: str,
    fragment: object,
) -> QuarantinedRecord:
    return QuarantinedRecord(
        source_id=source_id,
        source_locator=locator,
        reason_code=reason_code,
        detail=detail[:500],
        fragment_digest=fragment_digest(fragment),
    )


def parse_timestamp(value: Any, *, field_name: str, source_id: str) -> tuple[datetime | None, list[str]]:
    """Parse a timestamp field; date-only labels become conservative end-of-day IST."""

    if value is None or (isinstance(value, str) and not value.strip()):
        return None, [f"{field_name.upper()}_MISSING"]
    if isinstance(value, str):
        text = value.strip()
        if _DATE_ONLY.match(text):
            return parse_date_end_of_day_ist(text, field=field_name), [f"{field_name.upper()}_DATE_ONLY_END_OF_DAY_IST"]
        if ":" not in text and "T" not in text:
            day = parse_date_label(text, field=field_name)
            return parse_end_of_day(day), [f"{field_name.upper()}_DATE_ONLY_END_OF_DAY_IST"]
    parsed = parse_aware_datetime(value, field=field_name)
    return parsed, []


def parse_end_of_day(day: date) -> datetime:
    from ..normalization import date_as_datetime

    return date_as_datetime(day, end_of_day=True)


def parse_required_timestamp(value: Any, *, field_name: str) -> datetime:
    parsed, _ = parse_timestamp(value, field_name=field_name, source_id="")
    if parsed is None:
        raise MalformedPayloadError(f"Missing required {field_name}")
    return parsed


def parse_datetime_only(value: Any, *, field_name: str) -> datetime | None:
    """Parse an aware timestamp that must not be a date-only label."""

    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):
        text = value.strip()
        if _DATE_ONLY.match(text) or (":" not in text and "T" not in text):
            raise MalformedPayloadError(f"{field_name} must include a time and timezone")
    return parse_aware_datetime(value, field=field_name)


def decode_text(payload: bytes | str) -> str:
    if isinstance(payload, bytes):
        try:
            return payload.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise MalformedPayloadError("Payload is not valid UTF-8") from exc
    if isinstance(payload, str):
        return payload.lstrip("\ufeff")
    raise MalformedPayloadError("Payload must be bytes or str")


def parse_csv_rows(payload: bytes | str) -> list[dict[str, str]]:
    text = decode_text(payload)
    try:
        reader = csv.DictReader(text.splitlines())
        if reader.fieldnames is None:
            raise MalformedPayloadError("CSV payload has no header row")
        rows: list[dict[str, str]] = []
        for raw in reader:
            rows.append(
                {(key or "").strip().lower(): (value or "").strip() for key, value in raw.items() if key is not None}
            )
        return rows
    except csv.Error as exc:
        raise MalformedPayloadError("Malformed CSV payload") from exc


def csv_locator(index: int) -> str:
    return f"csv:row:{index + 2}"


def safe_text(value: Any) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return None


__all__ = [
    "IST",
    "PARSER_VERSION",
    "ParseResult",
    "csv_locator",
    "decode_text",
    "parse_csv_rows",
    "parse_datetime_only",
    "parse_end_of_day",
    "parse_required_timestamp",
    "parse_timestamp",
    "quarantine",
    "safe_text",
]
