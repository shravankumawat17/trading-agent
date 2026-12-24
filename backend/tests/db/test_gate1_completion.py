"""Gate 1 PostgreSQL proof: atomic publication/completion, stale lease fencing, cancel race, and replay."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from research_app.api import create_app
from research_app.db.schema import budget_reservations, report_versions, run_tasks, task_attempts
from research_app.engine.queue import BudgetDelta, StaleFenceError
from research_app.models.gateway import FakeModelGateway
from research_app.reports import publisher as publisher_mod
from research_app.runtime.service import IntegratedService
from research_app.runtime.worker import run_worker_tick

DB_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="TEST_DATABASE_URL required for Gate 1 PostgreSQL tests")


def _new_client() -> TestClient:
    assert DB_URL
    return TestClient(create_app(database_url=DB_URL, seed_golden=False))


def _create_queued_run(client: TestClient, key_suffix: str) -> tuple[str, str]:
    s = client.post(
        "/api/v1/sessions",
        headers={"Idempotency-Key": f"g1-s-{key_suffix}"},
        json={"title": f"Gate 1 {key_suffix}"},
    )
    assert s.status_code == 201
    sid = s.json()["id"]
    r = client.post(
        f"/api/v1/sessions/{sid}/runs",
        headers={"Idempotency-Key": f"g1-r-{key_suffix}"},
        json={
            "capital_inr": "5000.00",
            "asset_types": ["equity"],
            "horizon": {"unit": "calendar_day", "value": 30},
            "as_of": "2026-12-21T10:00:00Z",
        },
    )
    assert r.status_code == 202
    return sid, r.json()["id"]


def test_gate1_injected_publication_failure_recovers_atomically(monkeypatch):
    assert DB_URL
    c1 = _new_client()
    _, rid = _create_queued_run(c1, "pub-fail")
    svc = IntegratedService(DB_URL)
    try:
        # Complete snapshot, screen, and investigate so `allocate` is the next task claimed
        for _ in range(10):
            tasks = c1.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
            alloc_task = next(t for t in tasks if t["task_type"] == "allocate")
            inv_tasks = [t for t in tasks if t["task_type"] == "investigate"]
            if alloc_task["status"] == "READY" and all(t["status"] == "SUCCEEDED" for t in inv_tasks):
                break
            run_worker_tick(svc, gateway=FakeModelGateway())
        else:
            raise AssertionError(f"allocate did not become READY after investigate: {tasks}")

        # Inject failure inside publish_report before commit
        from research_app.runtime import worker as worker_mod

        orig_publish = publisher_mod.publish_report

        def failing_publish(*args, **kwargs):
            raise RuntimeError("Injected publication DB failure")

        monkeypatch.setattr(worker_mod, "publish_report", failing_publish)
        # Allocate tick fails -> task must NOT be SUCCEEDED, report must NOT exist
        run_worker_tick(svc, gateway=FakeModelGateway())

        c2 = _new_client()
        run_state = c2.get(f"/api/v1/runs/{rid}").json()
        assert run_state["status"] in ("QUEUED", "RUNNING")
        assert c2.get(f"/api/v1/runs/{rid}/reports/1").status_code == 404
        tasks = c2.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
        alloc_task = next(t for t in tasks if t["task_type"] == "allocate")
        assert alloc_task["status"] == "RETRY_WAIT"

        # Restore publish_report and make retry available immediately (simulate restart after backoff)
        monkeypatch.setattr(worker_mod, "publish_report", orig_publish)
        with svc.engine.begin() as conn:
            conn.execute(
                update(run_tasks)
                .where(run_tasks.c.id == alloc_task["id"])
                .values(available_at=datetime.now(UTC) - timedelta(seconds=1))
            )

        run_worker_tick(svc, gateway=FakeModelGateway())
        c3 = _new_client()
        done = c3.get(f"/api/v1/runs/{rid}").json()
        assert done["status"] == "COMPLETE"
        assert done["stage"] == "PUBLISH"
        rep = c3.get(f"/api/v1/runs/{rid}/reports/1")
        assert rep.status_code == 200
        assert rep.json()["version"] == 1
    finally:
        svc.close()


def test_gate1_stale_lease_cannot_overwrite_artifacts_or_publish():
    assert DB_URL
    c1 = _new_client()
    _, rid = _create_queued_run(c1, "stale-fence")
    svc = IntegratedService(DB_URL)
    try:
        now = datetime.now(UTC)
        stale_snap_lease = svc.queue.claim_next_task(run_id=rid, now=now, lease_seconds=5)
        assert stale_snap_lease is not None and stale_snap_lease.task_type == "snapshot"

        # Expire lease and let second worker reclaim and complete snapshot
        with svc.engine.begin() as conn:
            conn.execute(
                update(run_tasks)
                .where(run_tasks.c.id == stale_snap_lease.task_id)
                .values(lease_until=now - timedelta(seconds=10))
            )
        run_worker_tick(svc, gateway=FakeModelGateway())
        active_snap = svc.get_stage_artifact(rid, "snapshot")
        assert active_snap is not None

        # Stale worker attempts to overwrite snapshot artifact -> MUST fail with StaleFenceError
        with pytest.raises(StaleFenceError):
            svc.commit_stage_result(
                stale_snap_lease,
                now=datetime.now(UTC),
                artifact_key="snapshot",
                artifact_payload={"corrupted": True},
                result_artifact_id="stale-snap",
            )
        assert svc.get_stage_artifact(rid, "snapshot") == active_snap

        # Complete screen + investigate until allocate is READY, then race allocate lease
        for _ in range(10):
            tasks = c1.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
            alloc_task = next(t for t in tasks if t["task_type"] == "allocate")
            inv_tasks = [t for t in tasks if t["task_type"] == "investigate"]
            if alloc_task["status"] == "READY" and all(t["status"] == "SUCCEEDED" for t in inv_tasks):
                break
            run_worker_tick(svc, gateway=FakeModelGateway())
        else:
            raise AssertionError(f"allocate did not become READY: {tasks}")
        now2 = datetime.now(UTC)
        stale_alloc_lease = svc.queue.claim_next_task(run_id=rid, now=now2, lease_seconds=5)
        assert stale_alloc_lease is not None and stale_alloc_lease.task_type == "allocate"
        with svc.engine.begin() as conn:
            conn.execute(
                update(run_tasks)
                .where(run_tasks.c.id == stale_alloc_lease.task_id)
                .values(lease_until=now2 - timedelta(seconds=10))
            )

        # Second worker completes allocate + publishes v1
        run_worker_tick(svc, gateway=FakeModelGateway(summary="Active worker report"))

        # Replay / stale completion on allocate MUST fail and leave 1 report version + 1 published event
        with pytest.raises(StaleFenceError):
            svc.queue.complete_task(
                stale_alloc_lease,
                now=datetime.now(UTC),
                result_artifact_id="stale-rep",
                actual_usage=BudgetDelta(model_calls=1, model_tokens=999),
            )

        c2 = _new_client()
        assert c2.get(f"/api/v1/runs/{rid}").json()["status"] == "COMPLETE"
        rep = c2.get(f"/api/v1/runs/{rid}/reports/1").json()
        assert any("Active worker report" in cl["text"] for cl in rep["claims"])
        evs = c2.get(f"/api/v1/runs/{rid}/events?after=0").json()["items"]
        assert sum(1 for e in evs if e["event_type"] == "report.published") == 1
        with svc.engine.connect() as conn:
            ver_count = conn.execute(select(report_versions).where(report_versions.c.run_id == rid)).all()
            assert len(ver_count) == 1
            attempts = (
                conn.execute(select(task_attempts).where(task_attempts.c.task_id == stale_alloc_lease.task_id))
                .mappings()
                .all()
            )
            assert sum(1 for a in attempts if a["error_code"] is None) == 1
            res_rows = conn.execute(select(budget_reservations).where(budget_reservations.c.run_id == rid)).all()
            assert len(res_rows) == 0
    finally:
        svc.close()


def test_gate1_cancel_race_rejects_late_publication():
    assert DB_URL
    c1 = _new_client()
    _, rid = _create_queued_run(c1, "cancel-race")
    svc = IntegratedService(DB_URL)
    try:
        for _ in range(10):
            tasks = c1.get(f"/api/v1/runs/{rid}/tasks").json()["items"]
            alloc_task = next(t for t in tasks if t["task_type"] == "allocate")
            inv_tasks = [t for t in tasks if t["task_type"] == "investigate"]
            if alloc_task["status"] == "READY" and all(t["status"] == "SUCCEEDED" for t in inv_tasks):
                break
            run_worker_tick(svc, gateway=FakeModelGateway())
        else:
            raise AssertionError(f"allocate did not become READY: {tasks}")

        # Worker claims allocate, then API cancels run before worker publishes
        alloc_lease = svc.queue.claim_next_task(run_id=rid, now=datetime.now(UTC), lease_seconds=60)
        assert alloc_lease is not None and alloc_lease.task_type == "allocate"

        run_before = c1.get(f"/api/v1/runs/{rid}").json()
        cancelled = c1.post(
            f"/api/v1/runs/{rid}/cancel",
            json={"expected_version": run_before["version"]},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"

        # Late worker tries to complete -> rejected by fence, no report published
        with pytest.raises(StaleFenceError):
            svc.queue.complete_task(alloc_lease, now=datetime.now(UTC), result_artifact_id="late-rep")

        c2 = _new_client()
        assert c2.get(f"/api/v1/runs/{rid}").json()["status"] == "CANCELLED"
        assert c2.get(f"/api/v1/runs/{rid}/reports/1").status_code == 404
    finally:
        svc.close()
