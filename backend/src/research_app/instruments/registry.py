"""Canonical Indian instrument identity registry, provider mapping and resolution.

Identity rules follow the frozen G0 ``InstrumentIdentity`` contract and DATA-01:
never join on ticker alone; preserve exchange/segment, scheme plan/option variants,
historical aliases with validity windows, and return typed ambiguous/inactive/unknown
outcomes instead of guessing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from research_app.contracts import AssetType, InstrumentIdentity

from ..ingestion.errors import (
    AmbiguousInstrumentError,
    InactiveInstrumentError,
    MalformedPayloadError,
    UnknownInstrumentError,
)
from ..ingestion.normalization import json_loads_strict, parse_decimal

ListingStatus = Literal["active", "suspended", "delisted"]

SUPPORTED_UPSTOX_SEGMENTS = frozenset({"NSE_EQ", "BSE_EQ"})
_SUPPORTED_EXCHANGES = frozenset({"NSE", "BSE"})
_COMMODITY_ETF_NAMES = ("GOLD", "SILVER")
_FUND_TYPES = frozenset({AssetType.MUTUAL_FUND, AssetType.COMMODITY_FUND})


def canonical_listing_id(exchange: str, isin: str | None, symbol: str) -> str:
    exchange_code = exchange.strip().upper()
    if isin:
        return f"eq:{exchange_code}:{isin.strip().upper()}"
    return f"eq:{exchange_code}:{symbol.strip().upper()}"


def canonical_fund_id(scheme_code: str, plan: str | None = None, option: str | None = None) -> str:
    plan_part = (plan or "unknown").strip().upper()
    option_part = (option or "unknown").strip().upper()
    return f"mf:{str(scheme_code).strip()}:{plan_part}:{option_part}"


@dataclass(frozen=True)
class InstrumentAlias:
    """Historical ticker or name alias with optional validity window."""

    symbol: str | None = None
    name: str | None = None
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    source_id: str | None = None

    def valid_at(self, as_of: datetime | None) -> bool:
        if as_of is None:
            return True
        return not (
            (self.valid_from is not None and as_of < self.valid_from)
            or (self.valid_to is not None and as_of > self.valid_to)
        )


@dataclass(frozen=True)
class InstrumentRecord:
    identity: InstrumentIdentity
    aliases: tuple[InstrumentAlias, ...] = ()
    segment: str | None = None
    exchange_token: str | None = None
    listing_status: ListingStatus | None = None
    base_name: str | None = None
    instrument_type: str | None = None
    security_type: str | None = None
    tick_size: Decimal | None = None
    finish_quantity: Decimal | None = None
    quality_flags: tuple[str, ...] = field(default_factory=tuple)

    @property
    def status(self) -> ListingStatus:
        if self.listing_status is not None:
            return self.listing_status
        return "active" if self.identity.active else "delisted"

    def validity_at(self, as_of: datetime | None) -> bool:
        if as_of is None:
            return True
        return not (
            (self.identity.valid_from is not None and as_of < self.identity.valid_from)
            or (self.identity.valid_to is not None and as_of > self.identity.valid_to)
        )


@dataclass(frozen=True)
class Resolution:
    identity: InstrumentIdentity
    matched_on: str
    matched_value: str
    alias_symbol: str | None = None
    alias_name: str | None = None
    record: InstrumentRecord | None = None


@dataclass(frozen=True)
class InstrumentIssue:
    locator: str
    reason_code: str
    detail: str


@dataclass(frozen=True)
class InstrumentParseResult:
    records: tuple[InstrumentRecord, ...]
    issues: tuple[InstrumentIssue, ...]
    total_rows: int
    skipped_non_cash: int


class InstrumentRegistry:
    """Deterministic in-memory registry; provider keys map to canonical identities."""

    def __init__(self, records: Iterable[InstrumentRecord] = ()) -> None:
        self.records: dict[str, InstrumentRecord] = {}
        self._provider_keys: dict[tuple[str, str], str] = {}
        for record in records:
            self._register(record)

    def _register(self, record: InstrumentRecord) -> None:
        ident = record.identity
        if ident.instrument_id in self.records:
            raise MalformedPayloadError(
                f"Duplicate canonical instrument_id: {ident.instrument_id}",
                code="DUPLICATE_INSTRUMENT_ID",
            )
        for provider, key in ident.provider_keys.items():
            lookup = (provider, key)
            if lookup in self._provider_keys:
                raise MalformedPayloadError(
                    f"Duplicate provider key for {provider!r}: {key!r}",
                    code="DUPLICATE_PROVIDER_KEY",
                )
            self._provider_keys[lookup] = ident.instrument_id
        self.records[ident.instrument_id] = record

    def __len__(self) -> int:
        return len(self.records)

    def by_id(self, instrument_id: str) -> InstrumentRecord | None:
        return self.records.get(instrument_id)

    def by_provider_key(self, provider: str, key: str) -> InstrumentRecord | None:
        instrument_id = self._provider_keys.get((provider, key))
        return self.records.get(instrument_id) if instrument_id else None

    def by_isin(self, isin: str, exchange: str | None = None) -> list[InstrumentRecord]:
        target = isin.strip().upper()
        return [
            record
            for record in self.records.values()
            if record.identity.isin
            and record.identity.isin.upper() == target
            and (exchange is None or (record.identity.exchange or "").upper() == exchange.upper())
        ]

    def by_scheme(
        self,
        scheme_code: str | None = None,
        *,
        name: str | None = None,
        plan: str | None = None,
        option: str | None = None,
    ) -> list[InstrumentRecord]:
        matches: list[InstrumentRecord] = []
        for record in self.records.values():
            ident = record.identity
            if ident.asset_type not in _FUND_TYPES:
                continue
            if scheme_code is not None and (ident.scheme_code or "") != str(scheme_code).strip():
                continue
            if scheme_code is None and name is not None:
                candidates = {ident.name, record.base_name or ""}
                if not any(
                    candidate and candidate.strip().casefold() == name.strip().casefold() for candidate in candidates
                ):
                    continue
            if scheme_code is None and name is None:
                continue
            if plan is not None and (ident.plan or "").strip().casefold() != plan.strip().casefold():
                continue
            if option is not None and (ident.option or "").strip().casefold() != option.strip().casefold():
                continue
            matches.append(record)
        return matches

    def by_symbol(
        self,
        symbol: str,
        *,
        exchange: str | None = None,
        as_of: datetime | None = None,
        include_inactive: bool = True,
    ) -> list[tuple[InstrumentRecord, InstrumentAlias | None]]:
        target = symbol.strip().upper()
        matches: list[tuple[InstrumentRecord, InstrumentAlias | None]] = []
        for record in self.records.values():
            ident = record.identity
            if exchange is not None and (ident.exchange or "").upper() != exchange.upper():
                continue
            if not include_inactive and record.status != "active":
                continue
            if not record.validity_at(as_of):
                continue
            if ident.symbol and ident.symbol.upper() == target:
                matches.append((record, None))
                continue
            for alias in record.aliases:
                if (
                    alias.symbol
                    and alias.symbol.upper() == target
                    and alias.valid_at(as_of)
                    and record.validity_at(as_of)
                ):
                    matches.append((record, alias))
                    break
        return matches

    @staticmethod
    def _ensure_usable(record: InstrumentRecord, *, as_of: datetime | None, allow_inactive: bool) -> None:
        ident = record.identity
        if as_of is not None:
            if not record.validity_at(as_of):
                raise InactiveInstrumentError(
                    f"Instrument {ident.instrument_id} is not valid as of {as_of.isoformat()} (status={record.status})",
                    code="INSTRUMENT_NOT_VALID_AT_AS_OF",
                )
            if record.status == "suspended" and not allow_inactive:
                raise InactiveInstrumentError(
                    f"Instrument {ident.instrument_id} is suspended", code="INSTRUMENT_SUSPENDED"
                )
            if record.status == "delisted" and ident.valid_to is None and not allow_inactive:
                raise InactiveInstrumentError(
                    f"Instrument {ident.instrument_id} is delisted", code="INSTRUMENT_DELISTED"
                )
            return
        if record.status != "active" and not allow_inactive:
            code = "INSTRUMENT_SUSPENDED" if record.status == "suspended" else "INSTRUMENT_DELISTED"
            raise InactiveInstrumentError(f"Instrument {ident.instrument_id} is {record.status}", code=code)

    def _select_many(
        self,
        matches: list[tuple[InstrumentRecord, str, str, InstrumentAlias | None]],
        *,
        as_of: datetime | None,
        allow_inactive: bool,
    ) -> Resolution:
        unique: dict[str, tuple[InstrumentRecord, str, str, InstrumentAlias | None]] = {}
        for item in matches:
            unique.setdefault(item[0].identity.instrument_id, item)
        if not unique:
            raise UnknownInstrumentError("No instrument matches the supplied identifiers")
        if len(unique) > 1:
            raise AmbiguousInstrumentError(
                "Identifiers are ambiguous; supply exchange or fund plan/option",
                candidates=sorted(unique),
            )
        record, matched_on, matched_value, alias = next(iter(unique.values()))
        self._ensure_usable(record, as_of=as_of, allow_inactive=allow_inactive)
        return Resolution(
            identity=record.identity,
            matched_on=matched_on,
            matched_value=matched_value,
            alias_symbol=alias.symbol if alias else None,
            alias_name=alias.name if alias else None,
            record=record,
        )

    def resolve(
        self,
        *,
        instrument_id: str | None = None,
        provider: str | None = None,
        provider_key: str | None = None,
        isin: str | None = None,
        exchange: str | None = None,
        symbol: str | None = None,
        name: str | None = None,
        scheme_code: str | None = None,
        plan: str | None = None,
        option: str | None = None,
        as_of: datetime | None = None,
        allow_inactive: bool = False,
    ) -> InstrumentIdentity:
        return self.resolve_detailed(
            instrument_id=instrument_id,
            provider=provider,
            provider_key=provider_key,
            isin=isin,
            exchange=exchange,
            symbol=symbol,
            name=name,
            scheme_code=scheme_code,
            plan=plan,
            option=option,
            as_of=as_of,
            allow_inactive=allow_inactive,
        ).identity

    def resolve_detailed(
        self,
        *,
        instrument_id: str | None = None,
        provider: str | None = None,
        provider_key: str | None = None,
        isin: str | None = None,
        exchange: str | None = None,
        symbol: str | None = None,
        name: str | None = None,
        scheme_code: str | None = None,
        plan: str | None = None,
        option: str | None = None,
        as_of: datetime | None = None,
        allow_inactive: bool = False,
    ) -> Resolution:
        if instrument_id is not None:
            record = self.records.get(instrument_id)
            if record is None:
                raise UnknownInstrumentError(f"Unknown canonical instrument_id: {instrument_id}")
            return self._select_many(
                [(record, "instrument_id", instrument_id, None)], as_of=as_of, allow_inactive=allow_inactive
            )
        if provider is not None or provider_key is not None:
            if provider is None or provider_key is None:
                raise UnknownInstrumentError("Both provider and provider_key are required", code="MISSING_IDENTIFIER")
            record = self.by_provider_key(provider, provider_key)
            if record is None:
                raise UnknownInstrumentError(
                    f"Unknown provider key for {provider}: {provider_key}", code="UNKNOWN_PROVIDER_KEY"
                )
            return self._select_many(
                [(record, "provider_key", provider_key, None)], as_of=as_of, allow_inactive=allow_inactive
            )
        if scheme_code is not None or (name is not None and (plan is not None or option is not None)):
            matches = self.by_scheme(scheme_code, name=name, plan=plan, option=option)
            selected = [
                (record, "scheme", scheme_code or name or "", None) for record in matches if record.validity_at(as_of)
            ]
            if not selected:
                raise UnknownInstrumentError(
                    "No fund scheme matches the supplied scheme identifiers", code="UNKNOWN_SCHEME_VARIANT"
                )
            return self._select_many(selected, as_of=as_of, allow_inactive=allow_inactive)
        if isin is not None:
            matches = self.by_isin(isin, exchange=exchange)
            selected = [(record, "isin", isin, None) for record in matches if record.validity_at(as_of)]
            if not selected:
                raise UnknownInstrumentError(f"Unknown ISIN: {isin}", code="UNKNOWN_ISIN")
            return self._select_many(selected, as_of=as_of, allow_inactive=allow_inactive)
        if symbol is not None:
            pairs = self.by_symbol(symbol, exchange=exchange, as_of=as_of, include_inactive=True)
            selected = [(record, "symbol", symbol, alias) for record, alias in pairs if record.validity_at(as_of)]
            if not selected:
                raise UnknownInstrumentError(f"Unknown symbol: {symbol}", code="UNKNOWN_SYMBOL")
            return self._select_many(selected, as_of=as_of, allow_inactive=allow_inactive)
        raise UnknownInstrumentError("No instrument lookup identifier supplied", code="MISSING_IDENTIFIER")

    def search(
        self,
        query: str,
        *,
        exchange: str | None = None,
        asset_types: Iterable[AssetType] | None = None,
        include_inactive: bool = False,
        limit: int = 20,
    ) -> list[Resolution]:
        needle = query.strip().casefold()
        type_filter = set(asset_types) if asset_types is not None else None
        found: list[Resolution] = []
        if not needle:
            return found
        for record in self.records.values():
            ident = record.identity
            if not include_inactive and record.status != "active":
                continue
            if exchange is not None and (ident.exchange or "").upper() != exchange.upper():
                continue
            if type_filter is not None and ident.asset_type not in type_filter:
                continue
            fields = [
                ident.instrument_id,
                ident.symbol or "",
                ident.name,
                ident.isin or "",
                ident.scheme_code or "",
                record.base_name or "",
            ]
            alias_hit: InstrumentAlias | None = None
            for alias in record.aliases:
                alias_fields = [alias.symbol or "", alias.name or ""]
                fields.extend(alias_fields)
                if any(needle in value.casefold() for value in alias_fields if value):
                    alias_hit = alias
            if any(needle in value.casefold() for value in fields if value):
                found.append(
                    Resolution(
                        identity=ident,
                        matched_on="search",
                        matched_value=query,
                        alias_symbol=alias_hit.symbol if alias_hit else None,
                        alias_name=alias_hit.name if alias_hit else None,
                        record=record,
                    )
                )
        found.sort(
            key=lambda res: (0 if res.record and res.record.status == "active" else 1, res.identity.instrument_id)
        )
        return found[:limit]


def _decode_instrument_rows(payload: bytes | str | list[dict[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        rows: Any = payload
    else:
        rows = json_loads_strict(payload)
    if not isinstance(rows, list):
        raise MalformedPayloadError("Upstox instrument master must be a JSON array")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise MalformedPayloadError(f"Instrument master row {index} is not a JSON object")
    return rows


_NON_EQUITY_INSTRUMENT_TYPES = frozenset(
    {
        "F",
        "G",
        "SG",
        "GS",
        "TB",
        "GB",
        "IV",
        "P",
        "DEBT",
        "BOND",
        "NCD",
        "WARRANT",
        "PREF",
    }
)


def _is_non_equity_debt_row(raw: dict[str, Any]) -> bool:
    """Exclude NCDs, SDLs, G-Secs, T-Bills, SGBs, InvITs and fixed-income rows from cash equities."""
    instrument_type = str(raw.get("instrument_type") or "").strip().upper()
    if instrument_type in _NON_EQUITY_INSTRUMENT_TYPES:
        return True
    # Upstox marks NSE NCD/bond series as N0..N9, NA..NZ
    if len(instrument_type) == 2 and instrument_type.startswith("N"):
        return True
    name_upper = str(raw.get("name") or "").upper()
    return "GOI STRIPS" in name_upper or "TBILL" in name_upper or "T-BILL" in name_upper


def _classify_upstox_asset_type(raw: dict[str, Any], commodity_symbols: set[str]) -> AssetType:
    name_upper = str(raw.get("name", "")).upper()
    symbol_upper = str(raw.get("trading_symbol", "")).strip().upper()
    instrument_type = str(raw.get("instrument_type", "")).upper()
    is_etf = (
        instrument_type in {"ETF", "EXCHANGE_TRADED_FUND"}
        or "ETF" in name_upper.replace("-", " ").split()
        or "EXCHANGE TRADED FUND" in name_upper
        or name_upper.endswith(" ETF")
        or symbol_upper.endswith(("ETF", "BEES"))
    )
    if is_etf:
        if symbol_upper in commodity_symbols or any(
            f" {keyword} " in f" {name_upper} " for keyword in _COMMODITY_ETF_NAMES
        ):
            return AssetType.COMMODITY_ETF
        return AssetType.ETF
    return AssetType.EQUITY


def parse_upstox_instrument_file(
    payload: bytes | str | list[dict[str, Any]],
    *,
    suspended_keys: Iterable[str] = (),
    commodity_symbols: Iterable[str] = (),
    asset_type_overrides: dict[str, AssetType | str] | None = None,
    canonical_id_overrides: dict[str, str] | None = None,
    isin_overrides: dict[str, str] | None = None,
) -> InstrumentParseResult:
    """Parse documented Upstox BOD JSON instrument rows into canonical records.

    Documented row fields used: ``instrument_key``, ``exchange``, ``segment``, ``isin``,
    ``name``, ``trading_symbol``, ``instrument_type``, ``lot_size``, ``tick_size``,
    ``security_type``, ``exchange_token``, ``freeze_quantity``. Non-cash segments are
    skipped; malformed cash rows are quarantined as typed issues rather than guessed.
    """

    rows = _decode_instrument_rows(payload)
    suspended = set(suspended_keys)
    commodity = {symbol.upper() for symbol in commodity_symbols}
    overrides = dict(asset_type_overrides or {})
    id_overrides = dict(canonical_id_overrides or {})
    isin_crosswalk = {key.upper(): value.upper() for key, value in (isin_overrides or {}).items()}

    records: list[InstrumentRecord] = []
    issues: list[InstrumentIssue] = []
    skipped = 0
    seen_keys: set[str] = set()
    seen_ids: set[str] = set()

    for index, row in enumerate(rows):
        locator = f"/{index}"
        segment = row.get("segment")
        if segment not in SUPPORTED_UPSTOX_SEGMENTS:
            skipped += 1
            continue
        instrument_key = row.get("instrument_key")
        exchange_raw = row.get("exchange")
        exchange = str(exchange_raw).strip().upper() if isinstance(exchange_raw, str) else ""
        if not isinstance(instrument_key, str) or not instrument_key.strip():
            issues.append(InstrumentIssue(locator, "MISSING_INSTRUMENT_KEY", "instrument_key is required"))
            continue
        instrument_key = instrument_key.strip()
        if exchange not in _SUPPORTED_EXCHANGES:
            issues.append(
                InstrumentIssue(locator, "UNSUPPORTED_EXCHANGE", f"exchange {exchange_raw!r} is not NSE/BSE cash")
            )
            continue
        name_raw = row.get("name")
        symbol_raw = row.get("trading_symbol")
        name = name_raw.strip() if isinstance(name_raw, str) else ""
        symbol = symbol_raw.strip() if isinstance(symbol_raw, str) else ""
        if not name or not symbol:
            issues.append(InstrumentIssue(locator, "MISSING_IDENTITY_FIELD", "name and trading_symbol are required"))
            continue
        isin_raw = row.get("isin")
        isin: str | None
        if isin_raw is None or (isinstance(isin_raw, str) and isin_raw.strip() in {"", "-"}):
            isin = None
        elif isinstance(isin_raw, str):
            isin = isin_raw.strip().upper()
            if len(isin) != 12 or not isin[:2].isalpha() or not isin[2:].isalnum():
                issues.append(InstrumentIssue(locator, "INVALID_ISIN", f"invalid ISIN {isin_raw!r}"))
                continue
        else:
            issues.append(InstrumentIssue(locator, "INVALID_ISIN", "ISIN must be a string"))
            continue
        try:
            lot_size = parse_decimal(row.get("lot_size", 1), field="lot_size")
            if lot_size <= 0:
                raise MalformedPayloadError("lot_size must be positive")
            tick_raw = row.get("tick_size")
            tick_size = parse_decimal(tick_raw, field="tick_size") if tick_raw is not None else None
            if tick_size is not None and tick_size <= 0:
                raise MalformedPayloadError("tick_size must be positive")
            freeze_raw = row.get("freeze_quantity")
            freeze_quantity = parse_decimal(freeze_raw, field="freeze_quantity") if freeze_raw is not None else None
            if freeze_quantity is not None and freeze_quantity < 0:
                raise MalformedPayloadError("freeze_quantity must be nonnegative")
        except MalformedPayloadError as exc:
            issues.append(InstrumentIssue(locator, "INVALID_TRADING_UNIT", exc.message))
            continue

        if instrument_key in seen_keys:
            issues.append(
                InstrumentIssue(locator, "DUPLICATE_PROVIDER_KEY", f"duplicate instrument_key {instrument_key}")
            )
            continue
        # Preserve provider-supplied ISIN if absent and a curated crosswalk supplies it.
        if isin is None and instrument_key.upper() in isin_crosswalk:
            isin = isin_crosswalk[instrument_key.upper()]

        override = (
            overrides.get(instrument_key)
            or overrides.get(isin or "")
            or overrides.get(f"{exchange}:{symbol}")
            or overrides.get(symbol)
        )
        if override is not None:
            try:
                asset_type = override if isinstance(override, AssetType) else AssetType(override)
            except ValueError:
                issues.append(
                    InstrumentIssue(locator, "UNKNOWN_ASSET_TYPE", f"override {override!r} is not a valid asset type")
                )
                continue
        elif _is_non_equity_debt_row(row):
            skipped += 1
            continue
        else:
            asset_type = _classify_upstox_asset_type(row, commodity)
        if asset_type in _FUND_TYPES:
            issues.append(
                InstrumentIssue(
                    locator,
                    "UNSUPPORTED_FUND_FILE_ROW",
                    "Upstox cash-equity instrument file parser does not build fund rows; use AMFI crosswalk",
                )
            )
            continue

        instrument_id = id_overrides.get(instrument_key) or canonical_listing_id(exchange, isin, symbol)
        if instrument_id in seen_ids:
            issues.append(
                InstrumentIssue(
                    locator, "DUPLICATE_LISTING_IDENTITY", f"{exchange}:{isin or symbol} already registered"
                )
            )
            continue

        suspended_now = instrument_key in suspended
        quality_flags: list[str] = []
        if isin is None:
            quality_flags.append("ISIN_MISSING")
        if row.get("instrument_type") not in {"EQ", "ETF", None}:
            quality_flags.append(f"UNUSUAL_INSTRUMENT_TYPE:{row.get('instrument_type')}")
        aliases: list[InstrumentAlias] = []
        for historical in row.get("historical_symbols") or []:
            if isinstance(historical, str) and historical.strip():
                aliases.append(InstrumentAlias(symbol=historical.strip().upper(), source_id="upstox"))
        for historical_name in row.get("historical_names") or []:
            if isinstance(historical_name, str) and historical_name.strip():
                aliases.append(InstrumentAlias(name=historical_name.strip(), source_id="upstox"))

        identity = InstrumentIdentity(
            instrument_id=instrument_id,
            name=name,
            asset_type=asset_type,
            symbol=symbol,
            isin=isin,
            exchange=exchange,
            scheme_code=None,
            plan=None,
            option=None,
            active=not suspended_now,
            lot_size=lot_size,
            provider_keys={"upstox": instrument_key},
        )
        exchange_token = row.get("exchange_token")
        records.append(
            InstrumentRecord(
                identity=identity,
                aliases=tuple(aliases),
                segment=str(segment),
                exchange_token=str(exchange_token) if exchange_token is not None else None,
                listing_status="suspended" if suspended_now else "active",
                base_name=name,
                instrument_type=str(row.get("instrument_type")) if row.get("instrument_type") is not None else None,
                security_type=str(row.get("security_type")) if row.get("security_type") is not None else None,
                tick_size=tick_size,
                finish_quantity=freeze_quantity,
                quality_flags=tuple(quality_flags),
            )
        )
        seen_keys.add(instrument_key)
        seen_ids.add(instrument_id)

    return InstrumentParseResult(
        records=tuple(records),
        issues=tuple(issues),
        total_rows=len(rows),
        skipped_non_cash=skipped,
    )


def build_registry_from_upstox_file(
    payload: bytes | str | list[dict[str, Any]],
    **kwargs: Any,
) -> tuple[InstrumentRegistry, InstrumentParseResult]:
    parsed = parse_upstox_instrument_file(payload, **kwargs)
    return InstrumentRegistry(parsed.records), parsed


__all__ = [
    "SUPPORTED_UPSTOX_SEGMENTS",
    "InstrumentAlias",
    "InstrumentIssue",
    "InstrumentParseResult",
    "InstrumentRecord",
    "InstrumentRegistry",
    "ListingStatus",
    "Resolution",
    "build_registry_from_upstox_file",
    "canonical_fund_id",
    "canonical_listing_id",
    "parse_upstox_instrument_file",
]
