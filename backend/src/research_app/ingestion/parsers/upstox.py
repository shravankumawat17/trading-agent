"""Strict parsers for documented Upstox read-only API payloads.

Supported payload families: historical V3 candles, full-market quote snapshots,
income statement, key ratios, corporate actions and news. Row-level problems are
quarantined with a stable reason code; point-in-time uncertainty is flagged rather
than guessed.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

from ..candles import CandleInterval, candle_period_end, parse_candle_interval
from ..errors import MalformedPayloadError
from ..normalization import (
    SCALE_FACTORS,
    json_loads_strict,
    normalize_money,
    parse_aware_datetime,
    parse_decimal,
    parse_period_label,
    sha256_text,
)
from ..records import (
    NormalizedBar,
    NormalizedCorporateAction,
    NormalizedFundamentalFact,
    NormalizedNewsItem,
    NormalizedQuote,
)
from .common import ParseResult, parse_timestamp, quarantine, safe_text

_MONETARY_METRICS = frozenset(
    {
        "revenue",
        "total_revenue",
        "operating_revenue",
        "expenses",
        "total_expenses",
        "operating_profit",
        "ebitda",
        "depreciation",
        "finance_cost",
        "interest_expense",
        "profit_before_tax",
        "tax_expense",
        "net_profit",
        "profit_after_tax",
        "eps",
        "basic_eps",
        "diluted_eps",
        "dividend",
        "market_cap",
        "enterprise_value",
        "total_assets",
        "total_liabilities",
        "net_worth",
    }
)
_RATIO_METRICS = frozenset(
    {
        "pe_ratio",
        "pb_ratio",
        "roe",
        "roce",
        "roa",
        "debt_to_equity",
        "dividend_yield",
        "ev_ebitda",
        "net_profit_margin",
        "operating_margin",
        "current_ratio",
        "quick_ratio",
        "interest_coverage",
    }
)
_FUNDAMENTAL_META_KEYS = frozenset(
    {
        "period",
        "fiscal_period",
        "period_label",
        "time_period",
        "statement_scope",
        "scope",
        "type",
        "statement_type",
        "published_at",
        "filing_date",
        "announcement_date",
        "filed_at",
        "observed_at",
        "unit",
        "scale",
        "currency",
        "metrics",
        "provider_record_id",
    }
)
_SCOPE_MAP = {
    "consolidated": "consolidated",
    "cons": "consolidated",
    "standalone": "standalone",
    "stand": "standalone",
}


def _decode(payload: Any) -> Any:
    if isinstance(payload, (bytes, str)):
        decoded = json_loads_strict(payload)
    else:
        decoded = payload
    if isinstance(decoded, dict) and "status" in decoded:
        status = decoded.get("status")
        if status not in {"success", "ok"}:
            raise MalformedPayloadError(f"Upstox payload status is not success: {status!r}")
    return decoded


def _data_container(payload: Any) -> Any:
    decoded = _decode(payload)
    if isinstance(decoded, dict) and "data" in decoded:
        return decoded["data"]
    return decoded


def _aware_retrieved_at(value: Any) -> datetime:
    return parse_aware_datetime(value, field="retrieved_at")


def parse_upstox_candles(
    payload: Any,
    *,
    instrument_id: str,
    interval: str | CandleInterval,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "upstox",
    adjustment_basis: str = "raw",
    newest_first: bool | None = False,
) -> ParseResult:
    """Parse Upstox historical V3 candle arrays ``[ts, o, h, l, c, v, oi?]``."""

    result = ParseResult()
    parsed_interval = parse_candle_interval(interval) if isinstance(interval, str) else interval
    retrieved = _aware_retrieved_at(retrieved_at)
    container = _data_container(payload)
    if isinstance(container, dict) and "candles" in container:
        rows = container["candles"]
    elif isinstance(container, list):
        rows = container
    else:
        raise MalformedPayloadError("Upstox candle payload must contain a candles array")
    if not isinstance(rows, list):
        raise MalformedPayloadError("Upstox candles field must be an array")

    previous_timestamp: datetime | None = None
    for index, raw in enumerate(rows):
        locator = f"data.candles[{index}]"
        try:
            if isinstance(raw, dict):
                timestamp_raw = raw.get("timestamp", raw.get("t"))
                open_raw, high_raw, low_raw, close_raw = (
                    raw.get("open"),
                    raw.get("high"),
                    raw.get("low"),
                    raw.get("close"),
                )
                volume_raw = raw.get("volume")
                open_interest_raw = raw.get("open_interest", raw.get("oi"))
            elif isinstance(raw, (list, tuple)):
                if len(raw) < 6:
                    raise MalformedPayloadError("Candle array must have at least 6 values")
                timestamp_raw, open_raw, high_raw, low_raw, close_raw, volume_raw = raw[:6]
                open_interest_raw = raw[6] if len(raw) > 6 else None
            else:
                raise MalformedPayloadError("Candle row must be an array or object")
            timestamp = parse_aware_datetime(timestamp_raw, field="timestamp")
            if newest_first is None and previous_timestamp is not None and timestamp != previous_timestamp:
                newest_first = timestamp < previous_timestamp
            out_of_order = previous_timestamp is not None and (
                timestamp >= previous_timestamp if newest_first else timestamp <= previous_timestamp
            )
            if out_of_order:
                code = "DUPLICATE_CANDLE_TIMESTAMP" if timestamp == previous_timestamp else "CANDLE_OUT_OF_ORDER"
                result.quarantined.append(
                    quarantine(
                        source_id=source_id,
                        locator=locator,
                        reason_code=code,
                        detail=f"timestamp {timestamp.isoformat()} does not follow {previous_timestamp.isoformat()}",
                        fragment=raw,
                    )
                )
                continue
            open_, high, low, close = (
                parse_decimal(open_raw, field="open"),
                parse_decimal(high_raw, field="high"),
                parse_decimal(low_raw, field="low"),
                parse_decimal(close_raw, field="close"),
            )
            if min(open_, high, low, close) <= 0:
                raise MalformedPayloadError("OHLC prices must be positive")
            if high < max(open_, close, low) or low > min(open_, close, high):
                raise MalformedPayloadError("OHLC bounds are inconsistent")
            volume: Decimal | None = None
            if volume_raw is not None:
                volume = parse_decimal(volume_raw, field="volume", allow_negative=False)
            open_interest: Decimal | None = None
            if open_interest_raw is not None:
                open_interest = parse_decimal(open_interest_raw, field="open_interest", allow_negative=False)
            period_end = candle_period_end(timestamp, parsed_interval)
            if adjustment_basis not in {"raw", "adjusted", "total_return"}:
                raise MalformedPayloadError(f"Invalid adjustment basis {adjustment_basis!r}")
            result.records.append(
                NormalizedBar(
                    instrument_id=instrument_id,
                    interval=parsed_interval.canonical,
                    timestamp=timestamp,
                    period_end=period_end,
                    open=open_,
                    high=high,
                    low=low,
                    close=close,
                    volume=volume,
                    open_interest=open_interest,
                    adjustment_basis=adjustment_basis,  # type: ignore[arg-type]
                    source_id=source_id,
                    source_locator=locator,
                    source_url=source_url,
                    retrieved_at=retrieved,
                )
            )
            previous_timestamp = timestamp
        except MalformedPayloadError as exc:
            code = exc.code if exc.code != "MALFORMED_PAYLOAD" else "MALFORMED_CANDLE"
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code=code,
                    detail=exc.message,
                    fragment=raw,
                )
            )
    return result


def _validate_optional_ohlc(
    row: dict[str, Any], *, source_id: str, locator: str, result: ParseResult
) -> tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]:
    ohlc = row.get("ohlc")
    if ohlc is None:
        return None, None, None, None
    if not isinstance(ohlc, dict):
        result.quarantined.append(
            quarantine(
                source_id=source_id,
                locator=f"{locator}.ohlc",
                reason_code="MALFORMED_OHLC",
                detail="ohlc must be an object",
                fragment=ohlc,
            )
        )
        return None, None, None, None
    values: list[Decimal | None] = []
    for key in ("open", "high", "low", "close"):
        raw = ohlc.get(key)
        values.append(parse_decimal(raw, field=key) if raw is not None else None)
    open_, high, low, close = values
    if high is not None and low is not None and high < low:
        raise MalformedPayloadError("Quote OHLC high is below low")
    for value in values:
        if value is not None and value < 0:
            raise MalformedPayloadError("Quote OHLC values must be nonnegative")
    return open_, high, low, close


def parse_upstox_quotes(
    payload: Any,
    *,
    instrument_id_by_key: Mapping[str, str],
    source_url: str,
    retrieved_at: Any,
    source_id: str = "upstox",
) -> ParseResult:
    """Parse Upstox full-market quote response keyed by provider instrument key."""

    result = ParseResult()
    retrieved = _aware_retrieved_at(retrieved_at)
    container = _data_container(payload)
    if not isinstance(container, dict):
        raise MalformedPayloadError("Upstox quote payload must contain an object of quote rows")
    for key in sorted(container):
        locator = f"data.{key}"
        raw = container[key]
        if not isinstance(raw, dict):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_QUOTE_ROW",
                    detail="quote row must be an object",
                    fragment=raw,
                )
            )
            continue
        instrument_id = instrument_id_by_key.get(key) or instrument_id_by_key.get(raw.get("instrument_token", ""))
        if instrument_id is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="UNKNOWN_QUOTE_KEY",
                    detail=f"no instrument mapped for quote key {key!r}",
                    fragment=raw,
                )
            )
            continue
        try:
            last_price = parse_decimal(raw.get("last_price"), field="last_price")
            if last_price <= 0:
                raise MalformedPayloadError("last_price must be positive")
            # Quote timestamp is the response-generation time. Freshness and research
            # cutoff must use the last actual trade when the provider supplies it.
            last_trade = raw.get("last_trade_time")
            observed_raw = last_trade if last_trade is not None and last_trade != "" else raw.get("timestamp")
            if isinstance(observed_raw, str) and observed_raw.lstrip("-").isdigit():
                observed_raw = int(observed_raw)
            flags: list[str] = []
            if observed_raw is None:
                observed_at = retrieved
                flags.append("OBSERVED_AT_RETRIEVAL_FALLBACK")
            else:
                observed_at = parse_aware_datetime(observed_raw, field="observed_at")
            volume: Decimal | None = None
            if raw.get("volume") is not None:
                volume = parse_decimal(raw.get("volume"), field="volume", allow_negative=False)
            open_, high, low, close = _validate_optional_ohlc(raw, source_id=source_id, locator=locator, result=result)
            if raw.get("ohlc") is not None and not isinstance(raw.get("ohlc"), dict):
                flags.append("OHLC_DROPPED")
            result.records.append(
                NormalizedQuote(
                    instrument_id=instrument_id,
                    last_price=last_price,
                    observed_at=observed_at,
                    retrieved_at=retrieved,
                    volume=volume,
                    open=open_,
                    high=high,
                    low=low,
                    close=close,
                    provider_record_id=key,
                    source_id=source_id,
                    source_locator=locator,
                    source_url=source_url,
                    status="ok",
                    quality_flags=flags,
                )
            )
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code=exc.code if exc.code != "MALFORMED_PAYLOAD" else "MALFORMED_QUOTE",
                    detail=exc.message,
                    fragment=raw,
                )
            )
    return result


def _extract_rows(payload: Any, *, list_keys: tuple[str, ...]) -> list[Any]:
    container = _data_container(payload)
    if isinstance(container, list):
        return container
    if isinstance(container, dict):
        for key in list_keys:
            value = container.get(key)
            if isinstance(value, list):
                return value
        if container and all(isinstance(value, dict) for value in container.values()):
            rows: list[Any] = []
            for key in sorted(container):
                row = dict(container[key])
                row.setdefault("period", key)
                rows.append(row)
            return rows
    raise MalformedPayloadError("Upstox payload does not contain a recognized row array")


def _scope_from_row(row: dict[str, Any]) -> tuple[str | None, list[str]]:
    raw = row.get("statement_scope", row.get("scope", row.get("type", row.get("statement_type"))))
    if raw is None:
        return None, ["STATEMENT_SCOPE_MISSING"]
    if not isinstance(raw, str) or not raw.strip():
        raise MalformedPayloadError("statement scope must be a string")
    normalized = _SCOPE_MAP.get(raw.strip().casefold())
    if normalized is None:
        raise MalformedPayloadError(f"Unrecognized statement scope {raw!r}")
    return normalized, []


def _metric_value(
    metric: str,
    raw_value: Any,
    *,
    row_unit: Any,
    row_scale: Any,
    locator: str,
    source_id: str,
    result: ParseResult,
) -> tuple[Decimal, str, str | None, list[str]] | None:
    flags: list[str] = []
    try:
        if isinstance(raw_value, str) and raw_value.strip().endswith("%"):
            value = parse_decimal(raw_value.strip()[:-1], field=metric)
            return value, "percent", "one", flags
        if row_unit is not None:
            unit_text = str(row_unit).strip().lower()
            if unit_text in {
                "inr",
                "rs",
                "rupee",
                "rupees",
                "paise",
                "crore",
                "cr",
                "lakh",
                "lacs",
                "million",
                "mn",
                "billion",
                "bn",
            }:
                value, unit, scale = normalize_money(raw_value, row_unit, field=metric)
                if row_scale is not None:
                    requested_scale = str(row_scale).strip().lower()
                    if requested_scale not in SCALE_FACTORS:
                        raise MalformedPayloadError(f"Unknown scale {row_scale!r}", code="INVALID_UNIT")
                    if scale == "one":
                        scale = requested_scale
                    elif requested_scale != scale:
                        raise MalformedPayloadError(
                            f"Unit {row_unit!r} and scale {row_scale!r} disagree", code="INVALID_UNIT"
                        )
                return value, unit, scale, flags
            if unit_text in {"percent", "%"}:
                value = parse_decimal(raw_value, field=metric)
                return value, "percent", "one", flags
            if unit_text in {"ratio", "count", "text", "index"}:
                value = parse_decimal(raw_value, field=metric)
                return value, unit_text, str(row_scale or "one"), flags
            raise MalformedPayloadError(f"Unsupported unit {row_unit!r}", code="INVALID_UNIT")
        if metric in _MONETARY_METRICS:
            value, unit, scale = normalize_money(raw_value, "INR", field=metric)
            if row_scale is not None:
                requested_scale = str(row_scale).strip().lower()
                if requested_scale not in SCALE_FACTORS:
                    raise MalformedPayloadError(f"Unknown scale {row_scale!r}", code="INVALID_UNIT")
                scale = requested_scale
            return value, unit, scale, flags
        if metric in _RATIO_METRICS:
            value = parse_decimal(raw_value, field=metric)
            return value, "ratio", "one", flags
        result.quarantined.append(
            quarantine(
                source_id=source_id,
                locator=locator,
                reason_code="MISSING_UNIT",
                detail=f"metric {metric!r} requires an explicit unit",
                fragment={"metric": metric, "value": raw_value},
            )
        )
        return None
    except MalformedPayloadError as exc:
        result.quarantined.append(
            quarantine(
                source_id=source_id,
                locator=locator,
                reason_code=exc.code if exc.code != "MALFORMED_PAYLOAD" else "MALFORMED_METRIC_VALUE",
                detail=exc.message,
                fragment={"metric": metric, "value": raw_value},
            )
        )
        return None


def _parse_fundamental_rows(
    payload: Any,
    *,
    instrument_id: str,
    source_url: str,
    retrieved_at: Any,
    source_id: str,
    time_period: str,
    list_keys: tuple[str, ...],
    metric_fields: Iterable[str] | None,
    capability_flags: tuple[str, ...],
) -> ParseResult:
    result = ParseResult()
    retrieved = _aware_retrieved_at(retrieved_at)
    rows = _extract_rows(payload, list_keys=list_keys)
    allowed_metrics = set(metric_fields) if metric_fields is not None else (_MONETARY_METRICS | _RATIO_METRICS)
    for index, raw in enumerate(rows):
        locator = f"data.rows[{index}]"
        if not isinstance(raw, dict):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_STATEMENT_ROW",
                    detail="statement row must be an object",
                    fragment=raw,
                )
            )
            continue
        period_label = raw.get("period", raw.get("fiscal_period", raw.get("period_label")))
        if period_label is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_PERIOD",
                    detail="statement row has no fiscal period label",
                    fragment=raw,
                )
            )
            continue
        is_snapshot_period = isinstance(period_label, str) and period_label.strip().lower() in {
            "current",
            "snapshot",
            "latest",
        }
        try:
            if is_snapshot_period:
                period_start = None
                period_end = retrieved
                period_flags = ["CURRENT_SNAPSHOT_PERIOD_END_AT_RETRIEVAL", "PERIOD_UNKNOWN_CURRENT_SNAPSHOT"]
            else:
                row_period = str(raw.get("time_period") or time_period)
                period_start, period_end = parse_period_label(period_label, time_period=row_period)
                period_flags = []
            scope, scope_flags = _scope_from_row(raw)
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code=exc.code if exc.code != "MALFORMED_PAYLOAD" else "MALFORMED_PERIOD",
                    detail=exc.message,
                    fragment=raw,
                )
            )
            continue

        published_raw = raw.get(
            "published_at", raw.get("filing_date", raw.get("announcement_date", raw.get("filed_at")))
        )
        try:
            published_at, publish_flags = parse_timestamp(published_raw, field_name="published_at", source_id=source_id)
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_PUBLISHED_AT",
                    detail=exc.message,
                    fragment=raw,
                )
            )
            continue
        base_flags = list(capability_flags) + period_flags + scope_flags
        if published_at is None:
            published_at = None
            publish_flags = ["PUBLICATION_TIME_UNKNOWN"]
            observed_at = retrieved
            base_flags.append("OBSERVED_AT_RETRIEVAL_FALLBACK")
        else:
            observed_at = published_at
        base_flags += publish_flags

        metrics: dict[str, Any] = {}
        for field_name in sorted(allowed_metrics):
            if field_name in raw and raw[field_name] is not None:
                metrics[field_name] = raw[field_name]
        nested = raw.get("metrics")
        if isinstance(nested, dict):
            for field_name in sorted(allowed_metrics):
                if field_name in nested and nested[field_name] is not None:
                    metrics[field_name] = nested[field_name]
        # Single-metric tall rows.
        if isinstance(raw.get("metric"), str) and "value" in raw:
            metrics[raw["metric"].strip()] = raw.get("value")
        if not metrics:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="NO_RECOGNIZED_METRICS",
                    detail="statement row contained no mapped metric fields",
                    fragment=raw,
                )
            )
            continue
        row_unit = raw.get("unit")
        row_scale = raw.get("scale")
        for metric, raw_value in sorted(metrics.items()):
            metric_locator = f"{locator}.{metric}"
            converted = _metric_value(
                metric,
                raw_value,
                row_unit=row_unit,
                row_scale=row_scale,
                locator=metric_locator,
                source_id=source_id,
                result=result,
            )
            if converted is None:
                continue
            value, unit, scale, metric_flags = converted
            period_text = str(period_label).strip()
            scope_token = scope or "unknown"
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
                    provider_record_id=f"{period_text}:{metric}:{scope_token}",
                    source_id=source_id,
                    source_locator=metric_locator,
                    source_url=source_url,
                    quality_flags=sorted(set(base_flags + metric_flags)),
                )
            )
    return result


def parse_upstox_income_statement(
    payload: Any,
    *,
    instrument_id: str,
    source_url: str,
    retrieved_at: Any,
    time_period: str = "yearly",
    source_id: str = "upstox",
    metric_fields: Iterable[str] | None = None,
) -> ParseResult:
    return _parse_fundamental_rows(
        payload,
        instrument_id=instrument_id,
        source_url=source_url,
        retrieved_at=retrieved_at,
        source_id=source_id,
        time_period=time_period,
        list_keys=("income_statement", "statements", "results", "rows"),
        metric_fields=metric_fields,
        capability_flags=(),
    )


def parse_upstox_key_ratios(
    payload: Any,
    *,
    instrument_id: str,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "upstox",
    metric_fields: Iterable[str] | None = None,
) -> ParseResult:
    return _parse_fundamental_rows(
        payload,
        instrument_id=instrument_id,
        source_url=source_url,
        retrieved_at=retrieved_at,
        source_id=source_id,
        time_period="yearly",
        list_keys=("key_ratios", "ratios", "results", "rows"),
        metric_fields=metric_fields,
        capability_flags=("CURRENT_SNAPSHOT_NO_AS_OF",),
    )


def parse_upstox_corporate_actions(
    payload: Any,
    *,
    instrument_id: str,
    source_url: str,
    retrieved_at: Any,
    source_id: str = "upstox",
) -> ParseResult:
    result = ParseResult()
    retrieved = _aware_retrieved_at(retrieved_at)
    rows = _extract_rows(payload, list_keys=("corporate_actions", "actions", "results", "rows"))
    for index, raw in enumerate(rows):
        locator = f"data.rows[{index}]"
        if not isinstance(raw, dict):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_ACTION_ROW",
                    detail="corporate action row must be an object",
                    fragment=raw,
                )
            )
            continue
        action_name = safe_text(raw.get("name", raw.get("action_type", raw.get("subject"))))
        if action_name is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_ACTION_NAME",
                    detail="corporate action has no name",
                    fragment=raw,
                )
            )
            continue
        try:
            flags: list[str] = []
            ex_date, ex_flags = parse_timestamp(raw.get("ex_date"), field_name="ex_date", source_id=source_id)
            announcement_date, announcement_flags = parse_timestamp(
                raw.get("announcement_date", raw.get("announcement")),
                field_name="announcement_date",
                source_id=source_id,
            )
            record_date, record_flags = parse_timestamp(
                raw.get("record_date"), field_name="record_date", source_id=source_id
            )
            flags += [flag for flag in ex_flags + announcement_flags + record_flags if "MISSING" not in flag]
            if announcement_date is None:
                flags.append("PUBLICATION_TIME_UNKNOWN")
            amount: Decimal | None = None
            amount_raw = raw.get("amount", raw.get("dividend_amount"))
            if amount_raw is not None:
                amount = parse_decimal(amount_raw, field="amount", allow_negative=False)
                amount_unit = raw.get("amount_unit")
                if amount_unit is not None:
                    amount, _, _ = normalize_money(amount_raw, amount_unit, field="amount")
            ratio = safe_text(raw.get("ratio"))
            details: dict[str, str] = {}
            for key in sorted(raw):
                if key in {
                    "name",
                    "action_type",
                    "subject",
                    "ex_date",
                    "announcement_date",
                    "announcement",
                    "record_date",
                    "amount",
                    "dividend_amount",
                    "amount_unit",
                    "ratio",
                }:
                    continue
                value = raw[key]
                if isinstance(value, (str, int, float, bool)):
                    details[str(key)] = str(value)
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_CORPORATE_ACTION",
                    detail=exc.message,
                    fragment=raw,
                )
            )
            continue
        action_type = safe_text(raw.get("action_type")) or action_name.split()[0].strip().lower()
        result.records.append(
            NormalizedCorporateAction(
                instrument_id=instrument_id,
                action_type=action_type,
                raw_name=action_name,
                ex_date=ex_date,
                announcement_date=announcement_date,
                record_date=record_date,
                amount=amount,
                ratio=ratio,
                details=details,
                retrieved_at=retrieved,
                source_id=source_id,
                source_locator=locator,
                source_url=source_url,
                quality_flags=sorted(set(flags)),
            )
        )
    return result


def parse_upstox_news(
    payload: Any,
    *,
    source_url: str,
    retrieved_at: Any,
    instrument_id_by_key: Mapping[str, str] | None = None,
    instrument_id: str | None = None,
    source_id: str = "upstox",
) -> ParseResult:
    result = ParseResult()
    retrieved = _aware_retrieved_at(retrieved_at)
    rows = _extract_rows(payload, list_keys=("news", "results", "articles", "rows"))
    key_map = dict(instrument_id_by_key or {})
    seen_groups: set[str] = set()
    for index, raw in enumerate(rows):
        locator = f"data.rows[{index}]"
        if not isinstance(raw, dict):
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MALFORMED_NEWS_ROW",
                    detail="news row must be an object",
                    fragment=raw,
                )
            )
            continue
        headline = safe_text(raw.get("headline", raw.get("title")))
        if headline is None:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="MISSING_HEADLINE",
                    detail="news item has no headline",
                    fragment=raw,
                )
            )
            continue
        try:
            published_at, publish_flags = parse_timestamp(
                raw.get("published_at", raw.get("published")), field_name="published_at", source_id=source_id
            )
            if published_at is None:
                raise MalformedPayloadError("news item has no published_at")
        except MalformedPayloadError as exc:
            result.quarantined.append(
                quarantine(
                    source_id=source_id,
                    locator=locator,
                    reason_code="INVALID_NEWS_PUBLISHED_AT",
                    detail=exc.message,
                    fragment=raw,
                )
            )
            continue
        keys_raw = raw.get("instrument_keys", raw.get("instrument_key"))
        keys: list[str]
        if isinstance(keys_raw, str):
            keys = [keys_raw]
        elif isinstance(keys_raw, list):
            keys = [str(item) for item in keys_raw if isinstance(item, str) and item.strip()]
        else:
            keys = []
        mapped: list[str] = []
        if keys:
            for key in keys:
                mapped_id = key_map.get(key)
                if mapped_id is None:
                    result.quarantined.append(
                        quarantine(
                            source_id=source_id,
                            locator=locator,
                            reason_code="UNKNOWN_NEWS_INSTRUMENT_KEY",
                            detail=f"no instrument mapped for news key {key!r}",
                            fragment={"key": key, "headline": headline},
                        )
                    )
                elif mapped_id not in mapped:
                    mapped.append(mapped_id)
        elif instrument_id is not None:
            mapped = [instrument_id]
        if not mapped:
            if not keys:
                result.quarantined.append(
                    quarantine(
                        source_id=source_id,
                        locator=locator,
                        reason_code="MISSING_NEWS_INSTRUMENT",
                        detail="news item has no mapped instrument",
                        fragment=raw,
                    )
                )
            continue
        summary = safe_text(raw.get("summary", raw.get("description")))
        article_link = safe_text(raw.get("article_link", raw.get("link", raw.get("url"))))
        group = sha256_text(f"{headline.casefold()}|{article_link or ''}")[:16]
        flags = list(publish_flags)
        if group in seen_groups:
            flags.append("DUPLICATE_NEWS_ITEM")
        seen_groups.add(group)
        for mapped_id in mapped:
            result.records.append(
                NormalizedNewsItem(
                    instrument_id=mapped_id,
                    headline=headline,
                    summary=summary,
                    article_link=article_link,
                    published_at=published_at,
                    retrieved_at=retrieved,
                    duplicate_group=group,
                    source_id=source_id,
                    source_locator=locator,
                    source_url=source_url,
                    quality_flags=sorted(set(flags)),
                )
            )
    return result


__all__ = [
    "parse_upstox_candles",
    "parse_upstox_corporate_actions",
    "parse_upstox_income_statement",
    "parse_upstox_key_ratios",
    "parse_upstox_news",
    "parse_upstox_quotes",
]
