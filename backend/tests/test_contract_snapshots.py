import json
from pathlib import Path

from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import DatasetSnapshot, ResearchReport, Run, RunEvent

ROOT = Path(__file__).resolve().parents[2]


def test_openapi_snapshot_matches_application():
    snapshot = json.loads((ROOT / "contracts" / "openapi.json").read_text(encoding="utf8"))
    assert snapshot == create_app().openapi()
    assert "/api/v1/runs/{run_id}/stream" in snapshot["paths"]


def test_committed_fixture_models_and_event_cursor():
    snapshot = DatasetSnapshot.model_validate_json((ROOT / "fixtures" / "dataset.json").read_text(encoding="utf8"))
    assert snapshot.synthetic
    samples = json.loads((ROOT / "fixtures" / "api-examples.json").read_text(encoding="utf8"))
    run = Run.model_validate(samples["run"])
    report = ResearchReport.model_validate(samples["report"])
    events = [RunEvent.model_validate(item) for item in samples["events"]["items"]]
    assert run.id == report.run_id
    assert all(event.run_id == run.id for event in events)
    assert [event.seq for event in events] == list(range(1, len(events) + 1))
    with TestClient(create_app()) as client:
        assert client.get("/health").json()["mode"] == "synthetic_fixture"
