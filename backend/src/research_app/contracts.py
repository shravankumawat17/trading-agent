from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=24, decimal_places=8)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AssetType(StrEnum):
    EQUITY = "equity"
    ETF = "etf"
    MUTUAL_FUND = "open_end_fund"
    COMMODITY_ETF = "commodity_etf"
    COMMODITY_FUND = "commodity_fund"


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_RETRY = "WAITING_RETRY"
    WAITING_INPUT = "WAITING_INPUT"
    BLOCKED_DATA = "BLOCKED_DATA"
    PAUSING = "PAUSING"
    PAUSED = "PAUSED"
    BUDGET_PAUSED = "BUDGET_PAUSED"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"
    COMPLETE = "COMPLETE"


class Stage(StrEnum):
    ADMIT = "ADMIT"
    PLAN = "PLAN"
    SNAPSHOT = "SNAPSHOT"
    HARD_FILTER = "HARD_FILTER"
    FEATURE_SCREEN = "FEATURE_SCREEN"
    DEEP_RESEARCH = "DEEP_RESEARCH"
    COMPARE = "COMPARE"
    ALLOCATE = "ALLOCATE"
    VERIFY = "VERIFY"
    PUBLISH = "PUBLISH"


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    READY = "READY"
    RUNNING = "RUNNING"
    RETRY_WAIT = "RETRY_WAIT"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class DataStatus(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    MISSING = "missing"
    STALE = "stale"
    ERROR = "error"
    BLOCKED = "blocked"


class Horizon(StrictModel):
    unit: Literal["calendar_day", "trading_session", "month", "year"]
    value: int = Field(gt=0, le=3650)


class Budget(StrictModel):
    paid_inr: Literal["0.00"] = "0.00"
    max_model_calls: int = Field(default=40, ge=0)
    max_model_tokens: int = Field(default=48000, ge=0)
    max_provider_calls: int = Field(default=250, ge=0)
    wall_limit_seconds: int = Field(default=3600, gt=0)


class ResearchRequest(StrictModel):
    capital_inr: PositiveMoney
    asset_types: list[AssetType] = Field(min_length=1)
    horizon: Horizon
    as_of: AwareDatetime
    objective: Literal[
        "risk_adjusted_opportunity", "expected_return", "capital_preservation", "probability_positive"
    ] = "risk_adjusted_opportunity"
    risk: Literal["low", "moderate", "high"] = "moderate"
    max_loss_inr: Money | None = None
    instrument_ids: list[str] = Field(default_factory=list)
    sectors: list[str] = Field(default_factory=list)
    excluded_instruments: list[str] = Field(default_factory=list)
    allow_cash: bool = True
    maximum_positions: int = Field(default=3, ge=1)
    instructions: str = Field(default="", max_length=10000)
    budget: Budget = Field(default_factory=Budget)
    parent_run_id: str | None = None


class InstrumentIdentity(StrictModel):
    instrument_id: str
    name: str
    asset_type: AssetType
    symbol: str | None = None
    isin: str | None = None
    exchange: str | None = None
    scheme_code: str | None = None
    plan: str | None = None
    option: str | None = None
    currency: Literal["INR"] = "INR"
    active: bool = True
    lot_size: Quantity = Decimal(1)
    minimum_purchase_inr: Money | None = None
    valid_from: AwareDatetime | None = None
    valid_to: AwareDatetime | None = None
    provider_keys: dict[str, str] = Field(default_factory=dict)


class Rights(StrictModel):
    source_id: str
    terms_uri: str | None = None
    policy_version: str = "1"
    local_storage: bool = False
    local_model: bool = False
    hosted_model: bool = False
    owner_display: bool = False
    export: bool = False


class EvidenceRef(StrictModel):
    evidence_id: str
    source_id: str
    source_url: str | None = None
    artifact_id: str
    digest: str
    locator: str
    instrument_id: str | None = None
    available_at: AwareDatetime | None = None
    retrieved_at: AwareDatetime
    rights: Rights


class SourceObservation(StrictModel):
    instrument_id: str
    kind: str
    value: Decimal | None = None
    text_value: str | None = None
    unit: str
    scale: str | None = None
    statement_scope: Literal["consolidated", "standalone"] | None = None
    adjustment_basis: Literal["raw", "adjusted", "total_return"] | None = None
    provider_record_id: str | None = None
    period_start: AwareDatetime | None = None
    observed_at: AwareDatetime
    available_at: AwareDatetime | None = None
    retrieved_at: AwareDatetime
    period_end: AwareDatetime | None = None
    revision: int = Field(default=1, ge=1)
    status: DataStatus = DataStatus.OK
    evidence: EvidenceRef
    quality_flags: list[str] = Field(default_factory=list)


class ProviderQuery(StrictModel):
    capability: Literal[
        "instruments",
        "history",
        "quotes",
        "corporate_actions",
        "fundamentals",
        "fund_terms",
        "filings",
        "news",
        "benchmark",
        "macro",
        "nav",
        "commodity_reference",
    ]
    as_of: AwareDatetime
    instrument_ids: list[str] = Field(default_factory=list)
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    interval: str | None = None
    cursor: str | None = None


class ProviderResult(StrictModel):
    status: DataStatus
    source_id: str
    provider_version: str
    capability: str | None = None
    rights: Rights | None = None
    next_cursor: str | None = None
    artifact_ids: list[str] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    observations: list[SourceObservation] = Field(default_factory=list)
    instruments: list[InstrumentIdentity] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    error: str | None = None
    retryable: bool = False


class DatasetSnapshot(StrictModel):
    snapshot_id: str
    as_of: AwareDatetime
    requested_as_of: AwareDatetime | None = None
    digest: str
    instruments: list[InstrumentIdentity]
    observations: list[SourceObservation]
    synthetic: bool = False


class Candle(StrictModel):
    timestamp: AwareDatetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None


class NavPoint(StrictModel):
    timestamp: AwareDatetime
    nav: PositiveMoney


class FeatureResult(StrictModel):
    instrument_id: str
    snapshot_id: str
    method: str
    method_version: str
    values: dict[str, Decimal | None]
    units: dict[str, str]
    evidence_ids: list[str]
    missing_fields: list[str] = Field(default_factory=list)


class CandidateDecision(StrictModel):
    instrument_id: str
    stage: Stage
    eligible: bool
    reason_code: str
    status: Literal["eligible", "excluded", "data_limited", "deferred", "shortlisted"]
    rank: int | None = None
    price_inr: Money | None = None
    score: Decimal | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class QuantResult(StrictModel):
    kind: Literal["metric", "scenario", "forecast"]
    method: str
    version: str
    value: Decimal | None = None
    unit: str
    input_refs: list[str]
    assumptions: list[str] = Field(default_factory=list)
    calibration_id: str | None = None


class AllocationPosition(StrictModel):
    instrument_id: str
    quantity: Quantity
    price_inr: PositiveMoney
    cost_inr: Money
    fees_inr: Money


class AllocationResult(StrictModel):
    capital_inr: PositiveMoney
    positions: list[AllocationPosition]
    cash_left_inr: Money
    method: str
    synthetic: bool = False

    @model_validator(mode="after")
    def balance_capital(self):
        total = self.cash_left_inr + sum(
            (position.cost_inr + position.fees_inr for position in self.positions), Decimal(0)
        )
        if total != self.capital_inr:
            raise ValueError("Allocation costs plus residual cash must equal capital")
        return self


class Claim(StrictModel):
    claim_id: str
    text: str
    kind: Literal["observed", "calculated", "interpretation", "scenario", "forecast"]
    evidence_ids: list[str]
    calculation_ids: list[str] = Field(default_factory=list)
    instrument_id: str | None = None
    metric: str | None = None
    value: Decimal | None = None
    unit: str | None = None
    observed_at: AwareDatetime | None = None
    period: str | None = None
    method: str | None = None
    verification_status: Literal["verified", "unverified", "rejected"] | None = None
    verification_notes: list[str] = Field(default_factory=list)


class ToolRequest(StrictModel):
    run_id: str
    task_id: str
    tool: str
    arguments: dict[str, Any]
    as_of: AwareDatetime
    snapshot_id: str


class ToolResult(StrictModel):
    status: DataStatus
    evidence_ids: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class Delegation(StrictModel):
    run_id: str
    task_id: str
    parent_task_id: str
    role: str
    instrument_ids: list[str]
    allowed_tools: list[str]
    obligations: list[str]
    snapshot_id: str
    as_of: AwareDatetime
    budget: Budget


class WorkerResult(StrictModel):
    task_id: str
    run_id: str
    status: TaskStatus
    claims: list[Claim] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)


