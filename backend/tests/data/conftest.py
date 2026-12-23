"""Shared synthetic fixtures for DATA-lane contract tests (offline only)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest


@pytest.fixture
def retrieved_at() -> datetime:
    return datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


@pytest.fixture
def instrument_rows() -> list[dict]:
    return [
        {
            "instrument_key": "NSE_EQ|INE001A01010",
            "exchange": "NSE",
            "segment": "NSE_EQ",
            "isin": "INE001A01010",
            "name": "Alpha Industries Ltd",
            "trading_symbol": "ALPHA",
            "instrument_type": "EQ",
            "lot_size": 1,
            "tick_size": "0.05",
            "exchange_token": "1001",
            "security_type": "NORMAL",
        },
        {
            "instrument_key": "BSE_EQ|INE002A01018",
            "exchange": "BSE",
            "segment": "BSE_EQ",
            "isin": "INE002A01018",
            "name": "Alpha Industries Ltd",
            "trading_symbol": "ALPHA",
            "instrument_type": "EQ",
            "lot_size": 1,
            "tick_size": "0.05",
            "exchange_token": "5001",
            "security_type": "NORMAL",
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
            "tick_size": "0.01",
            "exchange_token": "1002",
            "security_type": "NORMAL",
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
            "tick_size": "0.01",
            "exchange_token": "1003",
            "security_type": "NORMAL",
        },
        {
            "instrument_key": "MCX_FO|GOLD-1",
            "exchange": "MCX",
            "segment": "MCX_FO",
            "isin": "",
            "name": "Gold Futures",
            "trading_symbol": "GOLD",
            "instrument_type": "FUT",
        },
    ]
