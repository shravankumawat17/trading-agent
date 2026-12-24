"""Portfolio source failure must never silently value at cost basis."""

import os
from datetime import UTC, datetime

import pytest

from research_app.contracts import PortfolioEntry
from research_app.runtime.service import IntegratedService


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="PostgreSQL test database required")
def test_missing_live_mark_rejects_valuation(monkeypatch):
    from research_app.runtime import market_data

    service = IntegratedService(os.environ["TEST_DATABASE_URL"])
    try:
        service.ensure_initialized()
        portfolio = service.create_portfolio("Missing live mark regression")
        service.add_entry(
            portfolio.id,
            PortfolioEntry(
                instrument_id="eq:NSE:INE001A01010",
                kind="buy",
                quantity="4",
                price_inr="905",
                fees_inr="10",
                executed_at=datetime.now(UTC),
            ),
            "missing-live-mark",
        )
        monkeypatch.setenv("DATA_PROVIDER", "upstox")
        monkeypatch.setattr(market_data, "current_quotes", lambda ids: [])
        with pytest.raises(ValueError, match="missing or stale"):
            service.portfolio_summary(portfolio.id)
    finally:
        service.close()


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="PostgreSQL test database required")
def test_golden_synthetic_portfolio_values_under_upstox_mode(monkeypatch):
    from research_app.runtime.service import GOLDEN_PORTFOLIO_ID

    service = IntegratedService(os.environ["TEST_DATABASE_URL"])
    try:
        service.ensure_initialized(seed_golden=True)
        monkeypatch.setenv("DATA_PROVIDER", "upstox")
        summary = service.portfolio_summary(GOLDEN_PORTFOLIO_ID)
        assert summary.synthetic is True
        assert summary.market_value_inr >= 3700
        assert summary.cost_basis_inr >= 3630
    finally:
        service.close()
