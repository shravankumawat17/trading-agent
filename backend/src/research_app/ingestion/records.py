"""Typed normalized DATA-lane records and conversion to G0 ``SourceObservation``.

These models are the normalized representation produced by parsers before the
snapshot pipeline attaches raw artifact evidence. They are deliberately strict
(``extra="forbid"``) so discovered provider fields cannot silently pass through.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from research_app.contracts import DataStatus, EvidenceRef, SourceObservation

from .errors import MalformedPayloadError
from .normalization import canonical_json_bytes, sha256_hex


class NormalizedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuarantinedRecord(NormalizedModel):
    source_id: str
    source_locator: str
    reason_code: str
    detail: str
    fragment_digest: str | None = None


def fragment_digest(fragment: object) -> str:
    try:
        payload = canonical_json_bytes(fragment)
    except (TypeError, ValueError):
        payload = str(fragment).encode("utf-8")
    return sha256_hex(payload)


class NormalizedBar(NormalizedModel):
    instrument_id: str
    interval: str
    timestamp: AwareDatetime
    period_end: AwareDatetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None
    open_interest: Decimal | None = None
    currency: Literal["INR"] = "INR"
    adjustment_basis: Literal["raw", "adjusted", "total_return"] = "raw"
    source_id: str
    source_locator: str
    source_url: str
    retrieved_at: AwareDatetime
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="candle",
            value=self.close,
            unit=self.currency,
            scale="one",
            adjustment_basis=self.adjustment_basis,
            provider_record_id=f"{self.interval}:{self.timestamp.isoformat()}",
            period_end=self.period_end,
            observed_at=self.timestamp,
            available_at=self.period_end,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedQuote(NormalizedModel):
    instrument_id: str
    last_price: Decimal
    currency: Literal["INR"] = "INR"
    observed_at: AwareDatetime
    retrieved_at: AwareDatetime
    volume: Decimal | None = None
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    provider_record_id: str
    source_id: str
    source_locator: str
    source_url: str
    status: Literal["ok", "partial", "missing", "stale", "error", "blocked"] = "ok"
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="quote",
            value=self.last_price,
            unit=self.currency,
            scale="one",
            provider_record_id=self.provider_record_id,
            observed_at=self.observed_at,
            available_at=self.observed_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus(self.status),
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedFundamentalFact(NormalizedModel):
    instrument_id: str
    metric: str
    value: Decimal
    unit: str
    scale: str | None = None
    statement_scope: Literal["consolidated", "standalone"] | None = None
    period_start: AwareDatetime | None = None
    period_end: AwareDatetime
    published_at: AwareDatetime | None = None
    observed_at: AwareDatetime
    retrieved_at: AwareDatetime
    provider_record_id: str
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="fundamental",
            value=self.value,
            unit=self.unit,
            scale=self.scale,
            statement_scope=self.statement_scope,
            provider_record_id=self.provider_record_id,
            period_start=self.period_start,
            period_end=self.period_end,
            observed_at=self.observed_at,
            available_at=self.published_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK if self.published_at is not None else DataStatus.PARTIAL,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedCorporateAction(NormalizedModel):
    instrument_id: str
    action_type: str
    raw_name: str
    ex_date: AwareDatetime | None = None
    announcement_date: AwareDatetime | None = None
    record_date: AwareDatetime | None = None
    amount: Decimal | None = None
    ratio: str | None = None
    details: dict[str, str] = Field(default_factory=dict)
    retrieved_at: AwareDatetime
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        observed = self.announcement_date or self.ex_date or self.retrieved_at
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="corporate_action",
            value=self.amount,
            text_value=self.raw_name,
            unit="INR" if self.amount is not None else "event",
            scale="one" if self.amount is not None else None,
            provider_record_id=self.raw_name,
            period_end=self.ex_date,
            observed_at=observed,
            available_at=self.announcement_date,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK if self.announcement_date is not None else DataStatus.PARTIAL,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedNav(NormalizedModel):
    instrument_id: str
    scheme_code: str
    scheme_name: str
    plan: str | None = None
    option: str | None = None
    isins: list[str] = Field(default_factory=list)
    nav: Decimal
    nav_date: AwareDatetime
    available_at: AwareDatetime | None = None
    retrieved_at: AwareDatetime
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="nav",
            value=self.nav,
            unit="INR",
            scale="one",
            provider_record_id=f"{self.scheme_code}:{self.nav_date.date().isoformat()}",
            period_end=self.nav_date,
            observed_at=self.nav_date,
            available_at=self.available_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK if self.available_at is not None else DataStatus.PARTIAL,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedNewsItem(NormalizedModel):
    instrument_id: str
    headline: str
    summary: str | None = None
    article_link: str | None = None
    published_at: AwareDatetime
    retrieved_at: AwareDatetime
    duplicate_group: str
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="news",
            text_value=self.headline,
            unit="text",
            provider_record_id=self.duplicate_group,
            observed_at=self.published_at,
            available_at=self.published_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedFiling(NormalizedModel):
    instrument_id: str
    filing_type: str
    title: str
    published_at: AwareDatetime | None = None
    retrieved_at: AwareDatetime
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        return SourceObservation(
            instrument_id=self.instrument_id,
            kind="filing",
            text_value=self.title,
            unit="text",
            statement_scope=None,
            period_end=None,
            observed_at=self.published_at or self.retrieved_at,
            available_at=self.published_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK if self.published_at is not None else DataStatus.PARTIAL,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


class NormalizedSeriesPoint(NormalizedModel):
    """Typed macro/benchmark/commodity reference point (never an investable instrument)."""

    series_id: str
    capability: Literal["macro", "benchmark", "commodity_reference"]
    value: Decimal
    unit: str
    currency: str | None = None
    scale: str | None = None
    period_start: AwareDatetime | None = None
    period_end: AwareDatetime | None = None
    observed_at: AwareDatetime | None = None
    released_at: AwareDatetime | None = None
    vintage: str | None = None
    retrieved_at: AwareDatetime
    source_id: str
    source_locator: str
    source_url: str
    quality_flags: list[str] = Field(default_factory=list)

    def to_observation(self, evidence: EvidenceRef, *, revision: int = 1) -> SourceObservation:
        observed = self.observed_at or self.period_end or self.released_at or self.retrieved_at
        reference = self.period_end or self.period_start or observed
        return SourceObservation(
            instrument_id=self.series_id,
            kind=self.capability,
            value=self.value,
            unit=self.unit,
            scale=self.scale,
            provider_record_id=f"{self.series_id}:{reference.isoformat()}:{self.vintage or 'latest'}",
            period_start=self.period_start,
            period_end=self.period_end,
            observed_at=observed,
            available_at=self.released_at,
            retrieved_at=self.retrieved_at,
            revision=revision,
            status=DataStatus.OK if self.released_at is not None else DataStatus.PARTIAL,
            evidence=evidence,
            quality_flags=list(self.quality_flags),
        )


NormalizedRecord = (
    NormalizedBar
    | NormalizedQuote
    | NormalizedFundamentalFact
    | NormalizedCorporateAction
    | NormalizedNav
    | NormalizedNewsItem
    | NormalizedFiling
    | NormalizedSeriesPoint
)


def validate_positive_decimal(value: Decimal, *, field: str) -> Decimal:
    if not value.is_finite() or value <= 0:
        raise MalformedPayloadError(f"{field} must be a positive finite decimal")
    return value


def validate_date_only(value: AwareDatetime | None) -> date | None:
    return value.date() if value is not None else None


def record_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None
