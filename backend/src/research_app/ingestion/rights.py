"""Declarative DATA-lane source policies, capability metadata and fail-closed rights enforcement.

CORE owns authoritative runtime entitlement decisions; this module supplies the
source capability/rights metadata verified from official documentation on 2026-12-23
and enforces local fail-closed checks so no unauthorized acquisition or destination
use occurs before network egress, parsing or storage.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from research_app.contracts import Rights

from .errors import ProviderError, RightsDeniedError, UnsupportedCapabilityError

POLICY_VERSION = "2026-12-23"
VERIFIED_ON = "2026-12-23"

ALL_CAPABILITIES: tuple[str, ...] = (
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
)

UPSTOX_TERMS_URI = "https://upstox.com/developer/api-documentation/api-usage-policy/"
AMFI_TERMS_URI = "https://www.amfiindia.com/terms-of-use"
NSE_TERMS_URI = "https://www.nseindia.in/static/nse-terms-of-use"
NSE_INDICES_URI = "https://www.niftyindices.com/reports"
RBI_DBIE_URI = "https://data.rbi.org.in/"
MOSPI_URI = "https://www.mospi.gov.in/"


class CapabilityState(StrEnum):
    SUPPORTED = "supported"
    PARTIAL = "partial"
    MANUAL_IMPORT_ONLY = "manual_import_only"
    UNSUPPORTED = "unsupported"
    BLOCKED = "blocked"


class AcquisitionMethod(StrEnum):
    DOCUMENTED_API = "documented_api"
    MANUAL_IMPORT = "manual_import"
    SYNTHETIC = "synthetic"


@dataclass(frozen=True)
class CapabilityDeclaration:
    capability: str
    state: CapabilityState
    asset_types: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True)
class RateLimitRule:
    window_seconds: int
    max_requests: int

    def __post_init__(self) -> None:
        if self.window_seconds <= 0 or self.max_requests <= 0:
            raise ValueError("rate limit window and max_requests must be positive")


@dataclass(frozen=True)
class SourcePolicy:
    source_id: str
    display_name: str
    acquisition_method: str
    automation_allowed: bool
    rights: Rights
    terms_uri: str | None = None
    policy_version: str = POLICY_VERSION
    verified_on: str = VERIFIED_ON
    terms_status: str = "verified"
    capabilities: tuple[CapabilityDeclaration, ...] = ()
    rate_limits: tuple[RateLimitRule, ...] = ()
    max_batch_instruments: int | None = None
    max_batch_news: int | None = None
    allowed_hosts: tuple[str, ...] = ()
    documented_endpoints: tuple[str, ...] = ()
    notes: str = ""
    quality_flags: tuple[str, ...] = ()

    def declaration(self, capability: str) -> CapabilityDeclaration | None:
        for declaration in self.capabilities:
            if declaration.capability == capability:
                return declaration
        return None

    def state_for(self, capability: str) -> CapabilityState:
        declaration = self.declaration(capability)
        return declaration.state if declaration is not None else CapabilityState.UNSUPPORTED

    def supports(self, capability: str) -> bool:
        return self.state_for(capability) in {
            CapabilityState.SUPPORTED,
            CapabilityState.PARTIAL,
            CapabilityState.MANUAL_IMPORT_ONLY,
        }

    def capability_declarations(self) -> tuple[CapabilityDeclaration, ...]:
        return self.capabilities

    def to_summary(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "display_name": self.display_name,
            "acquisition_method": self.acquisition_method,
            "automation_allowed": self.automation_allowed,
            "terms_uri": self.terms_uri,
            "policy_version": self.policy_version,
            "verified_on": self.verified_on,
            "terms_status": self.terms_status,
            "rights": self.rights.model_dump(mode="json"),
            "capabilities": [
                {
                    "capability": declaration.capability,
                    "state": declaration.state.value,
                    "asset_types": list(declaration.asset_types),
                    "limitations": list(declaration.limitations),
                }
                for declaration in self.capabilities
            ],
            "rate_limits": [
                {"window_seconds": rule.window_seconds, "max_requests": rule.max_requests} for rule in self.rate_limits
            ],
            "max_batch_instruments": self.max_batch_instruments,
            "max_batch_news": self.max_batch_news,
            "allowed_hosts": list(self.allowed_hosts),
            "documented_endpoints": list(self.documented_endpoints),
            "notes": self.notes,
            "quality_flags": list(self.quality_flags),
        }


def _rights(
    source_id: str,
    terms_uri: str | None,
    *,
    local_storage: bool = True,
    local_model: bool,
    owner_display: bool = True,
    hosted_model: bool = False,
    export: bool = False,
) -> Rights:
    return Rights(
        source_id=source_id,
        terms_uri=terms_uri,
        policy_version=POLICY_VERSION,
        local_storage=local_storage,
        local_model=local_model,
        hosted_model=hosted_model,
        owner_display=owner_display,
        export=export,
    )


UPSTOX_RATE_LIMITS = (
    RateLimitRule(window_seconds=1, max_requests=50),
    RateLimitRule(window_seconds=60, max_requests=500),
    RateLimitRule(window_seconds=1800, max_requests=2000),
)

UPSTOX_ENDPOINTS = (
    "GET https://api.upstox.com/v3/historical-candle/{instrument_key}/{unit}/{interval}/{to_date}/{from_date}",
    "GET https://api.upstox.com/v2/market-quote/quotes?instrument_key={keys}",
    "GET https://api.upstox.com/v2/fundamentals/{isin}/income-statement?type={type}&time_period={time_period}&fs=true",
    "GET https://api.upstox.com/v2/fundamentals/{isin}/key-ratios",
    "GET https://api.upstox.com/v2/fundamentals/{isin}/corporate-actions",
    "GET https://api.upstox.com/v2/news?category=instrument_keys&instrument_keys={keys}&page_number={page}&page_size={size}",
    "GET https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz",
    "GET https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz",
    "GET https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz",
    "GET https://assets.upstox.com/market-quote/instruments/exchange/MCX.json.gz",
)

UPSTOX_POLICY = SourcePolicy(
    source_id="upstox",
    display_name="Upstox read-only Analytics Token API",
    acquisition_method=AcquisitionMethod.DOCUMENTED_API,
    automation_allowed=True,
    terms_uri=UPSTOX_TERMS_URI,
    rights=_rights("upstox", UPSTOX_TERMS_URI, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="instruments",
            state=CapabilityState.PARTIAL,
            asset_types=("equity", "etf", "commodity_etf"),
            limitations=(
                "Documented BOD JSON files expose NSE/BSE cash rows; ETF versus equity classification uses a curated crosswalk.",
                "Next-day BOD files omit delisted/expired instruments; historical snapshots and alias validity must be retained locally.",
                "Mutual fund master file schema was not implemented in this lane; funds use the AMFI manual crosswalk.",
            ),
        ),
        CapabilityDeclaration(
            capability="history",
            state=CapabilityState.SUPPORTED,
            asset_types=("equity", "etf", "commodity_etf"),
            limitations=(
                "Daily/weekly/monthly documented from January 2000; minute/hour from January 2022.",
                "Request span maxima: 1 month for 1-15 minute bars, 1 quarter for longer minutes/hours, 1 decade for days.",
                "Per-instrument history completeness varies; missing bars are reported, never forward-filled.",
            ),
        ),
        CapabilityDeclaration(
            capability="quotes",
            state=CapabilityState.SUPPORTED,
            asset_types=("equity", "etf", "commodity_etf"),
            limitations=(
                "REST snapshot at request time, up to 500 instrument keys per call; not a guaranteed tick stream.",
                "Stale, closed-market and pre-open marks are labelled rather than presented as live.",
            ),
        ),
        CapabilityDeclaration(
            capability="corporate_actions",
            state=CapabilityState.SUPPORTED,
            asset_types=("equity", "etf"),
            limitations=(
                "Announcement/ex/record dates are commonly date-only labels; availability uses conservative end-of-day IST and a quality flag.",
                "A missing announcement date leaves publication time unknown and excludes the event from historical replay.",
            ),
        ),
        CapabilityDeclaration(
            capability="fundamentals",
            state=CapabilityState.PARTIAL,
            asset_types=("equity",),
            limitations=(
                "Income statement and key-ratio endpoints verified and parsed; balance sheet, cash flow and shareholding are declared unsupported in this slice.",
                "Income statement responses omit filing/publication timestamps; facts carry publication-time-unknown flags and are excluded from historical replay until an authorized filing import supplies availability.",
                "Key ratios are a current snapshot without an as-of timestamp and are not historical facts.",
            ),
        ),
        CapabilityDeclaration(
            capability="news",
            state=CapabilityState.PARTIAL,
            asset_types=("equity", "etf", "commodity_etf"),
            limitations=(
                "Provider returns only the previous 7 days; up to 30 instrument keys per request; pages 1-100.",
                "No pre-collection archive; older dates are reported missing.",
            ),
        ),
        CapabilityDeclaration(capability="nav", state=CapabilityState.UNSUPPORTED),
        CapabilityDeclaration(capability="fund_terms", state=CapabilityState.UNSUPPORTED),
        CapabilityDeclaration(capability="filings", state=CapabilityState.UNSUPPORTED),
        CapabilityDeclaration(capability="benchmark", state=CapabilityState.UNSUPPORTED),
        CapabilityDeclaration(capability="macro", state=CapabilityState.UNSUPPORTED),
        CapabilityDeclaration(capability="commodity_reference", state=CapabilityState.UNSUPPORTED),
    ),
    rate_limits=UPSTOX_RATE_LIMITS,
    max_batch_instruments=500,
    max_batch_news=30,
    allowed_hosts=("api.upstox.com", "assets.upstox.com"),
    documented_endpoints=UPSTOX_ENDPOINTS,
    notes=(
        "Analytics Token is read-only, free, valid one year and limited to one active token per account; "
        "market data APIs require no static IP. The private API usage policy permits owner local storage, "
        "private analysis and local ML/backtesting, but prohibits showing data to other users, redistribution "
        "and export; hosted-model processing is unverified and disabled. Standard request limits 50/s, "
        "500/min and 2,000/30 min are all enforced across rolling windows."
    ),
)


AMFI_POLICY = SourcePolicy(
    source_id="amfi",
    display_name="AMFI official NAV download files (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=AMFI_TERMS_URI,
    rights=_rights("amfi", AMFI_TERMS_URI, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="nav",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=("open_end_fund", "commodity_fund"),
            limitations=(
                "Historical NAV download allows at most 90 days per request; automated downloading or bulk retention is not assumed.",
                "NAV date is date-only; availability is conservatively bounded to end-of-day IST with a quality flag.",
                "NAV is the latest published end-of-day value, not an intraday market price.",
            ),
        ),
        CapabilityDeclaration(capability="fund_terms", state=CapabilityState.UNSUPPORTED),
    ),
    documented_endpoints=("https://www.amfiindia.com/net-asset-value/nav-download",),
    notes=(
        "AMFI terms grant limited personal non-commercial use; automation rights are not assumed. "
        "The owner imports permitted NAV files locally for private research; only the relevant per-scheme excerpt is normalized."
    ),
    terms_status="manual_owner_import_only",
    quality_flags=("manual_import_only", "no_bulk_retention_assumed"),
)


FILINGS_MANUAL_POLICY = SourcePolicy(
    source_id="filings_manual",
    display_name="Official company filings / statement extracts (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=NSE_TERMS_URI,
    rights=_rights("filings_manual", NSE_TERMS_URI, local_model=False),
    capabilities=(
        CapabilityDeclaration(
            capability="fundamentals",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=("equity", "etf"),
            limitations=(
                "Only owner-authorized CSV statement extracts are parsed; no scraping or reverse-engineered exchange endpoints.",
                "Local-model processing is disabled until the owner confirms filing-specific model permission; publication timestamps are required for historical replay.",
            ),
        ),
        CapabilityDeclaration(
            capability="filings",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=("equity", "etf"),
            limitations=(
                "Metadata only; no NSE website scraping and no copyrighted full-text redistribution.",
                "Missing publication date is flagged and excluded from point-in-time replay.",
            ),
        ),
    ),
    documented_endpoints=("https://www.sebi.gov.in/curation/corporate_filings.html",),
    notes=(
        "NSE terms prohibit automated scraping and broad copying. Only documents or extracts the owner is "
        "authorized to download/use are imported locally; publication time and statement scope are recorded."
    ),
    terms_status="manual_owner_import_only",
    quality_flags=("manual_import_only", "local_model_permission_pending"),
)


RBI_DBIE_POLICY = SourcePolicy(
    source_id="rbi_dbie",
    display_name="RBI DBIE macro/benchmark series (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=RBI_DBIE_URI,
    rights=_rights("rbi_dbie", RBI_DBIE_URI, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="macro",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=(),
            limitations=(
                "Release timestamps and vintage labels must be present in the imported extract; date-only releases use conservative end-of-day IST and a flag.",
                "No automated portal download is implemented.",
            ),
        ),
        CapabilityDeclaration(
            capability="benchmark",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=(),
            limitations=("Only release-dated series with explicit units/scales are accepted.",),
        ),
    ),
    documented_endpoints=("https://data.rbi.org.in/",),
    notes="Reference series use macro:/benchmark: identifiers and are never registered as investable instruments.",
    terms_status="manual_owner_import_only",
    quality_flags=("manual_import_only",),
)


MOSPI_POLICY = SourcePolicy(
    source_id="mospi",
    display_name="MoSPI macro series (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=MOSPI_URI,
    rights=_rights("mospi", MOSPI_URI, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="macro",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=(),
            limitations=("Owner-imported extracts only; release date, units and revisions are preserved.",),
        ),
    ),
    documented_endpoints=(MOSPI_URI,),
    notes="No automated download; manual owner import only.",
    terms_status="manual_owner_import_only",
    quality_flags=("manual_import_only",),
)


NSE_INDEX_POLICY = SourcePolicy(
    source_id="nse_index",
    display_name="Official NSE index/benchmark reports (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=NSE_INDICES_URI,
    rights=_rights("nse_index", NSE_INDICES_URI, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="benchmark",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=(),
            limitations=(
                "Constituent membership is date-specific; missing historical membership is reported as a coverage gap.",
                "Price and total-return benchmarks are distinct series.",
            ),
        ),
    ),
    documented_endpoints=(NSE_INDICES_URI,),
    notes=(
        "Only permitted official reports/imports; benchmark series are contextual and are not investable vehicles. "
        "NSE website terms prohibit scraping; the owner supplies permitted files."
    ),
    terms_status="manual_owner_import_only",
    quality_flags=("manual_import_only",),
)


COMMODITY_REFERENCE_POLICY = SourcePolicy(
    source_id="commodity_reference",
    display_name="Commodity/currency reference series (owner manual import)",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=None,
    rights=_rights("commodity_reference", None, local_model=True),
    capabilities=(
        CapabilityDeclaration(
            capability="commodity_reference",
            state=CapabilityState.MANUAL_IMPORT_ONLY,
            asset_types=(),
            limitations=(
                "Underlying/spot/benchmark references are separate from ETF/fund vehicle prices and NAV.",
                "The imported extract must carry its own source, currency and unit; no unit conversion is invented.",
            ),
        ),
    ),
    notes="Reference series use reference: identifiers and are never registered as investable instruments.",
    terms_status="owner_attested_manual_import",
    quality_flags=("manual_import_only",),
)


OWNER_ATTESTED_POLICY = SourcePolicy(
    source_id="owner_attested",
    display_name="Owner-attested manual document/data import",
    acquisition_method=AcquisitionMethod.MANUAL_IMPORT,
    automation_allowed=False,
    terms_uri=None,
    rights=_rights("owner_attested", None, local_model=True),
    capabilities=(
        CapabilityDeclaration(capability="filings", state=CapabilityState.MANUAL_IMPORT_ONLY),
        CapabilityDeclaration(capability="fund_terms", state=CapabilityState.MANUAL_IMPORT_ONLY),
        CapabilityDeclaration(capability="macro", state=CapabilityState.MANUAL_IMPORT_ONLY),
        CapabilityDeclaration(capability="benchmark", state=CapabilityState.MANUAL_IMPORT_ONLY),
        CapabilityDeclaration(capability="commodity_reference", state=CapabilityState.MANUAL_IMPORT_ONLY),
    ),
    notes=(
        "Owner attests they are authorized to use the imported local document/data. No automated egress, "
        "hosted-model processing or export is permitted."
    ),
    terms_status="owner_attestation_required",
    quality_flags=("manual_import_only",),
)


SYNTHETIC_POLICY = SourcePolicy(
    source_id="synthetic",
    display_name="Synthetic offline fixture source",
    acquisition_method=AcquisitionMethod.SYNTHETIC,
    automation_allowed=True,
    terms_uri=None,
    rights=_rights("synthetic", None, local_model=True),
    capabilities=tuple(
        CapabilityDeclaration(capability=capability, state=CapabilityState.SUPPORTED) for capability in ALL_CAPABILITIES
    ),
    notes="Test-only synthetic fixtures; never represents live market coverage.",
    terms_status="synthetic_fixture",
)


SOURCE_POLICIES: dict[str, SourcePolicy] = {
    policy.source_id: policy
    for policy in (
        SYNTHETIC_POLICY,
        UPSTOX_POLICY,
        AMFI_POLICY,
        FILINGS_MANUAL_POLICY,
        RBI_DBIE_POLICY,
        MOSPI_POLICY,
        NSE_INDEX_POLICY,
        COMMODITY_REFERENCE_POLICY,
        OWNER_ATTESTED_POLICY,
    )
}


def get_policy(source_id: str) -> SourcePolicy:
    try:
        return SOURCE_POLICIES[source_id]
    except KeyError as exc:
        raise RightsDeniedError(f"Unknown data source policy: {source_id!r}", code="UNKNOWN_SOURCE") from exc


def rights_for(source_id: str) -> Rights:
    return get_policy(source_id).rights.model_copy(deep=True)


def enforce_acquisition(
    source_id: str,
    capability: str | None = None,
    *,
    network: bool = False,
    rights: Rights | None = None,
) -> Rights:
    """Fail closed before any network egress, parsing or storage."""

    policy = get_policy(source_id)
    if capability is not None:
        declaration = policy.declaration(capability)
        if declaration is None or declaration.state == CapabilityState.UNSUPPORTED:
            raise UnsupportedCapabilityError(
                f"Source {source_id!r} does not support capability {capability!r}",
                code="CAPABILITY_NOT_SUPPORTED",
            )
        if declaration.state == CapabilityState.BLOCKED:
            raise RightsDeniedError(
                f"Source {source_id!r} blocks capability {capability!r}",
                code="CAPABILITY_BLOCKED",
            )
        if declaration.state == CapabilityState.MANUAL_IMPORT_ONLY and network:
            raise RightsDeniedError(
                f"Source {source_id!r} is manual-import only for {capability!r}; automated network acquisition is denied",
                code="AUTOMATION_NOT_PERMITTED",
            )
    if network and (policy.acquisition_method != AcquisitionMethod.DOCUMENTED_API or not policy.automation_allowed):
        raise RightsDeniedError(
            f"Source {source_id!r} does not authorize automated network acquisition",
            code="AUTOMATION_NOT_PERMITTED",
        )
    effective = rights if rights is not None else policy.rights
    if effective.source_id != source_id:
        raise RightsDeniedError(
            f"Rights source {effective.source_id!r} does not match requested source {source_id!r}",
            code="RIGHTS_SOURCE_MISMATCH",
        )
    if not effective.local_storage:
        raise RightsDeniedError(
            f"Local storage/acquisition is not entitled for source {source_id!r}",
            code="LOCAL_STORAGE_NOT_ENTITLED",
        )
    if effective.policy_version != policy.policy_version:
        raise RightsDeniedError(
            f"Rights policy version {effective.policy_version!r} is stale for source {source_id!r}; "
            f"expected {policy.policy_version!r}",
            code="RIGHTS_POLICY_VERSION_MISMATCH",
        )
    if network and not policy.allowed_hosts:
        raise RightsDeniedError(
            f"Source {source_id!r} has no approved network hosts",
            code="NETWORK_NOT_PERMITTED",
        )
    return effective


def check_destination(rights: Rights, destination: str) -> None:
    """Enforce destination scope (local_storage, local_model, hosted_model, owner_display, export)."""

    allowed = {
        "local_storage": rights.local_storage,
        "local_model": rights.local_model,
        "hosted_model": rights.hosted_model,
        "owner_display": rights.owner_display,
        "export": rights.export,
    }
    if destination not in allowed:
        raise RightsDeniedError(f"Unknown destination scope: {destination!r}", code="UNKNOWN_DESTINATION")
    if not allowed[destination]:
        raise RightsDeniedError(
            f"Destination {destination!r} is not entitled for source {rights.source_id!r}",
            code="DESTINATION_NOT_ENTITLED",
        )


def capability_matrix() -> list[dict[str, str]]:
    """Deterministic source-by-capability state matrix."""

    rows: list[dict[str, str]] = []
    for capability in ALL_CAPABILITIES:
        row = {"capability": capability}
        for source_id in sorted(SOURCE_POLICIES):
            row[source_id] = SOURCE_POLICIES[source_id].state_for(capability).value
        rows.append(row)
    return rows


def policy_summary() -> list[dict[str, Any]]:
    return [SOURCE_POLICIES[source_id].to_summary() for source_id in sorted(SOURCE_POLICIES)]


def verified_on(policy: SourcePolicy) -> date:
    return date.fromisoformat(policy.verified_on)


def ensure_capabilities(capabilities: Iterable[str]) -> None:
    unknown = [capability for capability in capabilities if capability not in ALL_CAPABILITIES]
    if unknown:
        raise UnsupportedCapabilityError(f"Unknown capabilities: {unknown}")


__all__ = [
    "ALL_CAPABILITIES",
    "AMFI_POLICY",
    "COMMODITY_REFERENCE_POLICY",
    "FILINGS_MANUAL_POLICY",
    "MOSPI_POLICY",
    "NSE_INDEX_POLICY",
    "OWNER_ATTESTED_POLICY",
    "POLICY_VERSION",
    "RBI_DBIE_POLICY",
    "SOURCE_POLICIES",
    "SYNTHETIC_POLICY",
    "UPSTOX_POLICY",
    "UPSTOX_RATE_LIMITS",
    "AcquisitionMethod",
    "CapabilityDeclaration",
    "CapabilityState",
    "ProviderError",
    "RateLimitRule",
    "SourcePolicy",
    "capability_matrix",
    "check_destination",
    "enforce_acquisition",
    "get_policy",
    "policy_summary",
    "rights_for",
    "verified_on",
]