class ModelResult(StrictModel):
    summary: str
    tool_requests: list[ToolRequest] = Field(default_factory=list)
    synthetic: bool = True


class ResearchReport(StrictModel):
    run_id: str
    version: int
    as_of: AwareDatetime
    requested_as_of: AwareDatetime | None = None
    outcome: Literal["RANKED", "NO_ELIGIBLE", "NO_EDGE", "FIXTURE"]
    candidates: list[CandidateDecision]
    allocation: AllocationResult | None = None
    claims: list[Claim] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    coverage: dict[str, Any] | None = None
    rejected_claims: list[dict[str, Any]] = Field(default_factory=list)
    synthetic: bool


class PortfolioEntry(StrictModel):
    instrument_id: str
    kind: Literal["buy", "sell", "dividend", "fee", "reversal"]
    quantity: Quantity | None = None
    price_inr: Money
    fees_inr: Money = Decimal(0)
    executed_at: AwareDatetime
    original_entry_id: str | None = None
    report_id: str | None = None


class PriceMark(StrictModel):
    instrument_id: str
    price_inr: PositiveMoney
    observed_at: AwareDatetime
    status: DataStatus
    evidence_id: str


class PortfolioValuation(StrictModel):
    market_value_inr: Money
    cost_basis_inr: Money
    unrealized_pnl_inr: Decimal
    realized_pnl_inr: Decimal
    as_of: AwareDatetime
    synthetic: bool = False


class SessionCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)


class Session(StrictModel):
    id: str
    title: str
    created_at: AwareDatetime


class Run(StrictModel):
    id: str
    session_id: str
    request: ResearchRequest
    status: RunStatus
    stage: Stage
    version: int = 1
    synthetic: bool = True


class RunEvent(StrictModel):
    run_id: str
    seq: int = Field(ge=1)
    event_type: str
    committed_at: AwareDatetime
    payload: dict[str, Any]


class ErrorEnvelope(StrictModel):
    code: str
    message: str
    request_id: str
    retryable: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class CandidatePage(StrictModel):
    items: list[CandidateDecision]
    next_cursor: str | None = None


class EventPage(StrictModel):
    items: list[RunEvent]


class SessionPage(StrictModel):
    items: list[Session]


class AssetSeries(StrictModel):
    instrument_id: str
    as_of: AwareDatetime
    series_type: Literal["candles", "nav", "reference"]
    candles: list[Candle] = Field(default_factory=list)
    nav: list[NavPoint] = Field(default_factory=list)
    synthetic: bool = True


class PortfolioCreate(StrictModel):
    title: str


class Portfolio(StrictModel):
    id: str
    title: str


class EntryResult(StrictModel):
    id: str
    entry: PortfolioEntry


class MessageCreate(StrictModel):
    text: str
    parent_run_id: str | None = None


class MessageResult(StrictModel):
    id: str
    text: str
    status: Literal["recorded"] = "recorded"


class RunCommand(StrictModel):
    expected_version: int = Field(ge=1)
