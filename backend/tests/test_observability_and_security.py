from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import CandidateDecision, Horizon, ResearchRequest, Stage
from research_app.observability import JsonLogFormatter, correlation_context, redact_text, redact_value
from research_app.portfolio.calculations.ledger import allocate_capital


def test_redact_text_and_mapping_scrubs_secrets() -> None:
    raw = "Authorization: Bearer secret-jwt-123 api_key=nvapi-abc123 postgresql+psycopg://user:superpass@localhost:5432/db"
    redacted = redact_text(raw)
    assert "secret-jwt-123" not in redacted
    assert "nvapi-abc123" not in redacted
    assert "superpass" not in redacted
    assert "[REDACTED]" in redacted

    mapped = redact_value({"token": "xyz", "nested": {"password": "pw", "safe": "ok"}})
    assert mapped == {"token": "[REDACTED]", "nested": {"password": "[REDACTED]", "safe": "ok"}}


def test_json_log_formatter_includes_correlation_ids() -> None:
    formatter = JsonLogFormatter()
    with correlation_context(request_id="req-123", run_id="run-456", task_id="task-789", attempt_no=2):
        record = logging.LogRecord("research_app", logging.INFO, __file__, 1, "Bearer topsecret", (), None)
        parsed = json.loads(formatter.format(record))
    assert parsed["request_id"] == "req-123"
    assert parsed["run_id"] == "run-456"
    assert parsed["task_id"] == "task-789"
    assert parsed["attempt_no"] == 2
    assert "topsecret" not in parsed["msg"]


def test_api_request_id_readiness_and_cors() -> None:
    app = create_app(database_url="", seed_golden=True)
    client = TestClient(app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.headers.get("X-Request-ID")

    r_ready = client.get("/ready", headers={"X-Request-ID": "trace-abc"})
    assert r_ready.status_code == 200
    assert r_ready.headers.get("X-Request-ID") == "trace-abc"
    body = r_ready.json()
    assert body["status"] == "ready"
    assert body["cache"]["backend"] == "in_process_ttl"

    r_cors = client.options(
        "/api/v1/sessions",
        headers={
            "Origin": "http://127.0.0.1:3001",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r_cors.status_code == 200
    assert r_cors.headers.get("access-control-allow-origin") == "http://127.0.0.1:3001"


def test_allocate_capital_respects_synthetic_flag() -> None:
    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        horizon=Horizon(value=30, unit="calendar_day"),
        asset_types=["equity"],
        as_of=datetime(2026, 12, 21, 10, 0, tzinfo=UTC),
    )
    cand = CandidateDecision(
        instrument_id="eq:NSE:INE002A01018",
        stage=Stage.ALLOCATE,
        eligible=True,
        reason_code="RANKED",
        status="shortlisted",
        rank=1,
        score=Decimal("0.50"),
        price_inr=Decimal("1200.00"),
    )
    live_alloc = allocate_capital([cand], req, synthetic=False)
    assert live_alloc.synthetic is False
    assert live_alloc.positions[0].quantity == Decimal(4)
