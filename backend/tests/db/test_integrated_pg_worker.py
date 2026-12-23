"""Real PostgreSQL end-to-end tests for HTTP persistence, separate worker, recovery, and follow-up."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from research_app.api import create_app
from research_app.db.schema import run_tasks
from research_app.models.gateway import FakeModelGateway, ModelGatewayError
from research_app.runtime.service import GOLDEN_PORTFOLIO_ID, IntegratedService
from research_app.runtime.worker import run_worker_tick

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL required for PostgreSQL integration tests")


def _new_app(seed: bool = False):
    assert DB_URL
    return create_app(database_url=DB_URL, seed_golden=seed)


def test_http_persistence_restart_worker_and_recovery():
    assert DB_URL
    app1 = _new_app(seed=True)
    client1 = TestClient(app1)

    # /health reports real PostgreSQL integrated mode
    h = client1.get("/health").json()
    assert h["mode"] == "integrated_postgres"
    assert h["persistence"] == "postgresql"
    assert h["worker_required"] is True

    # Create session and enqueue run -> MUST return 202 QUEUED (not synchronous COMPLETE!)
    s = client1.post(
        "/api/v1/sessions",
        headers={"Idempotency-Key": "pg-sess-1"},
        json={"title": "Durable PG E2E"},
    )
    assert s.status_code == 201
    sid = s.json()["id"]

    r = client1.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "pg-run-1"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "calendar_day", "value": 30},
            "as_of": "2026-12-21T10:00:00Z",
        },
    )
    assert r.status_code == 202
    rid = r.json()["id"]
    assert r.json()["status"] == "QUEUED"
    assert r.json()["stage"] == "ADMIT"

    # Durable task DAG exists in PostgreSQL
    tasks = client1.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
    assert len(tasks) == 3
    assert {t["task_type"] for t in tasks} == {"snapshot", "screen", "allocate"}

    # Simulate FULL API RESTART with brand-new app instance!
    app2 = _new_app(seed=False)
    client2 = TestClient(app2)
    assert any(item["id"] == sid for item in client2.get("/api/v1/sessions").json()["items"])
    assert client2.get(f"/api/v1/runs/{rid}").json()["status"] == "QUEUED"

    # Crash/recovery simulation: claim snapshot task, force lease expiry, then let worker reclaim & finish!
    svc = IntegratedService(DB_URL)
    now = datetime.now(UTC)
    past = now - timedelta(minutes=5)
    stale_lease = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=30)
    assert stale_lease is not None and stale_lease.task_type == "snapshot"
    # Backdate lease_until to simulate dead worker
    with svc.engine.begin() as conn:
        conn.execute(update(run_tasks).where(run_tasks.c.id == stale_lease.task_id).values(lease_until=past))

    # Run worker ticks until all 3 stages finish (reclaim + snapshot + screen + allocate + publish)
    for _ in range(5):
        run_worker_tick(svc, gateway=FakeModelGateway(summary="Worker synthetic synthesis"))

    finished = client2.get(f"/api/v1/runs/{rid}").json()
    assert finished["status"] == "COMPLETE"
    assert finished["stage"] == "PUBLISH"

    rep = client2.get(f"/api/v1/runs/{rid}/reports/1").json()
    assert rep["allocation"]["cash_left_inr"] == "180.00"
    assert len(rep["candidates"]) == 5

    # Verify ordered monotonic events with no gaps
    evs = client2.get(f"/api/v1/runs/{rid}/events?after=0").json()["items"]
    seqs = [e["seq"] for e in evs]
    assert seqs == list(range(1, len(seqs) + 1))
    assert any(e["event_type"] == "task.reclaimed" for e in evs)
    assert any(e["event_type"] == "report.published" for e in evs)

    # Verify SSE cursor replay skips already-seen events
    sse = client2.get(f"/api/v1/runs/{rid}/stream", headers={"Last-Event-ID": "2"}).text
    assert "id: 1\n" not in sse and "id: 2\n" not in sse and "id: 3\n" in sse

    # Real follow-up message processed by worker (NOT blind echo!)
    m = client2.post(
        f"/api/v1/sessions/{sid}/messages",
        json={"text": "Why was EQ-E excluded?", "parent_run_id": rid},
    )
    assert m.status_code == 201
    run_worker_tick(svc, gateway=FakeModelGateway(summary="Model-grounded follow-up"))
    msgs = client2.get(f"/api/v1/sessions/{sid}/messages").json()["items"]
    assert any(x["role"] == "assistant" and "Model-grounded follow-up" in x["text"] for x in msgs)

    # Blocked model gateway error yields explicit blocked message, never fake echo
    class FailingGateway:
        def generate(self, prompt: str, *, allowed_tools=frozenset()):
            raise ModelGatewayError("Simulated 429 rate limit")

    client2.post(f"/api/v1/sessions/{sid}/messages", json={"text": "Second probe", "parent_run_id": rid})
    run_worker_tick(svc, gateway=FailingGateway())
    msgs2 = client2.get(f"/api/v1/sessions/{sid}/messages").json()["items"]
    assert any(x["role"] == "assistant" and x["status"] == "blocked" for x in msgs2)
    svc.close()


def test_http_pause_resume_cancel_and_portfolio_restart_persistence():
    assert DB_URL
    app1 = _new_app(seed=True)
    c1 = TestClient(app1)

    sid = c1.post("/api/v1/sessions", headers={"Idempotency-Key": "pg-ctrl-s"}, json={"title": "Control Test"}).json()[
        "id"
    ]
    run = c1.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "pg-ctrl-r"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "calendar_day", "value": 30},
            "as_of": "2026-12-21T10:00:00Z",
        },
    ).json()
    rid = run["id"]

    # Pause -> Resume -> Cancel with real optimistic version checks
    paused = c1.post(f"/api/v1/runs/{rid}/pause", json={"expected_version": run["version"]})
    assert paused.status_code == 200 and paused.json()["status"] == "PAUSED"

    # Stale expected_version rejected with HTTP 409
    stale = c1.post(f"/api/v1/runs/{rid}/resume", json={"expected_version": run["version"]})
    assert stale.status_code == 409

    resumed = c1.post(f"/api/v1/runs/{rid}/resume", json={"expected_version": paused.json()["version"]})
    assert resumed.status_code == 200 and resumed.json()["status"] == "QUEUED"

    cancelled = c1.post(f"/api/v1/runs/{rid}/cancel", json={"expected_version": resumed.json()["version"]})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"

    # Portfolio golden valuation (3700 / 3630 / 70) + persistence across fresh app instance
    g_sum = c1.get(f"/api/v1/portfolios/{GOLDEN_PORTFOLIO_ID}/summary").json()
    assert Decimal(g_sum["market_value_inr"]) == Decimal("3700.00")
    assert Decimal(g_sum["cost_basis_inr"]) == Decimal("3630.00")
    assert Decimal(g_sum["unrealized_pnl_inr"]) == Decimal("70.00")

    add = c1.post(
        f"/api/v1/portfolios/{GOLDEN_PORTFOLIO_ID}/entries",
        headers={"Idempotency-Key": "pg-eqd-buy"},
        json={
            "instrument_id": "EQ-D",
            "kind": "buy",
            "quantity": "1",
            "price_inr": "1200",
            "fees_inr": "10",
            "executed_at": "2026-12-21T09:30:00Z",
        },
    )
    assert add.status_code == 201

    # Fresh app instance simulating restart sees BOTH entries and live QUANT valuation!
    c2 = TestClient(_new_app(seed=False))
    tl = c2.get(f"/api/v1/portfolios/{GOLDEN_PORTFOLIO_ID}/timeline").json()
    assert len(tl) == 2
    s2 = c2.get(f"/api/v1/portfolios/{GOLDEN_PORTFOLIO_ID}/summary").json()
    # EQ-A x4 @ mark 925 = 3700 + EQ-D x1 @ mark 1200 = 1200 -> 4900; cost 3630+1210=4840 -> +60
    assert Decimal(s2["market_value_inr"]) == Decimal("4900.00")
    assert Decimal(s2["cost_basis_inr"]) == Decimal("4840.00")
    assert Decimal(s2["unrealized_pnl_inr"]) == Decimal("60.00")
