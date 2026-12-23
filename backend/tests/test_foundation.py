from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from research_app.api import create_app
from research_app.contracts import AssetType, ResearchRequest, RunStatus
from research_app.fixtures import FixtureData, FixtureModel, FixtureQuant


def test_request_validates_capital_and_timezone():
    body = {
        "capital_inr": "5000.00",
        "asset_types": ["equity"],
        "horizon": {"unit": "calendar_day", "value": 30},
        "as_of": "2026-12-21T10:00:00Z",
    }
    assert ResearchRequest.model_validate(body).capital_inr == Decimal("5000.00")
    with pytest.raises(ValidationError):
        ResearchRequest.model_validate({**body, "capital_inr": "0"})
    with pytest.raises(ValidationError):
        ResearchRequest.model_validate({**body, "as_of": "2026-12-21T10:00:00"})


def test_fixture_data_and_quant():
    request = ResearchRequest(
        capital_inr=Decimal(5000),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "calendar_day", "value": 30},
        as_of=datetime(2026, 12, 21, 10, tzinfo=UTC),
    )
    snapshot = FixtureData().snapshot(request)
    result = FixtureQuant().screen(snapshot, request)
    assert len(result) == 5
    assert {d.instrument_id: d.reason_code for d in result} == {
        "EQ-A": "ELIGIBLE",
        "EQ-B": "MINIMUM_COST_EXCEEDS_BUDGET",
        "EQ-C": "NOT_TRADABLE",
        "EQ-D": "ELIGIBLE",
        "EQ-E": "STALE_QUOTE",
    }
    allocation = FixtureQuant().allocate(result, request)
    assert allocation.cash_left_inr == Decimal(180)
    assert FixtureModel().complete("fixture").summary


def test_fixture_api_admission_and_replay():
    with TestClient(create_app()) as client:
        session = client.post("/api/v1/sessions", json={"title": "test"}, headers={"Idempotency-Key": "session-1"})
        assert session.status_code == 201
        sid = session.json()["id"]
        req = {
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "calendar_day", "value": 30},
            "as_of": "2026-12-21T10:00:00Z",
        }
        run = client.post(f"/api/v1/sessions/{sid}/runs", json=req, headers={"Idempotency-Key": "run-1"})
        assert run.status_code == 202
        rid = run.json()["id"]
        assert (
            client.post(f"/api/v1/sessions/{sid}/runs", json=req, headers={"Idempotency-Key": "run-1"}).json()["id"]
            == rid
        )
        assert client.get(f"/api/v1/runs/{rid}").json()["status"] == RunStatus.COMPLETE
        assert len(client.get(f"/api/v1/runs/{rid}/candidates").json()["items"]) == 5
        events = client.get(f"/api/v1/runs/{rid}/events?after=0").json()["items"]
        assert [event["seq"] for event in events] == list(range(1, len(events) + 1))
        assert client.get(f"/api/v1/runs/{rid}/reports/1").json()["synthetic"] is True


def test_all_asset_categories_and_rights():
    from research_app.contracts import Rights
    from research_app.fixtures import FixtureArtifactStore

    request = ResearchRequest(
        capital_inr=Decimal(5000),
        asset_types=list(AssetType),
        horizon={"unit": "calendar_day", "value": 30},
        as_of=datetime(2026, 12, 21, 10, tzinfo=UTC),
    )
    snapshot = FixtureData().snapshot(request)
    assert {i.asset_type for i in snapshot.instruments} == set(AssetType)
    assert len(snapshot.observations) == 9
    store = FixtureArtifactStore()
    artifact = store.put(b"synthetic", Rights(source_id="fixture", local_storage=True, owner_display=True))
    assert store.get(artifact, "owner_display") == b"synthetic"
    with pytest.raises(PermissionError):
        store.get(artifact, "hosted_model")
    with pytest.raises(PermissionError):
        store.put(b"restricted", Rights(source_id="restricted"))


def test_portfolio_golden_fixture():
    with TestClient(create_app()) as client:
        pid = client.post("/api/v1/portfolios", json={"title": "Synthetic"}).json()["id"]
        entry = {
            "instrument_id": "EQ-A",
            "kind": "buy",
            "quantity": "4",
            "price_inr": "905",
            "fees_inr": "10",
            "executed_at": "2026-12-21T09:00:00Z",
        }
        first = client.post(f"/api/v1/portfolios/{pid}/entries", json=entry, headers={"Idempotency-Key": "fill-1"})
        assert first.status_code == 201
        assert (
            client.post(f"/api/v1/portfolios/{pid}/entries", json=entry, headers={"Idempotency-Key": "fill-1"}).json()
            == first.json()
        )
        valuation = client.get(f"/api/v1/portfolios/{pid}/summary").json()
        assert Decimal(valuation["market_value_inr"]) == 3700
        assert Decimal(valuation["unrealized_pnl_inr"]) == 70


def test_contract_rejects_infeasible_allocation():
    from research_app.contracts import AllocationResult

    with pytest.raises(ValidationError):
        AllocationResult(capital_inr=Decimal(100), positions=[], cash_left_inr=Decimal(101), method="test")


def test_synthetic_series_agrees_with_snapshot_mark():
    with TestClient(create_app()) as client:
        equity = client.get("/api/v1/assets/EQ-A/series").json()
        fund = client.get("/api/v1/assets/MF-A/series").json()
        assert Decimal(equity["candles"][-1]["close"]) == Decimal(900)
        assert Decimal(fund["nav"][-1]["nav"]) == Decimal(250)


def test_provider_contract_supports_non_price_data():
    from research_app.contracts import ProviderQuery, ProviderResult, SourceObservation

    query = ProviderQuery(capability="news", instrument_ids=["EQ-A"], as_of=datetime(2026, 12, 21, 10, tzinfo=UTC))
    assert query.capability == "news"
    snapshot = FixtureData().snapshot(
        ResearchRequest(
            capital_inr=5000,
            asset_types=[AssetType.EQUITY],
            horizon={"unit": "calendar_day", "value": 30},
            as_of=query.as_of,
        )
    )
    fact = SourceObservation.model_validate(
        {
            **snapshot.observations[0].model_dump(),
            "kind": "announcement",
            "value": None,
            "text_value": "Synthetic filing",
            "unit": "text",
        }
    )
    result = ProviderResult(
        status="ok", source_id="synthetic", provider_version="1", capability="news", observations=[fact]
    )
    assert result.observations[0].text_value == "Synthetic filing"
