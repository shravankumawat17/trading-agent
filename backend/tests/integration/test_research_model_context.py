from datetime import UTC, datetime

from research_app.contracts import ResearchRequest
from research_app.fixtures import FixtureData
from research_app.models.gateway import LocalModelGateway, NvidiaModelGateway
from research_app.models.research import research_context, select_research_gateway
from research_app.screening.engine import hard_filter


def test_restricted_market_evidence_is_routed_locally_and_context_contains_prices():
    request = ResearchRequest(
        capital_inr="5000",
        asset_types=["equity"],
        horizon={"value": 30, "unit": "calendar_day"},
        as_of=datetime.now(UTC),
    )
    snapshot = FixtureData().snapshot(request)
    snapshot = snapshot.model_copy(update={"synthetic": False})
    gateway = NvidiaModelGateway(api_key="test-key", model="nvidia/nemotron-3-ultra-550b-a55b")
    assert isinstance(select_research_gateway(gateway, snapshot), LocalModelGateway)
    context, ids = research_context(snapshot, hard_filter(snapshot, request))
    assert '"value": "900"' in context
    assert "evidence-EQ-A" in ids
