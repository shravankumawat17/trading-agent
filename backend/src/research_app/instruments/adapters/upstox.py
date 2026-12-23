"""Upstox-specific instrument identity mapping helpers and adapter re-export.

Commodity-ETF classification is a curated crosswalk because the documented BOD
instrument files expose exchange/segment/ISIN/symbol fields but not a reliable
economic-exposure category. Symbol heuristics are intentionally limited and
explicit overrides are preserved.
"""

from __future__ import annotations

from collections.abc import Iterable

from research_app.contracts import AssetType, InstrumentIdentity

from ...ingestion.upstox import PROVIDER_VERSION, UpstoxAdapter
from ..registry import InstrumentRegistry, canonical_fund_id, canonical_listing_id

DEFAULT_COMMODITY_SYMBOL_HINTS = ("GOLD", "SILVER")


def commodity_symbol_hints(extra: Iterable[str] = ()) -> tuple[str, ...]:
    hints = list(DEFAULT_COMMODITY_SYMBOL_HINTS)
    for item in extra:
        cleaned = item.strip().upper()
        if cleaned and cleaned not in hints:
            hints.append(cleaned)
    return tuple(hints)


def provider_key_index(registry: InstrumentRegistry) -> dict[str, InstrumentIdentity]:
    """Map raw Upstox keys to canonical identities using the registry."""

    index: dict[str, InstrumentIdentity] = {}
    for record in registry.records.values():
        key = record.identity.provider_keys.get("upstox")
        if key:
            index[key] = record.identity
    return index


def fund_identity(
    *,
    scheme_code: str,
    scheme_name: str,
    plan: str | None,
    option: str | None,
    asset_type: AssetType,
    isins: Iterable[str] = (),
) -> InstrumentIdentity:
    isin_list = [item.upper() for item in isins if item]
    return InstrumentIdentity(
        instrument_id=canonical_fund_id(scheme_code, plan, option),
        name=scheme_name,
        asset_type=asset_type,
        isin=isin_list[0] if isin_list else None,
        scheme_code=scheme_code,
        plan=plan,
        option=option,
        provider_keys={},
    )


__all__ = [
    "DEFAULT_COMMODITY_SYMBOL_HINTS",
    "PROVIDER_VERSION",
    "UpstoxAdapter",
    "canonical_fund_id",
    "canonical_listing_id",
    "commodity_symbol_hints",
    "fund_identity",
    "provider_key_index",
]
