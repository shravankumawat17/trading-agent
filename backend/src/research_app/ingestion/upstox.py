"""Upstox read-only provider adapter implementing G0 ``MarketDataAdapter``.

Endpoints, schema assumptions, rate limits and entitlement rules were checked
against official Upstox developer documentation on 2026-12-23. The adapter makes
no network call on unsupported capabilities, enforces source rights in the HTTP
client before egress, batches within documented key limits, splits history into
documented date windows and returns typed ``ProviderResult`` values.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlencode

from research_app.contracts import (
    AssetType,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    ProviderQuery,
    ProviderResult,
    Rights,
    SourceObservation,
)
from research_app.instruments.calendar import MarketCalendar
from research_app.instruments.registry import (
    InstrumentRegistry,
    build_registry_from_upstox_file,
)

from .candles import (
    candle_coverage_start,
    parse_candle_interval,
    split_candle_range,
)
from .errors import (
    CancelledIngestionError,
    ErrorCategory,
    ProviderError,
    UnsupportedCapabilityError,
    error_to_result,
)
from .http import ProviderHTTPClient, chunked
from .normalization import IST
from .parsers import (
    parse_upstox_candles,
    parse_upstox_corporate_actions,
    parse_upstox_income_statement,
    parse_upstox_key_ratios,
    parse_upstox_news,
    parse_upstox_quotes,
)
from .pipeline import DataPipeline, IngestionResult
from .rights import UPSTOX_POLICY, enforce_acquisition, rights_for

PROVIDER_VERSION = "upstox-docs-2026-12-23"
INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz"

_SUPPORTED_TRADABLE = {AssetType.EQUITY, AssetType.ETF, AssetType.COMMODITY_ETF}
_UNSUPPORTED_QUERY_CAPABILITIES = {
    "nav",
    "fund_terms",
    "filings",
    "benchmark",
    "macro",
    "commodity_reference",
}


def _combine_status(statuses: Iterable[DataStatus]) -> DataStatus:
    values = list(statuses)
    if not values:
        return DataStatus.MISSING
    if all(status == DataStatus.MISSING for status in values):
        return DataStatus.MISSING
    if DataStatus.ERROR in values:
        return DataStatus.ERROR
    if DataStatus.BLOCKED in values:
        return DataStatus.BLOCKED
    if any(status in {DataStatus.PARTIAL, DataStatus.STALE, DataStatus.MISSING} for status in values):
        return DataStatus.PARTIAL
    return DataStatus.OK


def _result_from_ingestion(
    *,
    source_url: str,
    capability: str,
    ingestion: IngestionResult,
    rights: Rights,
    status: DataStatus | None = None,
    missing_fields: list[str] | None = None,
    extra_flags: list[str] | None = None,
    next_cursor: str | None = None,
) -> ProviderResult:
    flags: set[str] = set(ingestion.quality_flags)
    flags.update(extra_flags or ())
    for item in ingestion.quarantined:
        flags.add(f"quarantined:{item.reason_code}")
    if ingestion.quarantined:
        flags.add("partial_quarantine")
    if status is None:
        if not ingestion.observations:
            status = DataStatus.ERROR if ingestion.quarantined else DataStatus.MISSING
        elif ingestion.quarantined:
            status = DataStatus.PARTIAL
        else:
            status = DataStatus.OK
    error: str | None = None
    retryable = False
    if status in {DataStatus.MISSING, DataStatus.ERROR, DataStatus.BLOCKED}:
        missing_fields = list({*(missing_fields or []), capability})
    return ProviderResult(
        status=status,
        source_id="upstox",
        provider_version=PROVIDER_VERSION,
        capability=capability,
        rights=rights,
        next_cursor=next_cursor,
        artifact_ids=[ingestion.artifact_id, ingestion.normalized_artifact_id],
        quality_flags=sorted(flags),
        observations=ingestion.observations,
        missing_fields=missing_fields or [],
        error=error,
        retryable=retryable,
    )


class UpstoxAdapter:
    """Documented read-only Upstox adapter; requires injected HTTP client/transport."""

    def __init__(
        self,
        client: ProviderHTTPClient,
        *,
        pipeline: DataPipeline | None = None,
        registry: InstrumentRegistry | None = None,
        calendar: MarketCalendar | None = None,
        clock: Callable[[], datetime] | None = None,
        cancel_check: Callable[[], bool] | None = None,
        rights: Rights | None = None,
    ) -> None:
        if client.policy.source_id != UPSTOX_POLICY.source_id:
            raise ValueError("UpstoxAdapter requires a client bound to the upstox source policy")
        self.client = client
        self.pipeline = pipeline or DataPipeline(client.artifacts if hasattr(client, "artifacts") else _default_store())
        self.registry = registry or InstrumentRegistry()
        self.calendar = calendar or MarketCalendar()
        self.clock = clock or (lambda: datetime.now(UTC))
        self.cancel_check = cancel_check
        self.rights = rights or rights_for("upstox")
        self.policy = UPSTOX_POLICY
        enforce_acquisition("upstox", network=True, rights=self.rights)

    def _now(self) -> datetime:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("clock must return timezone-aware datetimes")
        return now

    def _unsupported(self, capability: str) -> ProviderResult:
        error = UnsupportedCapabilityError(
            f"Upstox adapter does not implement capability {capability!r}",
            code="CAPABILITY_NOT_SUPPORTED",
        )
        return error_to_result(
            error,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
            missing_fields=[capability],
        )

    def _invalid(self, capability: str, message: str, *, code: str = "INVALID_REQUEST") -> ProviderResult:
        error = ProviderError(
            ErrorCategory.INVALID_REQUEST,
            code,
            message,
            retryable=False,
            status=DataStatus.ERROR,
            quality_flags=("invalid_request",),
        )
        return error_to_result(
            error,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
        )

    def _error_result(self, capability: str, error: ProviderError) -> ProviderResult:
        return error_to_result(
            error,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
            missing_fields=[capability],
        )

    def _require_isin(self, instrument: InstrumentIdentity, capability: str) -> str | ProviderResult:
        if not instrument.isin:
            return self._invalid(
                capability,
                f"Instrument {instrument.instrument_id!r} has no ISIN for Upstox fundamentals",
                code="MISSING_ISIN",
            )
        return instrument.isin.upper()

    def _require_provider_key(self, instrument: InstrumentIdentity, capability: str) -> str | ProviderResult:
        key = instrument.provider_keys.get("upstox")
        if not key:
            return self._invalid(
                capability,
                f"Instrument {instrument.instrument_id!r} has no upstox provider key",
                code="MISSING_PROVIDER_KEY",
            )
        return key

    async def aclose(self) -> None:
        await self.client.aclose()

    async def instruments(self, as_of: datetime) -> ProviderResult:
        del as_of
        try:
            response = await self.client.request("GET", INSTRUMENTS_URL, auth=False)
        except ProviderError as exc:
            return self._error_result("instruments", exc)
        parsed = build_registry_from_upstox_file(response.content)
        registry, parsed_result = parsed
        self.registry = registry
        artifact_id = self.pipeline.artifacts.put(response.content, self.rights)
        flags: set[str] = set()
        for issue in parsed_result.issues:
            flags.add(f"instrument_issue:{issue.reason_code}")
        if parsed_result.skipped_non_cash:
            flags.add("skipped_non_cash_segments")
        if not parsed_result.records:
            status = DataStatus.MISSING
        elif parsed_result.issues:
            status = DataStatus.PARTIAL
        else:
            status = DataStatus.OK
        return ProviderResult(
            status=status,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability="instruments",
            rights=self.rights,
            artifact_ids=[artifact_id],
            quality_flags=sorted(flags),
            instruments=[record.identity for record in parsed_result.records],
            missing_fields=[] if parsed_result.records else ["instruments"],
        )

    async def history(
        self,
        instrument: InstrumentIdentity,
        start: datetime,
        end: datetime,
        interval: str,
    ) -> ProviderResult:
        capability = "history"
        try:
            parsed_interval = parse_candle_interval(interval)
        except ValueError as exc:
            return self._invalid(capability, str(exc))
        if instrument.asset_type not in _SUPPORTED_TRADABLE:
            return self._unsupported(capability)
        for label, value in (("start", start), ("end", end)):
            if value.tzinfo is None or value.utcoffset() is None:
                return self._invalid(capability, f"{label} must be timezone-aware")
        if end < start:
            return self._invalid(capability, "end must not precede start")
        key_or_result = self._require_provider_key(instrument, capability)
        if isinstance(key_or_result, ProviderResult):
            return key_or_result
        provider_key = key_or_result
        start_date = start.astimezone(IST).date()
        end_date = end.astimezone(IST).date()
        coverage_start = candle_coverage_start(parsed_interval)
        if end_date < coverage_start:
            error = ProviderError(
                ErrorCategory.NOT_FOUND,
                "OUTSIDE_PROVIDER_COVERAGE",
                f"requested range ends before documented coverage start {coverage_start.isoformat()}",
                retryable=False,
                status=DataStatus.MISSING,
                quality_flags=("outside_provider_coverage",),
            )
            return error_to_result(
                error,
                source_id="upstox",
                provider_version=PROVIDER_VERSION,
                capability=capability,
                rights=self.rights,
                missing_fields=["history"],
            )
        extra_flags: list[str] = []
        if start_date < coverage_start:
            start_date = coverage_start
            extra_flags.append(f"clamped_to_coverage_start:{coverage_start.isoformat()}")
        chunks = split_candle_range(parsed_interval, start_date, end_date)
        encoded_key = quote(provider_key, safe="")
        observations: list[SourceObservation] = []
        artifact_ids: list[str] = []
        quality_flags: set[str] = set(extra_flags)
        statuses: list[DataStatus] = []
        evidence: list[EvidenceRef] = []
        for chunk_start, chunk_end in chunks:
            if self.cancel_check is not None and self.cancel_check():
                cancelled = CancelledIngestionError("history fetch cancelled")
                return self._error_result(capability, cancelled)
            url = (
                f"https://api.upstox.com/v3/historical-candle/{encoded_key}/"
                f"{parsed_interval.unit}/{parsed_interval.interval}/"
                f"{chunk_end.isoformat()}/{chunk_start.isoformat()}"
            )
            try:
                response = await self.client.request("GET", url)
            except ProviderError as exc:
                partial = self._error_result(capability, exc)
                if observations:
                    partial = partial.model_copy(
                        update={
                            "status": DataStatus.PARTIAL,
                            "observations": observations,
                            "artifact_ids": artifact_ids,
                            "quality_flags": sorted(set(partial.quality_flags) | quality_flags),
                            "missing_fields": partial.missing_fields,
                        }
                    )
                return partial
            retrieved = self._now()
            parsed = parse_upstox_candles(
                response.content,
                instrument_id=instrument.instrument_id,
                interval=parsed_interval,
                source_url=url,
                retrieved_at=retrieved,
                newest_first=None,
                source_id="upstox",
                adjustment_basis="raw",
            )
            if not parsed.records and not parsed.quarantined:
                statuses.append(DataStatus.MISSING)
                quality_flags.add("no_candles_returned")
                continue
            try:
                ingestion = self.pipeline.ingest(
                    source_id="upstox",
                    capability=capability,
                    raw_content=response.content,
                    parsed=parsed,
                    source_url=url,
                    rights=self.rights,
                    cancel_check=self.cancel_check,
                )
            except ProviderError as exc:
                return self._error_result(capability, exc)
            observations.extend(ingestion.observations)
            evidence.extend(ingestion.evidence)
            artifact_ids.extend([ingestion.artifact_id, ingestion.normalized_artifact_id])
            quality_flags.update(ingestion.quality_flags)
            for item in ingestion.quarantined:
                quality_flags.add(f"quarantined:{item.reason_code}")
            if ingestion.quarantined:
                quality_flags.add("partial_quarantine")
                statuses.append(DataStatus.PARTIAL if ingestion.observations else DataStatus.ERROR)
            else:
                statuses.append(DataStatus.OK)
        status = _combine_status(statuses)
        if not chunks:
            status = DataStatus.MISSING
        if status in {DataStatus.MISSING, DataStatus.ERROR} and not observations:
            missing = ["history"]
        else:
            missing = []
        return ProviderResult(
            status=status,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
            artifact_ids=sorted(set(artifact_ids)),
            quality_flags=sorted(quality_flags),
            observations=observations,
            missing_fields=missing,
        )

    async def quotes(self, instruments: list[InstrumentIdentity], as_of: datetime) -> ProviderResult:
        capability = "quotes"
        if not instruments:
            return self._invalid(capability, "quotes requires at least one instrument")
        key_map: dict[str, str] = {}
        missing_provider: list[str] = []
        for instrument in instruments:
            key = instrument.provider_keys.get("upstox")
            if not key:
                missing_provider.append(instrument.instrument_id)
                continue
            key_map[key] = instrument.instrument_id
        if not key_map:
            return self._invalid(
                capability,
                "no supplied instruments have Upstox provider keys",
                code="MISSING_PROVIDER_KEY",
            )
        max_batch = self.policy.max_batch_instruments or 500
        batches = chunked(list(key_map), max_batch)
        observations: list[SourceObservation] = []
        artifact_ids: list[str] = []
        quality_flags: set[str] = set()
        if missing_provider:
            quality_flags.add("instruments_without_provider_key")
        statuses: list[DataStatus] = []
        for batch in batches:
            if self.cancel_check is not None and self.cancel_check():
                return self._error_result(capability, CancelledIngestionError("quote fetch cancelled"))
            params = {"instrument_key": ",".join(batch)}
            url = f"https://api.upstox.com/v2/market-quote/quotes?{urlencode(params)}"
            try:
                response = await self.client.request(
                    "GET", "https://api.upstox.com/v2/market-quote/quotes", params=params
                )
            except ProviderError as exc:
                if observations:
                    return ProviderResult(
                        status=DataStatus.PARTIAL,
                        source_id="upstox",
                        provider_version=PROVIDER_VERSION,
                        capability=capability,
                        rights=self.rights,
                        artifact_ids=sorted(set(artifact_ids)),
                        quality_flags=sorted(quality_flags | {f"error:{exc.code}"}),
                        observations=observations,
                        missing_fields=missing_provider,
                    )
                return self._error_result(capability, exc)
            retrieved = self._now()
            parsed = parse_upstox_quotes(
                response.content,
                instrument_id_by_key={key: key_map[key] for key in batch},
                source_url=url,
                retrieved_at=retrieved,
                source_id="upstox",
            )
            for index, record in enumerate(parsed.records):
                freshness = self.calendar.classify_quote(
                    record.observed_at,
                    as_of,
                    instrument_id=record.instrument_id,
                )
                flags = list(record.quality_flags)
                flags.extend(freshness.quality_flags)
                parsed.records[index] = record.model_copy(
                    update={"status": freshness.status.value, "quality_flags": sorted(set(flags))}
                )
            try:
                ingestion = self.pipeline.ingest(
                    source_id="upstox",
                    capability=capability,
                    raw_content=response.content,
                    parsed=parsed,
                    source_url=url,
                    rights=self.rights,
                    cancel_check=self.cancel_check,
                )
            except ProviderError as exc:
                return self._error_result(capability, exc)
            observations.extend(ingestion.observations)
            artifact_ids.extend([ingestion.artifact_id, ingestion.normalized_artifact_id])
            quality_flags.update(ingestion.quality_flags)
            for item in ingestion.quarantined:
                quality_flags.add(f"quarantined:{item.reason_code}")
            returned_ids = {obs.instrument_id for obs in ingestion.observations}
            if ingestion.quarantined:
                quality_flags.add("partial_quarantine")
                statuses.append(DataStatus.PARTIAL)
            elif ingestion.observations:
                statuses.append(DataStatus.OK)
            else:
                statuses.append(DataStatus.MISSING)
            for key in batch:
                if key_map[key] not in returned_ids:
                    quality_flags.add(f"quote_missing:{key_map[key]}")
        status = _combine_status(statuses)
        if (
            any(obs.status in {DataStatus.STALE, DataStatus.PARTIAL} for obs in observations)
            and status == DataStatus.OK
        ):
            status = DataStatus.PARTIAL
        if not observations and not missing_provider:
            status = DataStatus.MISSING
        missing = list(missing_provider)
        for instrument in instruments:
            if instrument.instrument_id not in {obs.instrument_id for obs in observations} and (
                instrument.instrument_id not in missing
            ):
                missing.append(instrument.instrument_id)
        return ProviderResult(
            status=status,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
            artifact_ids=sorted(set(artifact_ids)),
            quality_flags=sorted(quality_flags),
            observations=observations,
            missing_fields=missing,
        )

    async def corporate_actions(
        self,
        instrument: InstrumentIdentity,
        *,
        as_of: datetime | None = None,
    ) -> ProviderResult:
        del as_of
        capability = "corporate_actions"
        isin = self._require_isin(instrument, capability)
        if isinstance(isin, ProviderResult):
            return isin
        path = f"https://api.upstox.com/v2/fundamentals/{quote(isin, safe='')}/corporate-actions"
        try:
            response = await self.client.request("GET", path)
        except ProviderError as exc:
            return self._error_result(capability, exc)
        url = path
        retrieved = self._now()
        parsed = parse_upstox_corporate_actions(
            response.content,
            instrument_id=instrument.instrument_id,
            source_url=url,
            retrieved_at=retrieved,
            source_id="upstox",
        )
        try:
            ingestion = self.pipeline.ingest(
                source_id="upstox",
                capability=capability,
                raw_content=response.content,
                parsed=parsed,
                source_url=url,
                rights=self.rights,
                cancel_check=self.cancel_check,
            )
        except ProviderError as exc:
            return self._error_result(capability, exc)
        return _result_from_ingestion(source_url=url, capability=capability, ingestion=ingestion, rights=self.rights)

    async def fundamentals(
        self,
        instrument: InstrumentIdentity,
        *,
        time_period: str = "yearly",
        statement_type: str | None = None,
        as_of: datetime | None = None,
    ) -> ProviderResult:
        del as_of
        capability = "fundamentals"
        if instrument.asset_type not in {AssetType.EQUITY, AssetType.ETF}:
            return self._unsupported(capability)
        isin = self._require_isin(instrument, capability)
        if isinstance(isin, ProviderResult):
            return isin
        params: dict[str, str] = {"time_period": time_period}
        if statement_type is not None:
            params["type"] = statement_type
        path = f"https://api.upstox.com/v2/fundamentals/{quote(isin, safe='')}/income-statement"
        try:
            response = await self.client.request("GET", path, params=params)
        except ProviderError as exc:
            return self._error_result(capability, exc)
        url = f"{path}?{urlencode(params)}"
        retrieved = self._now()
        parsed = parse_upstox_income_statement(
            response.content,
            instrument_id=instrument.instrument_id,
            source_url=url,
            retrieved_at=retrieved,
            time_period=time_period,
            source_id="upstox",
        )
        try:
            ingestion = self.pipeline.ingest(
                source_id="upstox",
                capability=capability,
                raw_content=response.content,
                parsed=parsed,
                source_url=url,
                rights=self.rights,
                cancel_check=self.cancel_check,
            )
        except ProviderError as exc:
            return self._error_result(capability, exc)
        return _result_from_ingestion(
            source_url=url,
            capability=capability,
            ingestion=ingestion,
            rights=self.rights,
            extra_flags=["FUNDAMENTALS_PUBLICATION_TIME_UNKNOWN"]
            if any("PUBLICATION_TIME_UNKNOWN" in obs.quality_flags for obs in ingestion.observations)
            else None,
        )

    async def key_ratios(
        self,
        instrument: InstrumentIdentity,
        *,
        as_of: datetime | None = None,
    ) -> ProviderResult:
        del as_of
        capability = "fundamentals"
        if instrument.asset_type not in {AssetType.EQUITY, AssetType.ETF}:
            return self._unsupported(capability)
        isin = self._require_isin(instrument, capability)
        if isinstance(isin, ProviderResult):
            return isin
        path = f"https://api.upstox.com/v2/fundamentals/{quote(isin, safe='')}/key-ratios"
        try:
            response = await self.client.request("GET", path)
        except ProviderError as exc:
            return self._error_result(capability, exc)
        retrieved = self._now()
        parsed = parse_upstox_key_ratios(
            response.content,
            instrument_id=instrument.instrument_id,
            source_url=path,
            retrieved_at=retrieved,
            source_id="upstox",
        )
        try:
            ingestion = self.pipeline.ingest(
                source_id="upstox",
                capability=capability,
                raw_content=response.content,
                parsed=parsed,
                source_url=path,
                rights=self.rights,
                cancel_check=self.cancel_check,
            )
        except ProviderError as exc:
            return self._error_result(capability, exc)
        return _result_from_ingestion(
            source_url=path,
            capability=capability,
            ingestion=ingestion,
            rights=self.rights,
            extra_flags=["CURRENT_SNAPSHOT_NO_AS_OF"],
        )

    async def news(
        self,
        instruments: list[InstrumentIdentity],
        *,
        page_number: int = 1,
        page_size: int = 10,
        as_of: datetime | None = None,
    ) -> ProviderResult:
        del as_of
        capability = "news"
        if not (1 <= page_number <= 100):
            return self._invalid(capability, "news page_number must be between 1 and 100")
        key_map: dict[str, str] = {}
        missing_provider: list[str] = []
        for instrument in instruments:
            key = instrument.provider_keys.get("upstox")
            if key:
                key_map[key] = instrument.instrument_id
            else:
                missing_provider.append(instrument.instrument_id)
        if not key_map:
            return self._invalid(capability, "news requires instruments with Upstox provider keys")
        max_batch = self.policy.max_batch_news or 30
        batches = chunked(list(key_map), max_batch)
        observations: list[SourceObservation] = []
        artifact_ids: list[str] = []
        quality_flags: set[str] = set()
        statuses: list[DataStatus] = []
        for batch in batches:
            if self.cancel_check is not None and self.cancel_check():
                return self._error_result(capability, CancelledIngestionError("news fetch cancelled"))
            params = {
                "category": "instrument_keys",
                "instrument_keys": ",".join(batch),
                "page_number": str(page_number),
                "page_size": str(page_size),
            }
            path = "https://api.upstox.com/v2/news"
            url = f"{path}?{urlencode(params)}"
            try:
                response = await self.client.request("GET", path, params=params)
            except ProviderError as exc:
                if observations:
                    return ProviderResult(
                        status=DataStatus.PARTIAL,
                        source_id="upstox",
                        provider_version=PROVIDER_VERSION,
                        capability=capability,
                        rights=self.rights,
                        artifact_ids=sorted(set(artifact_ids)),
                        quality_flags=sorted(quality_flags | {f"error:{exc.code}"}),
                        observations=observations,
                        missing_fields=missing_provider,
                    )
                return self._error_result(capability, exc)
            retrieved = self._now()
            parsed = parse_upstox_news(
                response.content,
                source_url=url,
                retrieved_at=retrieved,
                instrument_id_by_key={key: key_map[key] for key in batch},
                source_id="upstox",
            )
            if not parsed.records and not parsed.quarantined:
                statuses.append(DataStatus.MISSING)
                quality_flags.add("no_news_returned")
                continue
            try:
                ingestion = self.pipeline.ingest(
                    source_id="upstox",
                    capability=capability,
                    raw_content=response.content,
                    parsed=parsed,
                    source_url=url,
                    rights=self.rights,
                    cancel_check=self.cancel_check,
                )
            except ProviderError as exc:
                return self._error_result(capability, exc)
            observations.extend(ingestion.observations)
            artifact_ids.extend([ingestion.artifact_id, ingestion.normalized_artifact_id])
            quality_flags.update(ingestion.quality_flags)
            for item in ingestion.quarantined:
                quality_flags.add(f"quarantined:{item.reason_code}")
            if ingestion.quarantined:
                quality_flags.add("partial_quarantine")
                statuses.append(DataStatus.PARTIAL)
            elif ingestion.observations:
                statuses.append(DataStatus.OK)
            else:
                statuses.append(DataStatus.MISSING)
        status = _combine_status(statuses)
        missing = list(missing_provider)
        if not observations:
            missing.extend(key_map[key] for key in key_map)
        return ProviderResult(
            status=status,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=self.rights,
            artifact_ids=sorted(set(artifact_ids)),
            quality_flags=sorted(quality_flags),
            observations=observations,
            missing_fields=sorted(set(missing)),
        )

    async def query(self, request: ProviderQuery) -> ProviderResult:
        capability = request.capability
        if capability in _UNSUPPORTED_QUERY_CAPABILITIES:
            return self._unsupported(capability)
        try:
            if capability == "instruments":
                return await self.instruments(request.as_of)
            if capability == "news":
                identities = self._resolve_many(request.instrument_ids, request.as_of, capability)
                if isinstance(identities, ProviderResult):
                    return identities
                page = 1
                if request.cursor is not None:
                    try:
                        page = int(request.cursor)
                    except ValueError:
                        return self._invalid(capability, "news cursor must be a page number")
                return await self.news(identities, page_number=page, as_of=request.as_of)
            if capability == "history":
                if len(request.instrument_ids) != 1:
                    return self._invalid(capability, "history query requires exactly one instrument id")
                if request.start is None or request.end is None or request.interval is None:
                    return self._invalid(capability, "history query requires start, end and interval")
                identity = self._resolve_one(request.instrument_ids[0], request.as_of, capability)
                if isinstance(identity, ProviderResult):
                    return identity
                return await self.history(identity, request.start, request.end, request.interval)
            if capability == "quotes":
                if not request.instrument_ids:
                    return self._invalid(capability, "quotes query requires instrument ids")
                identities = self._resolve_many(request.instrument_ids, request.as_of, capability)
                if isinstance(identities, ProviderResult):
                    return identities
                return await self.quotes(identities, request.as_of)
            if capability == "corporate_actions":
                if not request.instrument_ids:
                    return self._invalid(capability, "corporate_actions query requires instrument ids")
                identities = self._resolve_many(request.instrument_ids, request.as_of, capability)
                if isinstance(identities, ProviderResult):
                    return identities
                results = [await self.corporate_actions(identity, as_of=request.as_of) for identity in identities]
                return _merge_results(results, capability=capability, rights=self.rights)
            if capability == "fundamentals":
                if not request.instrument_ids:
                    return self._invalid(capability, "fundamentals query requires instrument ids")
                identities = self._resolve_many(request.instrument_ids, request.as_of, capability)
                if isinstance(identities, ProviderResult):
                    return identities
                results = [await self.fundamentals(identity, as_of=request.as_of) for identity in identities]
                return _merge_results(results, capability=capability, rights=self.rights)
        except ProviderError as exc:
            return self._error_result(capability, exc)
        return self._unsupported(capability)

    def _resolve_one(self, instrument_id: str, as_of: datetime, capability: str) -> InstrumentIdentity | ProviderResult:
        if len(self.registry) == 0:
            return self._invalid(
                capability,
                "instrument registry is empty; fetch instruments before resolving identifiers",
                code="INSTRUMENT_REGISTRY_EMPTY",
            )
        try:
            return self.registry.resolve(instrument_id=instrument_id, as_of=as_of)
        except ProviderError as exc:
            return self._error_result(capability, exc)

    def _resolve_many(
        self, instrument_ids: list[str], as_of: datetime, capability: str
    ) -> list[InstrumentIdentity] | ProviderResult:
        if not instrument_ids:
            return self._invalid(capability, f"{capability} query requires instrument ids")
        resolved: list[InstrumentIdentity] = []
        for instrument_id in instrument_ids:
            identity = self._resolve_one(instrument_id, as_of, capability)
            if isinstance(identity, ProviderResult):
                return identity
            resolved.append(identity)
        return resolved


def _default_store() -> Any:
    from .artifacts import MemoryArtifactStore

    return MemoryArtifactStore()


def _merge_results(results: list[ProviderResult], *, capability: str, rights: Rights) -> ProviderResult:
    if not results:
        return ProviderResult(
            status=DataStatus.MISSING,
            source_id="upstox",
            provider_version=PROVIDER_VERSION,
            capability=capability,
            rights=rights,
            missing_fields=[capability],
        )
    status = _combine_status(result.status for result in results)
    flags: set[str] = set()
    artifacts: set[str] = set()
    observations: list[SourceObservation] = []
    missing: set[str] = set()
    errors: list[str] = []
    retryable = False
    for result in results:
        flags.update(result.quality_flags)
        artifacts.update(result.artifact_ids)
        observations.extend(result.observations)
        missing.update(result.missing_fields)
        if result.error:
            errors.append(result.error)
        retryable = retryable or result.retryable
    return ProviderResult(
        status=status,
        source_id="upstox",
        provider_version=PROVIDER_VERSION,
        capability=capability,
        rights=rights,
        artifact_ids=sorted(artifacts),
        quality_flags=sorted(flags),
        observations=observations,
        missing_fields=sorted(missing),
        error="; ".join(errors) if errors else None,
        retryable=retryable,
    )


__all__ = [
    "INSTRUMENTS_URL",
    "PROVIDER_VERSION",
    "UpstoxAdapter",
]
