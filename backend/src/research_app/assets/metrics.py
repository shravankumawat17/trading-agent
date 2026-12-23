"""Q2: Asset-specific metrics for Indian equities, ETFs, mutual funds, and commodity exposure."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import Field

from research_app.contracts import StrictModel


class EquityMetrics(StrictModel):
    instrument_id: str
    pe_ratio: Decimal | None = None
    pb_ratio: Decimal | None = None
    roe: Decimal | None = None
    statement_scope: Literal["consolidated", "standalone"] | None = None
    missing_fields: list[str] = Field(default_factory=list)


def compute_equity_metrics(
    *,
    instrument_id: str,
    price_inr: Decimal | None,
    eps_inr: Decimal | None,
    book_value_per_share_inr: Decimal | None,
    net_income_inr: Decimal | None = None,
    equity_inr: Decimal | None = None,
    statement_scope: Literal["consolidated", "standalone"] | None = None,
) -> EquityMetrics:
    """Negative or zero EPS/book value yields undefined (None) P/E or P/B."""
    missing: list[str] = []
    pe = None
    if price_inr is not None and eps_inr is not None and eps_inr > 0:
        pe = price_inr / eps_inr
    else:
        missing.append("pe_ratio")

    pb = None
    if price_inr is not None and book_value_per_share_inr is not None and book_value_per_share_inr > 0:
        pb = price_inr / book_value_per_share_inr
    else:
        missing.append("pb_ratio")

    roe = None
    if net_income_inr is not None and equity_inr is not None and equity_inr > 0:
        roe = net_income_inr / equity_inr
    else:
        missing.append("roe")

    return EquityMetrics(
        instrument_id=instrument_id,
        pe_ratio=pe,
        pb_ratio=pb,
        roe=roe,
        statement_scope=statement_scope,
        missing_fields=missing,
    )


def etf_premium_discount(market_price_inr: Decimal | None, nav_inr: Decimal | None) -> Decimal | None:
    """ETF market price deviation relative to NAV as a fraction."""
    if market_price_inr is None or nav_inr is None or nav_inr <= 0:
        return None
    return (market_price_inr - nav_inr) / nav_inr


def mutual_fund_units_for_amount(
    amount_inr: Decimal,
    nav_inr: Decimal,
    minimum_purchase_inr: Decimal = Decimal(100),
    exit_load_fraction: Decimal = Decimal(0),
) -> dict[str, Decimal | bool | str]:
    """Fractional mutual fund unit purchase semantics with minimum check."""
    if amount_inr < minimum_purchase_inr or nav_inr <= 0:
        return {"eligible": False, "units": Decimal(0), "reason": "BELOW_MINIMUM_PURCHASE"}
    units = (amount_inr / nav_inr).quantize(Decimal("0.0001"))
    return {
        "eligible": True,
        "units": units,
        "nav_basis": "provisional_forward_nav",
        "exit_load_fraction": exit_load_fraction,
    }


def commodity_vehicle_spread(
    vehicle_price_inr: Decimal | None, underlying_reference_inr: Decimal | None
) -> Decimal | None:
    """Keep underlying commodity benchmark strictly separate from investable vehicle price."""
    if vehicle_price_inr is None or underlying_reference_inr is None or underlying_reference_inr <= 0:
        return None
    return (vehicle_price_inr - underlying_reference_inr) / underlying_reference_inr
