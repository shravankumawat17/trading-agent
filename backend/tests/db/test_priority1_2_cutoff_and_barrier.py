"""Priority 1 & 2 PostgreSQL tests: unified effective cutoff & durable investigation barrier."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from research_app.api import create_app
from research_app.contracts import AssetType, DataStatus, InstrumentIdentity, ResearchRequest
from research_app.fixtures import FixtureData
from research_app.models.gateway import FakeModelGateway
from research_app.runtime.market_data import upstox_snapshot
from research_app.runtime.service import IntegratedService
from research_app.runtime.worker import run_worker_tick

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL required")


def _client() -> TestClient:
    assert DB_URL
    return TestClient(create_app(database_url=DB_URL, seed_golden=False))


def test_priority1_live_vs_historical_cutoff_and_future_rejection():
    c = _client()
    sid = c.post("/api/v1/sessions", headers={"Idempotency-Key": "p1-s"}, json={"title": "P1 Cutoff"}).json()["id"]

    # Future as_of rejected at intake (HTTP 422)
    future_req = c.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "p1-fut"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
    )
    assert future_req.status_code == 422

    # Live request: quote arrives 2 seconds AFTER request.as_of -> effective_cutoff advances to >= quote time
    req_time = datetime.now(UTC) - timedelta(seconds=5)
    quote_time = req_time + timedelta(seconds=2)
    req_live = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=req_time,
    )
    fix = FixtureData().snapshot(req_live)
    inst = InstrumentIdentity(instrument_id="EQ-A", name="Alpha", asset_type=AssetType.EQUITY, active=True)
    live_quote = fix.observations[0].model_copy(
        update={"observed_at": quote_time, "available_at": quote_time, "retrieved_at": quote_time}
    )
    adapter = SimpleNamespace(
        instruments=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, instruments=[inst])),
        quotes=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, observations=[live_quote])),
        history=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, observations=[])),
    )
    snap = asyncio.run(upstox_snapshot(req_live, adapter))
    assert snap.as_of >= quote_time
    assert snap.requested_as_of == req_time
    assert len(snap.observations) == 1

    # Historical request: observation with available_at > historical as_of is excluded
    hist_time = datetime(2026, 1, 10, 10, 0, tzinfo=UTC)
    req_hist = req_live.model_copy(update={"as_of": hist_time})
    late_obs = fix.observations[0].model_copy(
        update={
            "observed_at": hist_time - timedelta(days=1),
            "available_at": hist_time + timedelta(days=1),
            "retrieved_at": hist_time + timedelta(days=1),
        }
    )
    adapter_hist = SimpleNamespace(
        instruments=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, instruments=[inst])),
        quotes=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, observations=[late_obs])),
        history=AsyncMock(return_value=SimpleNamespace(status=DataStatus.OK, observations=[])),
    )
    with pytest.raises(ValueError, match="No Upstox observations available"):
        asyncio.run(upstox_snapshot(req_hist, adapter_hist))


def test_priority2_concurrent_worker_cannot_publish_before_investigation_and_partial_on_failure():
    assert DB_URL
    c1 = _client()
    sid = c1.post("/api/v1/sessions", headers={"Idempotency-Key": "p2-s"}, json={"title": "P2 Barrier"}).json()["id"]
    rid = c1.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "p2-r1"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": "2026-12-21T10:00:00Z",
        },
    ).json()["id"]

    svc = IntegratedService(DB_URL)
    try:
        # Complete snapshot and screen
        run_worker_tick(svc, gateway=FakeModelGateway())  # snapshot
        run_worker_tick(svc, gateway=FakeModelGateway())  # screen -> creates investigate + dependency barrier

        # Worker 1 claims investigate and holds it open
        now = datetime.now(UTC)
        inv_lease = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=60)
        assert inv_lease is not None and inv_lease.task_type == "investigate"

        # Worker 2 tries to claim allocate concurrently -> MUST get None while investigate is RUNNING!
        second_lease = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=60)
        assert second_lease is None
        assert c1.get(f"/api/v1/runs/{rid}/reports/1").status_code == 404

        # Fail investigate retryably -> allocate STILL blocked in PENDING
        st = svc.queue.fail_task(
            inv_lease,
            error_code="INV_TEMP",
            error_message="Transient failure",
            retryable=True,
            now=now,
            backoff_seconds=0,
        )
        assert st.value == "RETRY_WAIT"
        lease2 = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=60)
        assert lease2 is not None and lease2.task_type == "investigate"

        # Fail attempt 2 permanently (retryable=False) -> FAILED -> promotes allocate to publish PARTIAL report
        st2 = svc.queue.fail_task(
            lease2,
            error_code="INV_PERM",
            error_message="Permanent investigation failure",
            retryable=False,
            now=now + timedelta(seconds=1),
        )
        assert st2.value == "FAILED"

        # Now allocate runs and MUST publish PARTIAL (not COMPLETE!) with explanation
        run_worker_tick(svc, gateway=FakeModelGateway())
        c2 = _client()
        run_done = c2.get(f"/api/v1/runs/{rid}").json()
        assert run_done["status"] == "PARTIAL"
        rep = c2.get(f"/api/v1/runs/{rid}/reports/1").json()
        assert any("investigation task failed" in lim.lower() for lim in rep["limitations"])
    finally:
        svc.close()


def test_priority2_no_eligible_runs_allocate_without_investigate():
    assert DB_URL
    c1 = _client()
    sid = c1.post("/api/v1/sessions", headers={"Idempotency-Key": "p2-s2"}, json={"title": "P2 NoElig"}).json()["id"]
    rid = c1.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "p2-r2"},
        json={
            "capital_inr": "100.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": "2026-12-21T10:00:00Z",
        },
    ).json()["id"]

    svc = IntegratedService(DB_URL)
    try:
        for _ in range(4):
            run_worker_tick(svc, gateway=FakeModelGateway())
        assert c1.get(f"/api/v1/runs/{rid}").json()["status"] == "COMPLETE"
        rep = c1.get(f"/api/v1/runs/{rid}/reports/1").json()
        assert rep["outcome"] == "NO_ELIGIBLE"
        tasks = c1.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
        assert not any(t["task_type"] == "investigate" for t in tasks)
    finally:
        svc.close()
