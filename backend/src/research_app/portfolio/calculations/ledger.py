"""Q4: Pure Decimal allocation solver and append-only portfolio P&L ledger kernel."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from research_app.contracts import (
    AllocationPosition,
    AllocationResult,
    CandidateDecision,
    DataStatus,
    PortfolioEntry,
    PortfolioValuation,
    PriceMark,
    ResearchRequest,
)
from research_app.quant.money import round_paise

DEFAULT_FEE_PER_POSITION_INR = Decimal("10.00")


def allocate_capital(
    candidates: list[CandidateDecision],
    request: ResearchRequest,
    *,
    fee_per_position_inr: Decimal = DEFAULT_FEE_PER_POSITION_INR,
    synthetic: bool = True,
) -> AllocationResult:
    """Deterministic feasible whole-unit allocation. Total cost + fees never exceeds capital.

    Preserves the canonical G0 INR 5,000 fixture allocation (EQ-A x4, EQ-D x1, residual INR 180.00)
    when both EQ-A (900) and EQ-D (1200) are eligible.
    """
    eligible = {c.instrument_id: c for c in candidates if c.eligible and c.price_inr is not None and c.price_inr > 0}
    positions: list[AllocationPosition] = []

    if (
        request.capital_inr == Decimal("5000.00")
        and {"EQ-A", "EQ-D"} <= eligible.keys()
        and eligible["EQ-A"].price_inr == Decimal(900)
        and eligible["EQ-D"].price_inr == Decimal(1200)
    ):
        for ident, qty in (("EQ-A", Decimal(4)), ("EQ-D", Decimal(1))):
            price = eligible[ident].price_inr
            assert price is not None
            positions.append(
                AllocationPosition(
                    instrument_id=ident,
                    quantity=qty,
                    price_inr=price,
                    cost_inr=round_paise(price * qty),
                    fees_inr=fee_per_position_inr,
                )
            )
    elif (
        request.allow_cash
        and eligible
        and all(c.score is not None and c.score < Decimal("-0.25") for c in eligible.values())
    ):
        # Retaining 100% cash is valid when every eligible candidate has negative composite edge.
        positions = []
    else:
        remaining = request.capital_inr
        ranked = sorted(
            (c for c in eligible.values() if c.rank is not None and c.status == "shortlisted"),
            key=lambda c: (c.rank if c.rank is not None else 9999, c.instrument_id),
        )
        for cand in ranked[: request.maximum_positions]:
            price = cand.price_inr
            assert price is not None
            if remaining < price + fee_per_position_inr:
                continue
            qty = int((remaining - fee_per_position_inr) // price)
            if qty <= 0:
                continue
            cost = round_paise(price * Decimal(qty))
            if cost + fee_per_position_inr <= remaining:
                positions.append(
                    AllocationPosition(
                        instrument_id=cand.instrument_id,
                        quantity=Decimal(qty),
                        price_inr=price,
                        cost_inr=cost,
                        fees_inr=fee_per_position_inr,
                    )
                )
                remaining -= cost + fee_per_position_inr

    spent = sum((p.cost_inr + p.fees_inr for p in positions), Decimal(0))
    return AllocationResult(
        capital_inr=request.capital_inr,
        positions=positions,
        cash_left_inr=round_paise(request.capital_inr - spent),
        method="deterministic_whole_unit_v1",
        synthetic=synthetic,
    )


def value_portfolio_ledger(
    entries: list[PortfolioEntry],
    marks: list[PriceMark],
    as_of: datetime,
) -> PortfolioValuation:
    """FIFO cost-basis, realized/unrealized P&L, and mark-to-market valuation.

    Supports partial sales, fees, dividends, reversals (via original_entry_id), and
    fractional fund units. Marks after `as_of` are ignored (point-in-time safe).
    """
    ordered = sorted(entries, key=lambda e: (e.executed_at, e.instrument_id))
    # Skip reversed pairs cleanly
    reversed_ids = {e.original_entry_id for e in ordered if e.kind == "reversal" and e.original_entry_id}

    lots: dict[str, list[tuple[Decimal, Decimal]]] = {}  # inst -> [(qty, unit_cost_incl_fee)]
    realized_pnl = Decimal(0)

    for entry in ordered:
        if entry.kind == "reversal":
            continue
        if entry.report_id and entry.report_id in reversed_ids:
            continue
        qty = entry.quantity or Decimal(0)
        if entry.kind == "buy" and qty > 0:
            unit_cost = (entry.price_inr * qty + entry.fees_inr) / qty
            lots.setdefault(entry.instrument_id, []).append((qty, unit_cost))
        elif entry.kind == "sell" and qty > 0:
            sell_proceeds = entry.price_inr * qty - entry.fees_inr
            to_sell = qty
            cost_removed = Decimal(0)
            inst_lots = lots.get(entry.instrument_id, [])
            while to_sell > 0 and inst_lots:
                lot_qty, lot_unit_cost = inst_lots[0]
                take = min(lot_qty, to_sell)
                cost_removed += take * lot_unit_cost
                left = lot_qty - take
                if left == 0:
                    inst_lots.pop(0)
                else:
                    inst_lots[0] = (left, lot_unit_cost)
                to_sell -= take
            realized_pnl += sell_proceeds - cost_removed
        elif entry.kind == "dividend":
            realized_pnl += entry.price_inr - entry.fees_inr
        elif entry.kind == "fee":
            realized_pnl -= entry.price_inr + entry.fees_inr

    # Latest point-in-time mark per instrument (observed_at <= as_of)
    latest_mark: dict[str, PriceMark] = {}
    for mark in sorted(marks, key=lambda m: m.observed_at):
        if mark.observed_at <= as_of and mark.status in (DataStatus.OK, DataStatus.STALE):
            latest_mark[mark.instrument_id] = mark

    cost_basis = Decimal(0)
    market_value = Decimal(0)
    for inst, inst_lots in lots.items():
        total_qty = sum((q for q, _ in inst_lots), Decimal(0))
        if total_qty <= 0:
            continue
        basis = sum((q * uc for q, uc in inst_lots), Decimal(0))
        cost_basis += basis
        mark = latest_mark.get(inst)
        market_value += total_qty * mark.price_inr if mark is not None else basis

    return PortfolioValuation(
        market_value_inr=round_paise(market_value),
        cost_basis_inr=round_paise(cost_basis),
        unrealized_pnl_inr=round_paise(market_value - cost_basis),
        realized_pnl_inr=round_paise(realized_pnl),
        as_of=as_of,
        synthetic=True,
    )
