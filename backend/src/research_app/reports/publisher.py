"""Atomic, idempotent immutable report publisher backed by PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Engine, insert, select, update

from research_app.contracts import ResearchReport, RunStatus, Stage
from research_app.db.schema import claims_table, report_versions, research_runs, run_events
from research_app.engine.queue import BudgetDelta, StaleFenceError, TaskLease
from research_app.evidence.verifier import VerificationResult

if TYPE_CHECKING:
    from research_app.engine.queue import DurableQueue


class PublicationRejectedError(RuntimeError):
    """Raised when attempting to publish a COMPLETE report without passing verification."""


def publish_report(
    engine: Engine,
    *,
    owner_id: str,
    run_id: str,
    input_hash: str,
    report: ResearchReport,
    verification: VerificationResult,
    now: datetime,
    allow_partial: bool = False,
    queue: DurableQueue | None = None,
    lease: TaskLease | None = None,
    result_artifact_id: str | None = None,
    actual_usage: BudgetDelta | None = None,
    force_partial: bool = False,
) -> tuple[str, bool]:
    """Atomically verify-gate, complete final task (if leased), and persist an immutable report version.

    Returns `(report_digest, created)`. Replaying an identical version is idempotent
    and returns `(existing_digest, False)`.
    """
    if (not verification.passed or force_partial) and not allow_partial:
        codes = ", ".join(f.code for f in verification.findings)
        raise PublicationRejectedError(f"Verification failed; refusing COMPLETE publication ({codes})")

    target_status = RunStatus.COMPLETE if (verification.passed and not force_partial) else RunStatus.PARTIAL

    with engine.begin() as conn:
        run_row = (
            conn.execute(
                select(research_runs)
                .where(research_runs.c.id == run_id, research_runs.c.owner_id == owner_id)
                .with_for_update()
            )
            .mappings()
            .one_or_none()
        )
        if run_row is None:
            raise KeyError("Run not found")
        if RunStatus(run_row["status"]) in (RunStatus.CANCELLING, RunStatus.CANCELLED):
            raise StaleFenceError(f"Run {run_id} is {run_row['status']}; refusing report publication")

        if lease is not None:
            if queue is None:
                raise ValueError("queue is required when completing a leased task during publication")
            queue.complete_task_in_tx(
                conn,
                lease,
                now=now,
                result_artifact_id=result_artifact_id,
                actual_usage=actual_usage,
            )

        existing = conn.execute(
            select(report_versions.c.report_digest).where(
                report_versions.c.run_id == run_id,
                report_versions.c.version == report.version,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return str(existing), False

        payload: dict[str, Any] = report.model_dump(mode="json")
        conn.execute(
            insert(report_versions).values(
                run_id=run_id,
                version=report.version,
                owner_id=owner_id,
                outcome=report.outcome,
                status=target_status.value,
                input_hash=input_hash,
                report_digest=verification.report_digest,
                verifier_version=verification.verifier_version,
                report_json=payload,
                published_at=now,
                synthetic=report.synthetic,
            )
        )
        for claim in report.claims:
            per_claim_status = (
                claim.verification_status
                or verification.claim_statuses.get(claim.claim_id)
                or ("verified" if (verification.passed and claim.kind in ("observed", "calculated")) else "unverified")
            )
            conn.execute(
                insert(claims_table).values(
                    id=f"{run_id}:v{report.version}:{claim.claim_id}",
                    owner_id=owner_id,
                    run_id=run_id,
                    report_version=report.version,
                    claim_kind=claim.kind,
                    text=claim.text,
                    evidence_ids=claim.evidence_ids,
                    calculation_ids=claim.calculation_ids,
                    verification_status=per_claim_status,
                )
            )
        seq = conn.execute(
            update(research_runs)
            .where(research_runs.c.id == run_id)
            .values(
                status=target_status.value,
                phase=Stage.PUBLISH.value,
                version=research_runs.c.version + 1,
                event_seq=research_runs.c.event_seq + 1,
                updated_at=now,
            )
            .returning(research_runs.c.event_seq)
        ).scalar_one()
        conn.execute(
            insert(run_events).values(
                run_id=run_id,
                seq=seq,
                event_type="report.published",
                payload={
                    "version": report.version,
                    "outcome": report.outcome,
                    "status": target_status.value,
                    "digest": verification.report_digest,
                    "synthetic": report.synthetic,
                },
                committed_at=now,
            )
        )
        return verification.report_digest, True
