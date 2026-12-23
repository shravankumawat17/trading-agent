"""CORE-01, CORE-02, CORE-03, CORE-04(cycles), CORE-07, CORE-08, CORE-09 PostgreSQL acceptance tests."""

from __future__ import annotations

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config

from research_app.contracts import (
    AssetType,
    Claim,
    PortfolioEntry,
    ResearchReport,
    ResearchRequest,
    RunStatus,
)
from research_app.db.repository import FoundationRepository
from research_app.engine.queue import (
    BudgetDelta,
    BudgetExceededError,
    CycleDependencyError,
    DurableQueue,
    StaleFenceError,
)
from research_app.engine.runner import execute_synthetic_run
from research_app.evidence.verifier import verify_report_draft
from research_app.fixtures import FixtureData
from research_app.portfolio.repository import IdempotencyConflictError, PortfolioRepository
from research_app.reports.publisher import PublicationRejectedError, publish_report


def _pg_url() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for live PostgreSQL acceptance tests")
    return url


def _ensure_migrated(url: str) -> None:
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")


def _setup_run(url: str, *, budget: dict | None = None, capital: str = "5000.00") -> tuple[str, str, str, datetime]:
    now = datetime(2026, 12, 21, 10, tzinfo=UTC)
    owner, sid, rid = (str(uuid4()) for _ in range(3))
    repo = FoundationRepository(url)
    repo.ensure_owner(owner, now)
    repo.create_session(owner_id=owner, session_id=sid, title="CORE test", now=now)
    req = {
        "capital_inr": capital,
        "asset_types": ["equity"],
        "horizon": {"unit": "calendar_day", "value": 30},
        "as_of": now.isoformat(),
        "budget": budget
        or {"paid_inr": "0.00", "max_model_calls": 10, "max_model_tokens": 5000, "max_provider_calls": 50},
    }
    repo.create_run(
        owner_id=owner,
        session_id=sid,
        run_id=rid,
        request=req,
        input_hash=hashlib.sha256(rid.encode()).hexdigest(),
        cutoff=now,
        now=now,
    )
    repo.close()
    return owner, sid, rid, now


def test_core_01_02_concurrent_claims_reclaim_and_stale_fence():
    url = _pg_url()
    _ensure_migrated(url)
    owner, _, rid, now = _setup_run(url)
    q = DurableQueue(url)
    try:
        tid = q.enqueue_task(
            owner_id=owner, run_id=rid, task_type="snapshot", idempotency_key="only-one", now=now, attempt_limit=2
        )
        # Idempotent re-enqueue returns same task_id
        assert (
            q.enqueue_task(owner_id=owner, run_id=rid, task_type="snapshot", idempotency_key="only-one", now=now) == tid
        )

        # Two workers race to claim the same task
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(q.claim_next_task, run_id=rid, now=now, lease_seconds=5)
            f2 = pool.submit(q.claim_next_task, run_id=rid, now=now, lease_seconds=5)
            leases = [f1.result(), f2.result()]
        claimed = [x for x in leases if x is not None]
        assert len(claimed) == 1
        stale_lease = claimed[0]

        # Simulate worker crash & lease expiry -> reclaim
        reclaimed = q.reclaim_expired_leases(rid, now + timedelta(seconds=10))
        assert reclaimed == [tid]

        # Second worker claims recovered task
        new_lease = q.claim_next_task(run_id=rid, now=now + timedelta(seconds=10), lease_seconds=60)
        assert new_lease is not None and new_lease.attempt_no == 2 and new_lease.lease_token != stale_lease.lease_token

        # Late stale worker CANNOT commit
        with pytest.raises(StaleFenceError):
            q.complete_task(stale_lease, now=now + timedelta(seconds=15))

        # Active worker succeeds
        q.complete_task(new_lease, now=now + timedelta(seconds=15))
        assert q.claim_next_task(run_id=rid, now=now + timedelta(seconds=20)) is None
    finally:
        q.close()


def test_core_03_budget_pause_and_cancel_fencing():
    url = _pg_url()
    _ensure_migrated(url)
    owner, _, rid, now = _setup_run(
        url, budget={"paid_inr": "0.00", "max_model_calls": 1, "max_model_tokens": 500, "max_provider_calls": 10}
    )
    q = DurableQueue(url)
    try:
        # Zero paid INR strictly enforced
        with pytest.raises(BudgetExceededError):
            q.reserve_budget(
                owner_id=owner, run_id=rid, task_id=None, delta=BudgetDelta(paid_inr=Decimal("1.00")), now=now
            )

        # Two concurrent reservations cannot both succeed when limit is 1
        def try_res() -> bool:
            try:
                q.reserve_budget(owner_id=owner, run_id=rid, task_id=None, delta=BudgetDelta(model_calls=1), now=now)
                return True
            except BudgetExceededError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: try_res(), range(2)))
        assert outcomes.count(True) == 1 and outcomes.count(False) == 1

        # Pause & resume
        paused = q.request_pause(owner_id=owner, run_id=rid, expected_version=1, now=now)
        assert paused["status"] == RunStatus.PAUSED.value
        with pytest.raises(StaleFenceError):
            q.enqueue_task(owner_id=owner, run_id=rid, task_type="x", idempotency_key="after-pause", now=now)
        resumed = q.resume_run(owner_id=owner, run_id=rid, expected_version=paused["version"], now=now)
        assert resumed["status"] == RunStatus.QUEUED.value

        # Cancel prevents new admissions
        cancelled = q.request_cancel(owner_id=owner, run_id=rid, expected_version=resumed["version"], now=now)
        assert cancelled["status"] == RunStatus.CANCELLED.value
        with pytest.raises(StaleFenceError):
            q.enqueue_task(owner_id=owner, run_id=rid, task_type="x", idempotency_key="after-cancel", now=now)
    finally:
        q.close()


