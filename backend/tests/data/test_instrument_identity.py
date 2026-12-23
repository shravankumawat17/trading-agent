"""DATA-01: canonical instrument identity, aliases, exchange/fund variants and status."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from research_app.contracts import AssetType, InstrumentIdentity
from research_app.ingestion.errors import (
    AmbiguousInstrumentError,
    InactiveInstrumentError,
    MalformedPayloadError,
    UnknownInstrumentError,
)
from research_app.instruments.registry import (
    InstrumentAlias,
    InstrumentRecord,
    InstrumentRegistry,
    build_registry_from_upstox_file,
    canonical_fund_id,
    parse_upstox_instrument_file,
)


def _fund_record(
    scheme_code: str,
    plan: str,
    option: str,
    name: str,
    *,
    asset_type: AssetType = AssetType.MUTUAL_FUND,
) -> InstrumentRecord:
    identity = InstrumentIdentity(
        instrument_id=canonical_fund_id(scheme_code, plan, option),
        name=name,
        asset_type=asset_type,
        scheme_code=scheme_code,
        plan=plan,
        option=option,
        isin=None,
    )
    return InstrumentRecord(identity=identity, listing_status="active")


def test_duplicate_symbol_across_exchanges_requires_exchange(instrument_rows):
    registry, parsed = build_registry_from_upstox_file(instrument_rows)
    assert parsed.issues == ()
    assert parsed.skipped_non_cash == 1
    assert len(registry) == 4

    with pytest.raises(AmbiguousInstrumentError) as excinfo:
        registry.resolve(symbol="ALPHA")
    assert set(excinfo.value.candidates) == {"eq:NSE:INE001A01010", "eq:BSE:INE002A01018"}

    nse = registry.resolve(symbol="ALPHA", exchange="NSE")
    assert nse.instrument_id == "eq:NSE:INE001A01010"
    assert nse.exchange == "NSE"
    assert nse.provider_keys["upstox"] == "NSE_EQ|INE001A01010"
    bse = registry.resolve(symbol="alpha", exchange="BSE")
    assert bse.instrument_id == "eq:BSE:INE002A01018"

    by_isin = registry.resolve(isin="INE001A01010", exchange="NSE")
    assert by_isin.instrument_id == nse.instrument_id
    by_key = registry.resolve(provider="upstox", provider_key="BSE_EQ|INE002A01018")
    assert by_key.instrument_id == bse.instrument_id


def test_asset_classification_and_provider_file_quarantine():
    rows = [
        {
            "instrument_key": "NSE_EQ|INE001A01010",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE001A01010",
            "name": "Alpha Ltd",
            "trading_symbol": "ALPHA",
            "instrument_type": "EQ",
            "lot_size": 1,
        },
        {
            "instrument_key": "NSE_EQ|INF204KB14I2",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INF204KB14I2",
            "name": "Gold ETF",
            "trading_symbol": "GOLDBEES",
            "instrument_type": "ETF",
            "lot_size": 1,
        },
        {
            "instrument_key": "NSE_EQ|INF109K01111",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INF109K01111",
            "name": "Nifty 50 ETF",
            "trading_symbol": "NIFTYBEES",
            "instrument_type": "ETF",
            "lot_size": 1,
        },
        # Malformed/non-cash rows that must not be guessed.
        {
            "instrument_key": "NSE_EQ|BAD",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "BADISIN",
            "name": "Bad ISIN",
            "trading_symbol": "BAD",
            "instrument_type": "EQ",
        },
        {
            "instrument_key": "NSE_EQ|INE009A01021",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE009A01021",
            "name": "",
            "trading_symbol": "NONAME",
            "instrument_type": "EQ",
        },
        {
            "instrument_key": "NSE_EQ|INE001A01010",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE003A01011",
            "name": "Duplicate Key",
            "trading_symbol": "DUP",
            "instrument_type": "EQ",
        },
        {
            "instrument_key": "MCX_FO|GOLD-1",
            "exchange": "MCX",
            "segment": "MCX_FO",
            "name": "Gold Futures",
            "trading_symbol": "GOLD",
        },
    ]
    parsed = parse_upstox_instrument_file(rows, commodity_symbols=("GOLDBEES",))
    assert parsed.total_rows == 7
    assert parsed.skipped_non_cash == 1
    reasons = {(issue.locator, issue.reason_code) for issue in parsed.issues}
    assert ("/3", "INVALID_ISIN") in reasons
    assert ("/4", "MISSING_IDENTITY_FIELD") in reasons
    assert ("/5", "DUPLICATE_PROVIDER_KEY") in reasons
    assert len(parsed.records) == 3
    types = {record.identity.symbol: record.identity.asset_type for record in parsed.records}
    assert types == {"ALPHA": AssetType.EQUITY, "GOLDBEES": AssetType.COMMODITY_ETF, "NIFTYBEES": AssetType.ETF}
    assert all(record.identity.provider_keys.get("upstox") for record in parsed.records)


def test_renamed_alias_validity_suspended_and_delisted():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    end = datetime(2025, 6, 1, tzinfo=UTC)
    record = InstrumentRecord(
        identity=InstrumentIdentity(
            instrument_id="eq:NSE:INE001A01010",
            name="Alpha New Name Ltd",
            asset_type=AssetType.EQUITY,
            symbol="ANEW",
            isin="INE001A01010",
            exchange="NSE",
            active=False,
            lot_size=Decimal(1),
            valid_from=start,
            valid_to=end,
            provider_keys={"upstox": "NSE_EQ|INE001A01010"},
        ),
        aliases=(InstrumentAlias(symbol="AOLD", name="Alpha Old Name Ltd", valid_from=start, valid_to=end),),
        listing_status="delisted",
    )
    registry = InstrumentRegistry([record])
    resolved = registry.resolve(symbol="AOLD", exchange="NSE", as_of=datetime(2024, 6, 1, tzinfo=UTC))
    assert resolved.instrument_id == "eq:NSE:INE001A01010"
    assert resolved.symbol == "ANEW"

    # Alias does not resolve outside the validity window; the renamed symbol resolves inside.
    with pytest.raises(UnknownInstrumentError):
        registry.resolve(symbol="AOLD", exchange="NSE", as_of=datetime(2026, 6, 1, tzinfo=UTC))
    with pytest.raises(UnknownInstrumentError):
        registry.resolve(symbol="ANEW", exchange="NSE", as_of=datetime(2026, 6, 1, tzinfo=UTC))

    # A delisted record without a bounded validity window is never silently treated as active.
    delisted = InstrumentRegistry(
        [
            InstrumentRecord(
                identity=InstrumentIdentity(
                    instrument_id="eq:NSE:INE009A01021",
                    name="Dead Co",
                    asset_type=AssetType.EQUITY,
                    symbol="DEAD",
                    isin="INE009A01021",
                    exchange="NSE",
                    active=False,
                ),
                listing_status="delisted",
            )
        ]
    )
    with pytest.raises(InactiveInstrumentError) as excinfo:
        delisted.resolve(symbol="DEAD", exchange="NSE")
    assert excinfo.value.code == "INSTRUMENT_DELISTED"

    suspended = InstrumentRegistry(
        [
            InstrumentRecord(
                identity=InstrumentIdentity(
                    instrument_id="eq:NSE:INE001A01010",
                    name="Suspended Co",
                    asset_type=AssetType.EQUITY,
                    symbol="SUSP",
                    isin="INE001A01010",
                    exchange="NSE",
                    active=False,
                    provider_keys={"upstox": "NSE_EQ|INE001A01010"},
                ),
                listing_status="suspended",
            )
        ]
    )
    with pytest.raises(InactiveInstrumentError) as excinfo:
        suspended.resolve(provider="upstox", provider_key="NSE_EQ|INE001A01010", as_of=datetime(2026, 1, 1, tzinfo=UTC))
    assert excinfo.value.code == "INSTRUMENT_SUSPENDED"
    with pytest.raises(UnknownInstrumentError):
        suspended.resolve(provider="upstox", provider_key="NSE_EQ|UNKNOWN")
    with pytest.raises(UnknownInstrumentError):
        suspended.resolve(symbol="NOPE", exchange="NSE")

    # Provider-key parse suspension marks the row inactive.
    parsed = parse_upstox_instrument_file(
        [
            {
                "instrument_key": "NSE_EQ|INE001A01010",
                "exchange": "NSE",
                "segment": "NSE_EQ",
                "isin": "INE001A01010",
                "name": "Suspended Co",
                "trading_symbol": "SUSP",
                "instrument_type": "EQ",
                "lot_size": 1,
            }
        ],
        suspended_keys=("NSE_EQ|INE001A01010",),
    )
    assert parsed.records[0].status == "suspended"
    assert parsed.records[0].identity.active is False


def test_fund_plan_option_variants_are_not_collapsed():
    records = [
        _fund_record("100001", "direct", "growth", "Sample Equity Fund - Direct Growth"),
        _fund_record("100001", "direct", "idcw", "Sample Equity Fund - Direct IDCW"),
        _fund_record("100001", "regular", "growth", "Sample Equity Fund - Regular Growth"),
        _fund_record("100001", "regular", "idcw", "Sample Equity Fund - Regular IDCW"),
        _fund_record(
            "100002", "direct", "growth", "Sample Commodity Fund - Direct Growth", asset_type=AssetType.COMMODITY_FUND
        ),
    ]
    registry = InstrumentRegistry(records)
    assert canonical_fund_id("100001", "direct", "growth") == "mf:100001:DIRECT:GROWTH"
    with pytest.raises(AmbiguousInstrumentError):
        registry.resolve(scheme_code="100001")
    with pytest.raises(AmbiguousInstrumentError):
        registry.resolve(scheme_code="100001", plan="direct")
    selected = registry.resolve(scheme_code="100001", plan="direct", option="growth")
    assert selected.instrument_id == "mf:100001:DIRECT:GROWTH"
    assert selected.asset_type == AssetType.MUTUAL_FUND
    commodity = registry.resolve(scheme_code="100002", plan="direct", option="growth")
    assert commodity.asset_type == AssetType.COMMODITY_FUND
    with pytest.raises(UnknownInstrumentError):
        registry.resolve(scheme_code="100001", plan="direct", option="bonus")

    # Duplicate registration fails closed rather than overwriting.
    with pytest.raises(MalformedPayloadError) as excinfo:
        InstrumentRegistry([records[0], records[0]])
    assert excinfo.value.code == "DUPLICATE_INSTRUMENT_ID"
