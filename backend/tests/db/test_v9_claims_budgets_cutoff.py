"""9/10 verification tests: per-claim persistence, pre-request provider budgets, and durable cutoff."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from research_app.api import create_app
from research_app.contracts import AssetType, ModelResult, ResearchRequest
from research_app.db.schema import budget_reservations, claims_table, stage_artifacts
from research_app.engine.queue import BudgetExceededError, StaleFenceError
from research_app.ingestion.artifacts import LocalArtifactStore
from research_app.ingestion.http import ProviderHTTPClient
from research_app.ingestion.pipeline import DataPipeline
from research_app.ingestion.rights import UPSTOX_POLICY
from research_app.ingestion.upstox import UpstoxAdapter
from research_app.models.gateway import ModelUsage
from research_app.runtime.market_data import upstox_snapshot_with_meta
from research_app.runtime.service import IntegratedService
from research_app.runtime.worker import run_worker_tick

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL required")


def _client() -> TestClient:
    assert DB_URL
    return TestClient(create_app(database_url=DB_URL, seed_golden=False))


def test_item1_per_claim_verification_persists_unverified_interpretation_with_fabricated_price():
    assert DB_URL
    c = _client()
    sid = c.post("/api/v1/sessions", headers={"Idempotency-Key": "v9-c-s"}, json={"title": "Per-claim"}).json()["id"]
    rid = c.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "v9-c-r"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": "2026-12-21T10:00:00Z",
        },
    ).json()["id"]

    class FabricatingModelGateway:
        def generate(self, prompt: str, *, allowed_tools=frozenset()):
            return (
                ModelResult(
                    summary="EQ-A quote ₹9999.00 and EQ-A revenue grew 500%.",
                    tool_requests=[],
                    synthetic=True,
                ),
                ModelUsage(calls=1, tokens=64, provider="fake", model="fabricator-test"),
            )

    svc = IntegratedService(DB_URL)
    try:
        for _ in range(5):
            run_worker_tick(svc, gateway=FabricatingModelGateway())

        rep_res = c.get(f"/api/v1/runs/{rid}/reports/1")
        assert rep_res.status_code == 200
        rep = rep_res.json()

        interp_claims = [cl for cl in rep["claims"] if cl["kind"] == "interpretation"]
        assert len(interp_claims) == 1
        assert interp_claims[0]["verification_status"] == "unverified"
        assert any("UNVERIFIED_INTERPRETATION_ASSERTION" in n for n in interp_claims[0]["verification_notes"])

        obs_claims = [cl for cl in rep["claims"] if cl["kind"] == "observed"]
        assert obs_claims and all(cl["verification_status"] == "verified" for cl in obs_claims)

        # Verify persisted claims_table rows match per-claim statuses (not all marked verified!)
        with svc.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(claims_table.c.claim_kind, claims_table.c.verification_status).where(
                        claims_table.c.run_id == rid
                    )
                )
                .mappings()
                .all()
            )
        by_kind = {r["claim_kind"]: r["verification_status"] for r in rows}
        assert by_kind["interpretation"] == "unverified"
        assert by_kind["observed"] == "verified"
    finally:
        svc.close()


def test_item2_pre_request_provider_budget_and_fenced_metadata():
    assert DB_URL
    c = _client()
    sid = c.post("/api/v1/sessions", headers={"Idempotency-Key": "v9-b-s"}, json={"title": "Budget"}).json()["id"]
    # Tight budget: max_provider_calls = 3 (1 instruments + 1 quotes + 1 history; 2nd history must be blocked BEFORE HTTP!)
    rid = c.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "v9-b-r"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": "2026-12-21T10:00:00Z",
            "budget": {
                "paid_inr": "0.00",
                "max_model_calls": 10,
                "max_model_tokens": 10000,
                "max_provider_calls": 3,
                "wall_limit_seconds": 600,
            },
        },
    ).json()["id"]

    svc = IntegratedService(DB_URL)
    try:
        now = datetime.now(UTC)
        lease = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=60)
        assert lease is not None and lease.task_type == "snapshot"

        outbound_attempts = 0

        def handler(req: httpx.Request) -> httpx.Response:
            nonlocal outbound_attempts
            outbound_attempts += 1
            if req.url.path.endswith("complete.json.gz"):
                body = json.dumps(
                    [
                        {
                            "instrument_key": f"NSE_EQ|INE00{i}A01010",
                            "trading_symbol": f"SYM{i}",
                            "name": f"Stock {i}",
                            "isin": f"INE00{i}A01010",
                            "exchange": "NSE",
                            "segment": "NSE_EQ",
                            "instrument_type": "EQ",
                            "lot_size": 1,
                        }
                        for i in (1, 2)
                    ]
                ).encode()
                return httpx.Response(200, content=gzip.compress(body))
            if req.url.path.endswith("/market-quote/quotes"):
                return httpx.Response(
                    200,
                    json={
                        "status": "success",
                        "data": {
                            "NSE_EQ:SYM1": {
                                "instrument_token": "NSE_EQ|INE001A01010",
                                "last_price": 500.0,
                                "timestamp": now.isoformat(),
                            },
                            "NSE_EQ:SYM2": {
                                "instrument_token": "NSE_EQ|INE002A01010",
                                "last_price": 600.0,
                                "timestamp": now.isoformat(),
                            },
                        },
                    },
                )
            return httpx.Response(200, json={"status": "success", "data": {"candles": []}})

        async def run_budgeted():
            client = ProviderHTTPClient(
                policy=UPSTOX_POLICY,
                transport=httpx.MockTransport(handler),
                token_provider=lambda: "tok",
                max_attempts=1,
                before_request=lambda: svc.queue.reserve_provider_call(lease, now=now),
            )
            adapter = UpstoxAdapter(
                client, pipeline=DataPipeline(LocalArtifactStore(os.path.join(".local", "test-art")))
            )
            try:
                req = ResearchRequest(
                    capital_inr=Decimal("5000.00"),
                    asset_types=[AssetType.EQUITY],
                    horizon={"unit": "month", "value": 1},
                    as_of=now,
                )
                with pytest.raises(BudgetExceededError):
                    await upstox_snapshot_with_meta(req, adapter, effective_cutoff=now)
            finally:
                await adapter.aclose()

        asyncio.run(run_budgeted())
        # Strictly capped at max_provider_calls=3 BEFORE the 4th outbound HTTP attempt!
        assert outbound_attempts == 3
        assert c.get(f"/api/v1/runs/{rid}").json()["status"] == "BUDGET_PAUSED"

        with svc.engine.connect() as conn:
            committed = conn.execute(
                select(func.coalesce(func.sum(budget_reservations.c.provider_calls), 0)).where(
                    budget_reservations.c.run_id == rid,
                    budget_reservations.c.status == "COMMITTED",
                )
            ).scalar_one()
            assert int(committed) == 3

        # Stale lease cannot overwrite snapshot_meta
        with pytest.raises(StaleFenceError):
            svc.commit_stage_result(
                lease,
                now=now,
                artifact_key="snapshot",
                artifact_payload={"stale": True},
                result_artifact_id="stale",
                extra_artifacts={"snapshot_meta": {"stale": True}},
            )
        assert svc.get_stage_artifact(rid, "snapshot_meta") is None
    finally:
        svc.close()


def test_item5_durable_effective_cutoff_reused_across_delayed_retry():
    assert DB_URL
    c = _client()
    sid = c.post("/api/v1/sessions", headers={"Idempotency-Key": "v9-cut-s"}, json={"title": "Cutoff"}).json()["id"]
    submit_time = datetime.now(UTC) - timedelta(seconds=10)
    rid = c.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": "v9-cut-r"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "month", "value": 1},
            "as_of": submit_time.isoformat(),
        },
    ).json()["id"]

    svc = IntegratedService(DB_URL)
    try:
        t0 = datetime.now(UTC) + timedelta(seconds=1)
        lease1 = svc.queue.claim_next_task(run_id=rid, now=t0, lease_seconds=5)
        assert lease1 is not None
        locked_cutoff = svc.queue.get_or_lock_effective_cutoff(lease1, requested_as_of=submit_time, now=t0)
        assert locked_cutoff == t0

        # Simulate worker crash & retry 10 minutes later (past the 5-minute recent-request window)
        t_late = t0 + timedelta(minutes=10)
        svc.queue.reclaim_expired_leases(rid, t_late)
        lease2 = svc.queue.claim_next_task(run_id=rid, now=t_late, lease_seconds=60)
        assert lease2 is not None and lease2.attempt_no == 2
        reused_cutoff = svc.queue.get_or_lock_effective_cutoff(lease2, requested_as_of=submit_time, now=t_late)
        assert reused_cutoff == locked_cutoff

        with svc.engine.connect() as conn:
            art = conn.execute(
                select(stage_artifacts.c.payload_json).where(
                    stage_artifacts.c.run_id == rid,
                    stage_artifacts.c.artifact_key == "effective_cutoff",
                )
            ).scalar_one()
        assert datetime.fromisoformat(art["effective_cutoff"]) == locked_cutoff
    finally:
        svc.close()
