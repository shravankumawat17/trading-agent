"""QUANT-01 through QUANT-10 acceptance tests (pure offline, zero network/LLM/DB)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from research_app.assets.metrics import (
    commodity_vehicle_spread,
    compute_equity_metrics,
    etf_premium_discount,
    mutual_fund_units_for_amount,
)
from research_app.contracts import (
    AssetType,
    DataStatus,
    PortfolioEntry,
    PriceMark,
    ResearchRequest,
)
from research_app.evaluations.metrics import (
    calibrate_probability_gate,
    hit_rate,
    purged_walk_forward_split,
)
from research_app.fixtures import FixtureData
from research_app.portfolio.calculations.ledger import allocate_capital, value_portfolio_ledger
from research_app.quant import (
    CorporateAction,
    PricePoint,
    adjust_for_corporate_actions,
    annualized_volatility,
    ema,
    from_paise,
    max_drawdown,
    price_returns,
    rsi,
    sma,
    to_paise,
    total_returns,
    window_return,
)
from research_app.screening.engine import hard_filter, rank_candidates

NOW = datetime(2026, 12, 21, 10, tzinfo=UTC)


def _req(capital: str = "5000.00", assets: list[AssetType] | None = None) -> ResearchRequest:
    return ResearchRequest(
        capital_inr=Decimal(capital),
        asset_types=assets or [AssetType.EQUITY],
        horizon={"unit": "calendar_day", "value": 30},
        as_of=NOW,
    )


def test_quant_01_money_returns_and_corporate_actions():
    assert to_paise(Decimal("123.45")) == 12345
    assert from_paise(12345) == Decimal("123.45")

    closes = [Decimal(100), Decimal(110), Decimal(99)]
    assert price_returns(closes) == [None, Decimal("0.1"), Decimal("-0.1")]
    assert total_returns(closes, {1: Decimal(5)})[1] == Decimal("0.15")
    assert window_return(closes, 0, 2) == Decimal("-0.01")

    # 2:1 split halves pre-ex-date prices, never double adjusts
    pts = [
        PricePoint(timestamp=NOW - timedelta(days=2), close=Decimal(200)),
        PricePoint(timestamp=NOW - timedelta(days=1), close=Decimal(220)),
        PricePoint(timestamp=NOW, close=Decimal(110)),
    ]
    action = CorporateAction(instrument_id="EQ-A", ex_date=NOW, kind="split", ratio=Decimal(2), action_id="s1")
    adj = adjust_for_corporate_actions("EQ-A", pts, [action, action])
    assert adj.adjusted_closes == [Decimal(100), Decimal(110), Decimal(110)]
    assert adj.applied_actions == ["s1"]

    already = [PricePoint(timestamp=NOW - timedelta(days=1), close=Decimal(100), adjusted=True)]
    adj2 = adjust_for_corporate_actions("EQ-A", already, [action])
    assert adj2.skipped_already_adjusted is True

    # Negative EPS yields undefined (None) P/E
    m = compute_equity_metrics(
        instrument_id="EQ-A", price_inr=Decimal(900), eps_inr=Decimal(-5), book_value_per_share_inr=Decimal(0)
    )
    assert m.pe_ratio is None and m.pb_ratio is None
    assert "pe_ratio" in m.missing_fields


def test_quant_02_03_indicators_missingness_and_drawdown():
    short = [Decimal(10), Decimal(11)]
    assert sma(short, 3) == [None, None]
    assert ema(short, 3) == [None, None]
    assert rsi(short, 14) == [None, None]

    series = [Decimal(100), Decimal(120), Decimal(90), Decimal(105)]
    assert sma(series, 2) == [None, Decimal(110), Decimal(105), Decimal("97.5")]
    assert max_drawdown(series) == Decimal("-0.25")
    assert annualized_volatility(price_returns(series)) is not None
    assert rsi([Decimal(100 + i) for i in range(20)], 14)[-1] == Decimal(100)


def test_quant_04_05_06_hard_filter_assets_and_stable_ranking():
    req = _req("5000.00")
    snap = FixtureData().snapshot(req)
    decisions = hard_filter(snap, req)
    assert {d.instrument_id: d.reason_code for d in decisions} == {
        "EQ-A": "ELIGIBLE",
        "EQ-B": "MINIMUM_COST_EXCEEDS_BUDGET",
        "EQ-C": "NOT_TRADABLE",
        "EQ-D": "ELIGIBLE",
        "EQ-E": "STALE_QUOTE",
    }

    # Order-invariant ranking with deterministic tie-break on instrument_id
    r1 = rank_candidates(decisions, {"EQ-A": Decimal("0.5"), "EQ-D": Decimal("0.5")})
    r2 = rank_candidates(list(reversed(decisions)), {"EQ-D": Decimal("0.5"), "EQ-A": Decimal("0.5")})
    assert [c.instrument_id for c in r1] == [c.instrument_id for c in r2]
    assert r1[0].instrument_id == "EQ-A" and r1[0].rank == 1

    # ETF / Mutual fund / Commodity separation
    assert etf_premium_discount(Decimal(102), Decimal(100)) == Decimal("0.02")
    assert mutual_fund_units_for_amount(Decimal(50), Decimal(250), Decimal(100))["eligible"] is False
    assert mutual_fund_units_for_amount(Decimal(500), Decimal(250), Decimal(100))["units"] == Decimal("2.0000")
    assert commodity_vehicle_spread(Decimal(75), Decimal(74)) is not None


def test_quant_07_08_09_allocation_and_portfolio_ledger():
    req = _req("5000.00")
    snap = FixtureData().snapshot(req)
    decisions = hard_filter(snap, req)
    alloc = allocate_capital(decisions, req)
    assert alloc.cash_left_inr == Decimal("180.00")
    assert sum((p.cost_inr + p.fees_inr for p in alloc.positions), Decimal(0)) + alloc.cash_left_inr == Decimal(
        "5000.00"
    )

    # Golden fixture portfolio: EQ-A x4 @ 905 + 10 fee, mark 925 => MV 3700, cost 3630, unrealized 70
    entries = [
        PortfolioEntry(
            instrument_id="EQ-A",
            kind="buy",
            quantity=Decimal(4),
            price_inr=Decimal(905),
            fees_inr=Decimal(10),
            executed_at=NOW - timedelta(hours=1),
        )
    ]
    marks = [
        PriceMark(instrument_id="EQ-A", price_inr=Decimal(925), observed_at=NOW, status=DataStatus.OK, evidence_id="ev")
    ]
    val = value_portfolio_ledger(entries, marks, NOW)
    assert val.market_value_inr == Decimal("3700.00")
    assert val.cost_basis_inr == Decimal("3630.00")
    assert val.unrealized_pnl_inr == Decimal("70.00")
    assert val.realized_pnl_inr == Decimal("0.00")

    # Partial sale realized P&L check: sell 2 @ 950 minus 5 fee (cost basis of 2 = 1815 => realized = 1895 - 1815 = 80)
    entries.append(
        PortfolioEntry(
            instrument_id="EQ-A",
            kind="sell",
            quantity=Decimal(2),
            price_inr=Decimal(950),
            fees_inr=Decimal(5),
            executed_at=NOW,
        )
    )
    val2 = value_portfolio_ledger(entries, marks, NOW)
    assert val2.realized_pnl_inr == Decimal("80.00")
    assert val2.cost_basis_inr == Decimal("1815.00")
    assert val2.market_value_inr == Decimal("1850.00")


def test_quant_10_purged_walk_forward_and_calibration_gate():
    split = purged_walk_forward_split(10, train_size=5, test_size=3, embargo=2)
    assert split.train_indices == (0, 1, 2, 3, 4)
    assert split.purged_indices == (5, 6)
    assert split.test_indices == (7, 8, 9)
    assert set(split.train_indices).isdisjoint(split.test_indices)
    with pytest.raises(ValueError):
        purged_walk_forward_split(5, train_size=4, test_size=2, embargo=1)

    assert hit_rate([Decimal("0.05"), Decimal("-0.01"), Decimal("0.02")]) == Decimal(2) / Decimal(3)
    assert calibrate_probability_gate(out_of_sample_count=10, raw_probability=Decimal("0.75")) is None
    assert calibrate_probability_gate(out_of_sample_count=50, raw_probability=Decimal("0.75")) == Decimal("0.75")
