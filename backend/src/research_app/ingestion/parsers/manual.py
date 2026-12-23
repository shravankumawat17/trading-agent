"""Parsers for owner-authorized manual/official imports.

Covers AMFI NAV text files, financial-statement fact CSVs, filing metadata CSVs
and macro/benchmark/commodity-reference series CSVs. These parsers perform no
network access; the import service enforces source policy and rights first.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from ..errors import MalformedPayloadError
from ..normalization import (
    SCALE_FACTORS,
    date_as_datetime,
    normalize_money,
    parse_aware_datetime,
    parse_date_label,
    parse_decimal,
)
from ..records import (
    NormalizedFiling,
    NormalizedFundamentalFact,
    NormalizedNav,
    NormalizedSeriesPoint,
)
from .common import (
    ParseResult,
    csv_locator,
    decode_text,
    parse_csv_rows,
    parse_timestamp,
    quarantine,
    safe_text,
)

_ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_PLAN_RE = re.compile(r"\b(direct|regular)\b", re.IGNORECASE)
_OPTION_RE = re.compile(r"\b(growth|idcw|dividend)\b", re.IGNORECASE)
_SERIES_PREFIX = {
    "macro": "macro:",
    "benchmark": "benchmark:",
    "commodity_reference": "reference:",
}
_MONEY_UNITS = {
    "inr",
    "rs",
    "rupee",
    "rupees",
    "paise",
    "crore",
    "cr",
    "lakh",
    "lakhs",
    "lac",
    "lacs",
    "million",
    "mn",
    "billion",
    "bn",
}
_SUPPORTED_SIMPLE_UNITS = {"percent", "%", "ratio", "count", "index", "text", "quantity", "shares"}
_SCOPE_MAP = {
    "consolidated": "consolidated",
    "cons": "consolidated",
    "standalone": "standalone",
    "stand": "standalone",
}


def validate_amfi_request_window(start: date, end: date, *, max_days: int = 90) -> None:
    """AMFI historical NAV downloads allow at most 90 days per request."""

    if end < start:
        raise ValueError("end date must not precede start date")
    if (end - start).days > max_days:
        raise ValueError(f"AMFI NAV request window exceeds {max_days} days")


def _amfi_plan_option(scheme_name: str, metadata: Mapping[str, str] | None) -> tuple[str | None, str | None]:
    meta = metadata or {}
    plan = safe_text(meta.get("plan"))
    option = safe_text(meta.get("option"))
    if plan is None:
        match = _PLAN_RE.search(scheme_name)
        if match:
            token = match.group(1).lower()
            plan = "direct" if token == "direct" else "regular"
    if option is None:
        match = _OPTION_RE.search(scheme_name)
        if match:
            token = match.group(1).lower()
            if token in {"idcw", "dividend"}:
                option = "idcw"
            else:
                option = "growth"
    return plan, option


def parse_amfi_nav_text(
    payload: bytes | str,
    *,
    retrieved_at: Any,
    source_url: str,
    source_id: str = "amfi",
    instrument_id_by_scheme: Mapping[str, str] | None = None,
    scheme_metadata: Mapping[str, Mapping[str, str]] | None = None,
) -> ParseResult:
    """Parse AMFI semicolon-delimited NAV text into normalized NAV observations."""

    result = ParseResult()
    retrieved = parse_aware_datetime(retrieved_at, field="retrieved_at")
    text = decode_text(payload)
    lines = text.splitlines()
    mapping = dict(instrument_id_by_scheme or {})
    metadata_by_scheme = dict(scheme_metadata or {})

    header_index: int | None = None
    columns: dict[str, int] = {}
    isin_columns: list[int] = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split(";")]
        lowered = [cell.casefold() for cell in cells]
        if any("scheme code" in cell for cell in lowered) and any("net asset value" in cell for cell in lowered):
            header_index = index
            for col, cell in enumerate(lowered):
                if "scheme code" in cell:
                    columns["scheme_code"] = col
                elif "scheme name" in cell:
                    columns["scheme_name"] = col
                elif "net asset value" in cell:
                    columns["nav"] = col
                elif cell == "date" or cell.endswith(" date"):
                    columns["date"] = col
                elif "isin" in cell:
                    isin_columns.append(col)
            break
    if header_index is None:
        raise MalformedPayloadError("AMFI NAV file header row was not found")
    missing = [name for name in ("scheme_code", "scheme_name", "nav", "date") if name not in columns]
    if missing:
        raise MalformedPayloadError(f"AMFI NAV header is missing required columns: {', '.join(missing)}")

    for offset, line in enumerate(lines[header_index + 1 :], start=header_index + 2):
        locator = f"line:{offset}"
        if not line.strip():
            continue
        if ";" not in line:
            # Scheme/fund section heading lines contain no semicolons.
            continue
        cells = [cell.strip() for cell in line.split(";")]
        if len(cells) <= max(columns.values()):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_NAV_ROW",
                    detail=f"expected at least {max(columns.values()) + 1} columns, got {len(cells)}",
                    fragment=line,
                )
            )
            continue
        scheme_code = cells[columns["scheme_code"]]
        scheme_name = cells[columns["scheme_name"]]
        nav_raw = cells[columns["nav"]]
        date_raw = cells[columns["date"]]
        if not scheme_code.isdigit():
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_SCHEME_CODE",
                    detail=f"scheme code is not numeric: {scheme_code!r}",
                    fragment=line,
                )
            )
            continue
        if not scheme_name:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_SCHEME_NAME",
                    detail="NAV row has no scheme name",
                    fragment=line,
                )
            )
            continue
        instrument_id = mapping.get(scheme_code)
        if instrument_id is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="UNKNOWN_SCHEME",
                    detail=f"scheme code {scheme_code!r} has no canonical instrument mapping",
                    fragment=line,
                )
            )
            continue
        isins: list[str] = []
        invalid_isins: list[str] = []
        for col in isin_columns:
            if col >= len(cells):
                continue
            cell = cells[col].upper()
            if not cell or cell in {"-", "NA", "N.A."}:
                continue
            if _ISIN_RE.match(cell):
                if cell not in isins:
                    isins.append(cell)
            else:
                invalid_isins.append(cell)
        if invalid_isins:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_ISIN",
                    detail=f"invalid ISIN value(s) {invalid_isins!r}",
                    fragment=line,
                )
            )
            continue
        try:
            nav = parse_decimal(nav_raw, field="nav")
            if nav <= 0:
                raise MalformedPayloadError("NAV must be positive")
            if nav_raw.upper() in {"N.A.", "NA", "-"}:
                raise MalformedPayloadError("NAV is not available")
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_NAV_VALUE",
                    detail=exc.message,
                    fragment=line,
                )
            )
            continue
        try:
            nav_day = parse_date_label(date_raw, field="nav_date")
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_NAV_DATE",
                    detail=exc.message,
                    fragment=line,
                )
            )
            continue
        nav_date = date_as_datetime(nav_day, end_of_day=True)
        plan, option = _amfi_plan_option(scheme_name, metadata_by_scheme.get(scheme_code))
        flags = [
            "NAV_DATE_ONLY_END_OF_DAY_IST",
            "NAV_IS_PUBLISHED_END_OF_DAY_VALUE",
            "NAV_NOT_REALTIME_PRICE",
        ]
        if plan is None:
            flags.append("SCHEME_PLAN_UNKNOWN")
        if option is None:
            flags.append("SCHEME_OPTION_UNKNOWN")
        result.records.append(
            NormalizedNav(
                instrument_id=instrument_id,
                scheme_code=scheme_code,
                scheme_name=scheme_name,
                plan=plan,
                option=option,
                isins=isins,
                nav=nav,
                nav_date=nav_date,
                available_at=nav_date,
                retrieved_at=retrieved,
                source_id=source_id,
                source_locator=locator,
                source_url=source_url,
                quality_flags=flags,
            )
        )
    return result


def _normalize_fact_unit(value: Any, unit_raw: Any, scale_raw: Any) -> tuple[Decimal, str, str | None]:
    if not isinstance(unit_raw, str) or not unit_raw.strip():
        raise MalformedPayloadError("Financial fact unit is required", code="MISSING_UNIT")
    unit_text = unit_raw.strip().lower()
    if unit_text in _MONEY_UNITS:
        value_dec, unit, scale = normalize_money(value, unit_raw, field="value")
        if scale_raw not in (None, ""):
            requested = str(scale_raw).strip().lower()
            if requested not in SCALE_FACTORS:
                raise MalformedPayloadError(f"Unknown scale {scale_raw!r}", code="INVALID_UNIT")
            if scale == "one":
                scale = requested
            elif requested != scale:
                raise MalformedPayloadError(f"Unit {unit_raw!r} and scale {scale_raw!r} disagree", code="INVALID_UNIT")
        return value_dec, unit, scale
    if unit_text in _SUPPORTED_SIMPLE_UNITS:
        value_dec = parse_decimal(value, field="value")
        normalized_unit = "percent" if unit_text in {"percent", "%"} else unit_text
        scale = "one" if scale_raw in (None, "") else str(scale_raw).strip().lower()
        if scale not in SCALE_FACTORS:
            raise MalformedPayloadError(f"Unknown scale {scale_raw!r}", code="INVALID_UNIT")
        return value_dec, normalized_unit, scale
    raise MalformedPayloadError(f"Unsupported unit {unit_raw!r}", code="INVALID_UNIT")


def _resolve_row_instrument(
    row: dict[str, str],
    *,
    default_instrument_id: str | None,
    resolver: Callable[[dict[str, str]], str | None] | None,
) -> str | None:
    explicit = safe_text(row.get("instrument_id"))
    if explicit:
        return explicit
    if resolver is not None:
        resolved = resolver(row)
        if resolved:
            return resolved
    return default_instrument_id


def parse_financial_facts_csv(
    payload: bytes | str,
    *,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "filings_manual",
    default_instrument_id: str | None = None,
    resolve_instrument: Callable[[dict[str, str]], str | None] | None = None,
) -> ParseResult:
    """Parse owner-supplied statement fact CSV preserving scope, scale and dates."""

    result = ParseResult()
    retrieved = parse_aware_datetime(retrieved_at, field="retrieved_at")
    rows = parse_csv_rows(payload)
    if rows:
        required = {"metric", "value", "unit", "period_end"}
        missing = required - set(rows[0])
        if missing:
            raise MalformedPayloadError(f"Financial facts CSV missing columns: {sorted(missing)}")
    for index, row in enumerate(rows):
        locator = csv_locator(index)
        instrument_id = _resolve_row_instrument(
            row, default_instrument_id=default_instrument_id, resolver=resolve_instrument
        )
        if not instrument_id:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="UNKNOWN_INSTRUMENT",
                    detail="row has no resolvable instrument_id",
                    fragment=row,
                )
            )
            continue
        metric = safe_text(row.get("metric"))
        if metric is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_METRIC",
                    detail="financial fact has no metric name",
                    fragment=row,
                )
            )
            continue
        raw_value = row.get("value")
        if raw_value is None or raw_value.strip() == "":
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_VALUE",
                    detail="financial fact has no value",
                    fragment=row,
                )
            )
            continue
        try:
            value, unit, scale = _normalize_fact_unit(raw_value, row.get("unit"), row.get("scale"))
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code=exc.code if exc.code != "MALFORMED_PAYLOAD" else "INVALID_FACT_VALUE",
                    detail=exc.message,
                    fragment=row,
                )
            )
            continue
        flags: list[str] = []
        try:
            period_end, end_flags = parse_timestamp(row.get("period_end"), field_name="period_end", source_id=source_id)
            if period_end is None:
                raise MalformedPayloadError("period_end is required")
            flags += [flag for flag in end_flags if "MISSING" not in flag]
            period_start = None
            if row.get("period_start"):
                start_text = row["period_start"].strip()
                try:
                    period_start = parse_aware_datetime(start_text, field="period_start")
                except MalformedPayloadError:
                    period_start = date_as_datetime(parse_date_label(start_text, field="period_start"))
                    flags.append("PERIOD_START_DATE_ONLY_IST")
            published_at, publish_flags = parse_timestamp(
                row.get("published_at"), field_name="published_at", source_id=source_id
            )
            flags += [flag for flag in publish_flags if "MISSING" not in flag]
            observed_at = None
            if row.get("observed_at"):
                observed_at, observed_flags = parse_timestamp(
                    row.get("observed_at"), field_name="observed_at", source_id=source_id
                )
                flags += [flag for flag in observed_flags if "MISSING" not in flag]
            if published_at is None:
                flags.append("PUBLICATION_TIME_UNKNOWN")
            if observed_at is None:
                observed_at = published_at or retrieved
                if published_at is None:
                    flags.append("OBSERVED_AT_RETRIEVAL_FALLBACK")
            scope_raw = row.get("statement_scope", "")
            scope: str | None = None
            if scope_raw:
                scope = _SCOPE_MAP.get(scope_raw.strip().casefold())
                if scope is None:
                    raise MalformedPayloadError(f"Unrecognized statement scope {scope_raw!r}")
            else:
                flags.append("STATEMENT_SCOPE_MISSING")
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_FACT_DATES",
                    detail=exc.message,
                    fragment=row,
                )
            )
            continue
        provider_record_id = row.get("provider_record_id") or (
            f"{metric}:{period_end.isoformat()}:{scope or 'unknown'}"
        )
        result.records.append(
            NormalizedFundamentalFact(
                instrument_id=instrument_id,
                metric=metric,
                value=value,
                unit=unit,
                scale=scale,
                statement_scope=scope,  # type: ignore[arg-type]
                period_start=period_start,
                period_end=period_end,
                published_at=published_at,
                observed_at=observed_at,
                retrieved_at=retrieved,
                provider_record_id=provider_record_id,
                source_id=source_id,
                source_locator=locator,
                source_url=row.get("url") or source_url,
                quality_flags=sorted(set(flags)),
            )
        )
    return result


def parse_filings_csv(
    payload: bytes | str,
    *,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "filings_manual",
    default_instrument_id: str | None = None,
    resolve_instrument: Callable[[dict[str, str]], str | None] | None = None,
) -> ParseResult:
    """Parse filing metadata CSV; no full document text is copied."""

    result = ParseResult()
    retrieved = parse_aware_datetime(retrieved_at, field="retrieved_at")
    rows = parse_csv_rows(payload)
    if rows:
        missing = {"filing_type", "title"} - set(rows[0])
        if missing:
            raise MalformedPayloadError(f"Filings CSV missing columns: {sorted(missing)}")
    for index, row in enumerate(rows):
        locator = csv_locator(index)
        instrument_id = _resolve_row_instrument(
            row, default_instrument_id=default_instrument_id, resolver=resolve_instrument
        )
        if not instrument_id:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="UNKNOWN_INSTRUMENT",
                    detail="filing row has no resolvable instrument_id",
                    fragment=row,
                )
            )
            continue
        filing_type = safe_text(row.get("filing_type"))
        title = safe_text(row.get("title"))
        if filing_type is None or title is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_FILING_FIELD",
                    detail="filing row requires filing_type and title",
                    fragment=row,
                )
            )
            continue
        try:
            published_at, flags = parse_timestamp(
                row.get("published_at"), field_name="published_at", source_id=source_id
            )
            flags = [flag for flag in flags if "MISSING" not in flag]
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_PUBLISHED_AT",
                    detail=exc.message,
                    fragment=row,
                )
            )
            continue
        if published_at is None:
            flags.append("PUBLICATION_TIME_UNKNOWN")
        result.records.append(
            NormalizedFiling(
                instrument_id=instrument_id,
                filing_type=filing_type,
                title=title,
                published_at=published_at,
                retrieved_at=retrieved,
                source_id=source_id,
                source_locator=locator,
                source_url=row.get("url") or source_url,
                quality_flags=sorted(set(flags)),
            )
        )
    return result


def parse_series_csv(
    payload: bytes | str,
    *,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "owner_attested",
) -> ParseResult:
    """Parse macro/benchmark/commodity-reference series CSV with release timing."""

    result = ParseResult()
    retrieved = parse_aware_datetime(retrieved_at, field="retrieved_at")
    rows = parse_csv_rows(payload)
    if rows:
        required = {"series_id", "capability", "value", "unit"}
        missing = required - set(rows[0])
        if missing:
            raise MalformedPayloadError(f"Series CSV missing columns: {sorted(missing)}")
    for index, row in enumerate(rows):
        locator = csv_locator(index)
        series_id = safe_text(row.get("series_id"))
        capability = (safe_text(row.get("capability")) or "").lower()
        if capability not in _SERIES_PREFIX:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="UNSUPPORTED_SERIES_CAPABILITY",
                    detail=f"capability {capability!r} must be macro, benchmark or commodity_reference",
                    fragment=row,
                )
            )
            continue
        prefix = _SERIES_PREFIX[capability]
        if series_id is None or not series_id.startswith(prefix) or len(series_id) == len(prefix):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_SERIES_ID_PREFIX",
                    detail=f"series_id {series_id!r} must start with {prefix!r} and not be an investable instrument id",
                    fragment=row,
                )
            )
            continue
        try:
            value_raw = row.get("value")
            if value_raw is None or value_raw.strip() == "":
                raise MalformedPayloadError("Missing value")
            value_dec, unit_name, scale_name = _normalize_series_unit(value_raw, row.get("unit"), row.get("scale"))
        except MalformedPayloadError as exc:
            reason = "INVALID_UNIT" if exc.code == "INVALID_UNIT" else "INVALID_SERIES_VALUE"
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code=reason,
                    detail=exc.message,
                    fragment=row,
                )
            )
            continue
        flags: list[str] = []
        try:
            period_start = None
            period_end = None
            if row.get("period_start"):
                period_start = _parse_start_date(row["period_start"], flags, "period_start")
            if row.get("period_end"):
                period_end, end_flags = parse_timestamp(row["period_end"], field_name="period_end", source_id=source_id)
                flags += [flag for flag in end_flags if "MISSING" not in flag]
            released_at, release_flags = parse_timestamp(
                row.get("released_at"), field_name="released_at", source_id=source_id
            )
            flags += [flag for flag in release_flags if "MISSING" not in flag]
            if released_at is None:
                flags.append("RELEASE_TIME_UNKNOWN")
            observed_at, observed_flags = parse_timestamp(
                row.get("observed_at"), field_name="observed_at", source_id=source_id
            )
            flags += [flag for flag in observed_flags if "MISSING" not in flag]
            if observed_at is None:
                observed_at = released_at or retrieved
                flags.append("OBSERVED_AT_RETRIEVAL_FALLBACK" if released_at is None else "OBSERVED_AT_RELEASE_TIME")
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_SERIES_DATE",
                    detail=exc.message,
                    fragment=row,
                )
            )
            continue
        row_source = safe_text(row.get("source_id")) or source_id
        result.records.append(
            NormalizedSeriesPoint(
                series_id=series_id,
                capability=capability,  # type: ignore[arg-type]
                value=value_dec,
                unit=unit_name,
                currency=safe_text(row.get("currency")),
                scale=scale_name,
                period_start=period_start,
                period_end=period_end,
                observed_at=observed_at,
                released_at=released_at,
                vintage=safe_text(row.get("vintage")),
                retrieved_at=retrieved,
                source_id=row_source,
                source_locator=locator,
                source_url=row.get("url") or source_url,
                quality_flags=sorted(set(flags)),
            )
        )
    return result


def _parse_start_date(value: str, flags: list[str], field_name: str) -> datetime:
    try:
        return parse_aware_datetime(value, field=field_name)
    except MalformedPayloadError:
        day = parse_date_label(value, field=field_name)
        flags.append(f"{field_name.upper()}_DATE_ONLY_IST")
        return date_as_datetime(day)


def _normalize_series_unit(value: Any, unit_raw: Any, scale_raw: Any) -> tuple[Decimal, str, str | None]:
    if not isinstance(unit_raw, str) or not unit_raw.strip():
        raise MalformedPayloadError("Series unit is required", code="MISSING_UNIT")
    unit_text = unit_raw.strip().lower()
    if unit_text in _MONEY_UNITS:
        if isinstance(value, str) and value.strip() == "":
            raise MalformedPayloadError("Missing series value")
        return normalize_money(value, unit_raw, field="value")
    if unit_text in _SUPPORTED_SIMPLE_UNITS:
        if isinstance(value, str) and value.strip() == "":
            raise MalformedPayloadError("Missing series value")
        value_dec = parse_decimal(value, field="value")
        normalized = "percent" if unit_text in {"percent", "%"} else unit_text
        scale = "one" if scale_raw in (None, "") else str(scale_raw).strip().lower()
        if scale not in SCALE_FACTORS:
            raise MalformedPayloadError(f"Unknown scale {scale_raw!r}", code="INVALID_UNIT")
        return value_dec, normalized, scale
    raise MalformedPayloadError(f"Unsupported unit {unit_raw!r}", code="INVALID_UNIT")


__all__ = [
    "parse_amfi_nav_text",
    "parse_filings_csv",
    "parse_financial_facts_csv",
    "parse_series_csv",
    "validate_amfi_request_window",
]
