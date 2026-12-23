"""Generate deterministic fixture examples from the actual G0 app."""

import json
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import ResearchRequest
from research_app.fixtures import FixtureData

root = Path(__file__).resolve().parents[3] / "fixtures"
root.mkdir(exist_ok=True)
body = {
    "capital_inr": "5000.00",
    "asset_types": ["equity"],
    "horizon": {"unit": "calendar_day", "value": 30},
    "as_of": "2026-12-21T10:00:00Z",
}
all_assets = {**body, "asset_types": ["equity", "etf", "open_end_fund", "commodity_etf", "commodity_fund"]}
with (
    patch("research_app.api.uuid4", side_effect=[UUID(int=i) for i in range(1, 50)]),
    TestClient(create_app()) as client,
):
    session = client.post(
        "/api/v1/sessions", json={"title": "Synthetic research"}, headers={"Idempotency-Key": "session"}
    ).json()
    run = client.post(f"/api/v1/sessions/{session['id']}/runs", json=body, headers={"Idempotency-Key": "run"}).json()
    rid = run["id"]
    report = client.get(f"/api/v1/runs/{rid}/reports/1").json()
    events = client.get(f"/api/v1/runs/{rid}/events").json()
    sse = client.get(f"/api/v1/runs/{rid}/stream").text
    portfolio = client.post("/api/v1/portfolios", json={"title": "Synthetic portfolio"}).json()
    pid = portfolio["id"]
    entry = {
        "instrument_id": "EQ-A",
        "kind": "buy",
        "quantity": "4",
        "price_inr": "905",
        "fees_inr": "10",
        "executed_at": "2026-12-21T09:00:00Z",
    }
    fill = client.post(f"/api/v1/portfolios/{pid}/entries", json=entry, headers={"Idempotency-Key": "entry"}).json()
    summary = client.get(f"/api/v1/portfolios/{pid}/summary").json()
    examples = {
        "synthetic": True,
        "request": body,
        "session": session,
        "run": run,
        "report": report,
        "events": events,
        "portfolio": portfolio,
        "entry": fill,
        "summary": summary,
        "equity_series": client.get("/api/v1/assets/EQ-A/series").json(),
        "nav_series": client.get("/api/v1/assets/MF-A/series").json(),
        "evidence": client.get("/api/v1/evidence/evidence-EQ-A").json(),
    }
(root / "api-examples.json").write_text(json.dumps(examples, indent=2, sort_keys=True) + "\n", encoding="utf8")
(root / "events.sse").write_text(sse, encoding="utf8")
(root / "dataset.json").write_text(
    FixtureData().snapshot(ResearchRequest.model_validate(all_assets)).model_dump_json(indent=2) + "\n", encoding="utf8"
)
