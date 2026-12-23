from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import ResearchRequest
from research_app.fixtures import FixtureData
from research_app.ingestion.upstox_auth import UpstoxAuthManager
from research_app.runtime.market_data import upstox_snapshot, worker_snapshot


def request():
    return ResearchRequest(
        capital_inr="5000",
        asset_types=["equity"],
        horizon={"value": 30, "unit": "calendar_day"},
        as_of=datetime(2026, 12, 23, tzinfo=UTC),
        instrument_ids=["EQ-A"],
    )


def test_selected_live_adapter_observations_reach_snapshot():
    import asyncio

    req = request()
    fixture = FixtureData().snapshot(req)
    instrument = fixture.instruments[0]
    observation = fixture.observations[0].model_copy(update={"value": 1234})
    adapter = SimpleNamespace(
        instruments=AsyncMock(return_value=SimpleNamespace(status="ok", instruments=[instrument])),
        history=AsyncMock(return_value=SimpleNamespace(status="ok", observations=[])),
        quotes=AsyncMock(return_value=SimpleNamespace(status="ok", observations=[observation])),
    )
    result = asyncio.run(upstox_snapshot(req, adapter))
    assert result.observations[0].value == 1234
    assert not result.synthetic
    adapter.quotes.assert_awaited_once()


def test_live_selection_never_silently_uses_fixture(monkeypatch):
    monkeypatch.setenv("DATA_PROVIDER", "upstox")
    monkeypatch.setenv("UPSTOX_OWNER_CONSENT", "0")
    with pytest.raises(ValueError, match="CONSENT"):
        worker_snapshot(request(), FixtureData())


def test_callback_escapes_untrusted_error():
    manager = UpstoxAuthManager(api_key="test", api_secret="test", analytics_token="")
    with TestClient(create_app(database_url="", upstox_auth=manager)) as client:
        response = client.get(
            "/api/v1/providers/upstox/callback",
            params={"error": "access_denied", "error_description": "<script>alert(1)</script>"},
        )
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text


def test_broad_discovery_history_and_chart_use_actual_adapter(monkeypatch):
    import asyncio

    from upstox_flow_harness import IDENT, mock_adapter

    from research_app.runtime import market_data

    async def acquire():
        async with mock_adapter() as adapter:
            req = request().model_copy(update={"instrument_ids": [], "as_of": datetime.now(UTC)})
            snapshot = await upstox_snapshot(req, adapter)
            assert [i.instrument_id for i in snapshot.instruments] == [IDENT]
            assert snapshot.synthetic is False
            assert any(o.kind == "quote" and o.value == 925 for o in snapshot.observations)
            assert any(o.kind == "candle" for o in snapshot.observations)
            assert all(o.evidence.source_id == "upstox" for o in snapshot.observations)

    asyncio.run(acquire())
    monkeypatch.setattr(market_data, "market_adapter", mock_adapter)
    series = market_data.asset_series(IDENT)
    assert len(series.candles) == 3
    assert series.candles[0].open == 900
    assert series.candles[0].close == 925
    assert not series.synthetic
    quotes = market_data.current_quotes({IDENT})
    assert quotes[0].value == 925


def test_descending_candles_retain_raw_source_locators():
    from research_app.ingestion.parsers import parse_upstox_candles

    parsed = parse_upstox_candles(
        {
            "data": {
                "candles": [
                    ["2026-12-22T00:00:00+05:30", 10, 12, 9, 11, 100],
                    ["2026-12-21T00:00:00+05:30", 10, 12, 9, 11, 100],
                ]
            }
        },
        instrument_id="test",
        interval="days/1",
        source_url="https://example.test",
        retrieved_at=datetime.now(UTC),
        newest_first=None,
    )
    assert len(parsed.records) == 2
    assert not parsed.quarantined
    assert parsed.records[0].source_locator == "data.candles[0]"
