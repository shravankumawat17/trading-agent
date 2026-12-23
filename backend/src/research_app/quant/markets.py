"""Point-in-time returns and corporate-action adjustment kernels."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, Field

from research_app.contracts import StrictModel


class CorporateAction(StrictModel):
    instrument_id: str
    ex_date: AwareDatetime
    kind: Literal["split", "bonus", "dividend"]
    ratio: Decimal | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, ge=0)
    action_id: str | None = None


class PricePoint(StrictModel):
    timestamp: AwareDatetime
    close: Decimal | None = None
    adjusted: bool = False


class AdjustmentResult(StrictModel):
    instrument_id: str
    method: str = "adjust_for_corporate_actions"
    method_version: str = "1.0.0"
    adjusted_closes: list[Decimal | None]
    applied_actions: list[str]
    skipped_already_adjusted: bool = False
    units: str = "INR"
    assumptions: list[str] = Field(default_factory=list)


def price_returns(closes: list[Decimal | None]) -> list[Decimal | None]:
    """Simple period-over-period price returns. Missing inputs yield None (never 0)."""
    if len(closes) <= 1:
        return [None] * len(closes)
    result: list[Decimal | None] = [None]
    for i in range(1, len(closes)):
        prev, curr = closes[i - 1], closes[i]
        if prev is None or curr is None or prev == 0:
            result.append(None)
        else:
            result.append((curr / prev) - Decimal(1))
    return result


def total_returns(closes: list[Decimal | None], dividends_by_index: dict[int, Decimal]) -> list[Decimal | None]:
    """Simple total returns including cash dividends attributed to ex-date index."""
    if len(closes) <= 1:
        return [None] * len(closes)
    result: list[Decimal | None] = [None]
    for i in range(1, len(closes)):
        prev, curr = closes[i - 1], closes[i]
        if prev is None or curr is None or prev == 0:
            result.append(None)
        else:
            div = dividends_by_index.get(i, Decimal(0))
            result.append(((curr + div) / prev) - Decimal(1))
    return result


def window_return(closes: list[Decimal | None], start_idx: int, end_idx: int) -> Decimal | None:
    """Cumulative price return from start_idx to end_idx inclusive."""
    if start_idx < 0 or end_idx < start_idx or end_idx >= len(closes):
        return None
    start_val, end_val = closes[start_idx], closes[end_idx]
    if start_val is None or end_val is None or start_val == 0:
        return None
    return (end_val / start_val) - Decimal(1)


def adjust_for_corporate_actions(
    instrument_id: str,
    series: list[PricePoint],
    actions: list[CorporateAction],
) -> AdjustmentResult:
    """Backward-adjust raw closes for split/bonus actions without double-adjusting.

    Dividends are NOT subtracted from split-adjusted prices here; account for them
    explicitly via `total_returns`.
    """
    if not series:
        return AdjustmentResult(instrument_id=instrument_id, adjusted_closes=[], applied_actions=[])

    if any(pt.adjusted for pt in series):
        return AdjustmentResult(
            instrument_id=instrument_id,
            adjusted_closes=[pt.close for pt in series],
            applied_actions=[],
            skipped_already_adjusted=True,
            assumptions=["Input series already marked adjusted; skipped to prevent double adjustment"],
        )

    adjusted: list[Decimal | None] = [pt.close for pt in series]
    applied: list[str] = []
    seen_actions: set[str] = set()

    for action in sorted(actions, key=lambda a: (a.ex_date, a.action_id or a.kind)):
        if action.instrument_id != instrument_id or action.kind == "dividend":
            continue
        if action.ratio is None or action.ratio <= 0:
            continue
        dedupe_key = action.action_id or f"{action.kind}:{action.ex_date.isoformat()}:{action.ratio}"
        if dedupe_key in seen_actions:
            continue
        seen_actions.add(dedupe_key)

        factor = Decimal(1) / action.ratio
        touched = False
        for i, pt in enumerate(series):
            if pt.timestamp < action.ex_date and adjusted[i] is not None:
                adjusted[i] = adjusted[i] * factor  # type: ignore[operator]
                touched = True
        if touched:
            applied.append(dedupe_key)

    return AdjustmentResult(
        instrument_id=instrument_id,
        adjusted_closes=adjusted,
        applied_actions=applied,
        assumptions=[
            "Split/bonus ratio applied backwards strictly to observations before ex_date",
            "Cash dividends excluded from price adjustment; use total_returns for TR series",
        ],
    )
