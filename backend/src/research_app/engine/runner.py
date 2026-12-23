"""End-to-end durable workflow runner integrating C1 queue, C2 gateway/supervisor, and C3 verifier/publisher."""

from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import insert

from research_app.contracts import (
    Claim,
    DatasetSnapshot,
    ResearchReport,
    ResearchRequest,
    Stage,
    TaskStatus,
    WorkerResult,
)
from research_app.db.schema import evidence_records
from research_app.engine.queue import BudgetDelta, DurableQueue
from research_app.engine.supervisor import deterministic_fan_in
from research_app.evidence.verifier import VerificationResult, verify_report_draft
from research_app.fixtures import FixtureClock, FixtureData, FixtureQuant
from research_app.models.gateway import ModelGateway, gateway_from_environment
from research_app.reports.publisher import publish_report


def execute_synthetic_run(
    queue: DurableQueue,
    *,
    owner_id: str,
    run_id: str,
    request: ResearchRequest,
    data: FixtureData | None = None,
    quant: FixtureQuant | None = None,
    gateway: ModelGateway | None = None,
    now: datetime | None = None,
) -> tuple[ResearchReport, VerificationResult, str]:
    """Execute one full durable DAG run on PostgreSQL using synthetic/fake providers."""
    clock_now = now or FixtureClock().now()
    data_svc = data or FixtureData()
    quant_svc = quant or FixtureQuant()
    model_svc = gateway or gateway_from_environment()

    input_hash = hashlib.sha256(request.model_dump_json().encode()).hexdigest()

    # 1. Enqueue ordered DAG stages with real dependencies.
    t_snap = queue.enqueue_task(
        owner_id=owner_id, run_id=run_id, task_type="snapshot", idempotency_key="stage:snapshot", now=clock_now
    )
    t_screen = queue.enqueue_task(
        owner_id=owner_id,
        run_id=run_id,
        task_type="screen",
        idempotency_key="stage:screen",
        predecessor_ids=[t_snap],
        now=clock_now,
    )
    t_alloc = queue.enqueue_task(
        owner_id=owner_id,
        run_id=run_id,
        task_type="allocate",
        idempotency_key="stage:allocate",
        predecessor_ids=[t_screen],
        now=clock_now,
    )

    # 2. SNAPSHOT
    lease = queue.claim_next_task(run_id=run_id, now=clock_now, budget_delta=BudgetDelta(provider_calls=1))
    assert lease is not None
    queue.advance_stage(run_id=run_id, stage=Stage.SNAPSHOT, now=clock_now)
    snapshot: DatasetSnapshot = data_svc.snapshot(request)
    with queue.engine.begin() as conn:
        for obs in snapshot.observations:
            ev = obs.evidence
            conn.execute(
                insert(evidence_records).values(
                    evidence_id=f"{run_id}:{ev.evidence_id}",
                    owner_id=owner_id,
                    run_id=run_id,
                    instrument_id=ev.instrument_id,
                    source_id=ev.source_id,
                    artifact_id=ev.artifact_id,
                    digest=ev.digest,
                    locator=ev.locator,
                    available_at=ev.available_at,
                    retrieved_at=ev.retrieved_at,
                    rights_json=ev.rights.model_dump(mode="json"),
                    synthetic=True,
                )
            )
    queue.complete_task(
        lease,
        now=clock_now,
        result_artifact_id=snapshot.snapshot_id,
        actual_usage=BudgetDelta(provider_calls=1),
    )

    # 3. HARD_FILTER / SCREEN
    lease = queue.claim_next_task(run_id=run_id, now=clock_now)
    assert lease is not None and lease.task_id == t_screen
    queue.advance_stage(run_id=run_id, stage=Stage.HARD_FILTER, now=clock_now)
    candidates = quant_svc.screen(snapshot, request)
    queue.complete_task(lease, now=clock_now)

    # 4. ALLOCATE + MODEL SUMMARY + FAN-IN
    lease = queue.claim_next_task(
        run_id=run_id, now=clock_now, budget_delta=BudgetDelta(model_calls=1, model_tokens=128)
    )
    assert lease is not None and lease.task_id == t_alloc
    queue.advance_stage(run_id=run_id, stage=Stage.ALLOCATE, now=clock_now)
    allocation = quant_svc.allocate(candidates, request)
    model_result, usage = model_svc.generate("fixture synthesis")
    queue.complete_task(
        lease,
        now=clock_now,
        actual_usage=BudgetDelta(model_calls=usage.calls, model_tokens=usage.tokens),
    )

    # Deterministic fan-in across eligible candidate summaries
    allowed_evidence = {obs.evidence.evidence_id for obs in snapshot.observations}
    worker_results = [
        WorkerResult(
            task_id=f"worker:{c.instrument_id}",
            run_id=run_id,
            status=TaskStatus.SUCCEEDED,
            evidence_ids=c.evidence_ids,
            claims=[
                Claim(
                    claim_id=f"claim-{c.instrument_id}",
                    text=f"{c.instrument_id} disposition: {c.reason_code}",
                    kind="observed",
                    evidence_ids=c.evidence_ids,
                )
            ],
        )
        for c in candidates
    ]
    fan_in = deterministic_fan_in(
        expected_run_id=run_id,
        allowed_evidence_ids=allowed_evidence,
        results=worker_results,
    )

    # 5. VERIFY & PUBLISH
    queue.advance_stage(run_id=run_id, stage=Stage.VERIFY, now=clock_now)
    has_eligible = any(c.eligible for c in candidates)
    outcome = "FIXTURE" if has_eligible else "NO_ELIGIBLE"
    report = ResearchReport(
        run_id=run_id,
        version=1,
        as_of=request.as_of,
        outcome=outcome,
        candidates=candidates,
        allocation=allocation,
        claims=list(fan_in.claims),
        limitations=[model_result.summary],
        synthetic=True,
    )
    verification = verify_report_draft(request=request, snapshot=snapshot, report=report)
    digest, _ = publish_report(
        queue.engine,
        owner_id=owner_id,
        run_id=run_id,
        input_hash=input_hash,
        report=report,
        verification=verification,
        now=clock_now,
        allow_partial=not verification.passed,
    )
    return report, verification, digest