def test_core_04_cycle_rejection():
    url = _pg_url()
    _ensure_migrated(url)
    owner, _, rid, now = _setup_run(url)
    q = DurableQueue(url)
    try:
        t1 = q.enqueue_task(owner_id=owner, run_id=rid, task_type="a", idempotency_key="k1", now=now)
        with pytest.raises(CycleDependencyError):
            q.enqueue_task(
                owner_id=owner,
                run_id=rid,
                task_type="self",
                idempotency_key="k-self",
                task_id=t1 + "-x",
                predecessor_ids=[t1 + "-x"],
                now=now,
            )
        # Task t1 exists; cross-run dependency must fail
        other_owner, _, other_rid, _ = _setup_run(url)
        with pytest.raises(ValueError):
            q.enqueue_task(
                owner_id=other_owner,
                run_id=other_rid,
                task_type="bad",
                idempotency_key="k-cross",
                predecessor_ids=[t1],
                now=now,
            )
    finally:
        q.close()


def test_core_07_no_eligible_and_idempotent_publication():
    url = _pg_url()
    _ensure_migrated(url)
    owner, _, rid, now = _setup_run(url, capital="100.00")
    q = DurableQueue(url)
    try:
        req = ResearchRequest(
            capital_inr=Decimal("100.00"),
            asset_types=[AssetType.EQUITY],
            horizon={"unit": "calendar_day", "value": 30},
            as_of=now,
        )
        snap = FixtureData().snapshot(req)
        empty_report = ResearchReport(
            run_id=rid,
            version=1,
            as_of=now,
            outcome="NO_ELIGIBLE",
            candidates=[],
            limitations=["All candidates exceed INR 100 budget"],
            synthetic=True,
        )
        ver = verify_report_draft(request=req, snapshot=snap, report=empty_report)
        assert ver.passed is True
        digest1, created1 = publish_report(
            q.engine, owner_id=owner, run_id=rid, input_hash="h" * 64, report=empty_report, verification=ver, now=now
        )
        digest2, created2 = publish_report(
            q.engine, owner_id=owner, run_id=rid, input_hash="h" * 64, report=empty_report, verification=ver, now=now
        )
        assert created1 is True and created2 is False and digest1 == digest2

        # Failed verification refuses COMPLETE publication
        bad_report = empty_report.model_copy(
            update={
                "version": 2,
                "claims": [Claim(claim_id="x", text="unverified", kind="observed", evidence_ids=["fake"])],
            }
        )
        bad_ver = verify_report_draft(request=req, snapshot=snap, report=bad_report)
        assert bad_ver.passed is False
        with pytest.raises(PublicationRejectedError):
            publish_report(
                q.engine,
                owner_id=owner,
                run_id=rid,
                input_hash="h" * 64,
                report=bad_report,
                verification=bad_ver,
                now=now,
            )
    finally:
        q.close()


def test_core_08_09_end_to_end_fixture_and_portfolio_ledger():
    url = _pg_url()
    _ensure_migrated(url)
    owner, _, rid, now = _setup_run(url, capital="5000.00")
    q = DurableQueue(url)
    pf = PortfolioRepository(url)
    try:
        req = ResearchRequest(
            capital_inr=Decimal("5000.00"),
            asset_types=[AssetType.EQUITY],
            horizon={"unit": "calendar_day", "value": 30},
            as_of=now,
        )
        report, ver, digest = execute_synthetic_run(q, owner_id=owner, run_id=rid, request=req, now=now)
        assert ver.passed is True and len(digest) == 64
        assert len(report.candidates) == 5
        assert report.allocation is not None and report.allocation.cash_left_inr == Decimal("180.00")

        # Portfolio ledger owner isolation & idempotency
        p = pf.create_portfolio(owner_id=owner, title="Golden Ledger", now=now)
        entry = PortfolioEntry(
            instrument_id="EQ-A",
            kind="buy",
            quantity=Decimal(4),
            price_inr=Decimal(905),
            fees_inr=Decimal(10),
            executed_at=now - timedelta(hours=1),
        )
        r1 = pf.add_entry(owner_id=owner, portfolio_id=p.id, entry=entry, idempotency_key="buy-1", now=now)
        r2 = pf.add_entry(owner_id=owner, portfolio_id=p.id, entry=entry, idempotency_key="buy-1", now=now)
        assert r1.id == r2.id
        with pytest.raises(IdempotencyConflictError):
            pf.add_entry(
                owner_id=owner,
                portfolio_id=p.id,
                entry=entry.model_copy(update={"fees_inr": Decimal(20)}),
                idempotency_key="buy-1",
                now=now,
            )

        # Other owner cannot access
        other_owner = str(uuid4())
        repo = FoundationRepository(url)
        repo.ensure_owner(other_owner, now)
        repo.close()
        with pytest.raises(KeyError):
            pf.timeline(owner_id=other_owner, portfolio_id=p.id)

        val = pf.golden_summary(owner_id=owner, portfolio_id=p.id, as_of=now)
        assert val is not None
        assert val.market_value_inr == Decimal("3700.00")
        assert val.cost_basis_inr == Decimal("3630.00")
        assert val.unrealized_pnl_inr == Decimal("70.00")
    finally:
        pf.close()
        q.close()
