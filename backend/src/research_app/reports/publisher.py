"""Atomic, idempotent immutable report publisher backed by PostgreSQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Engine, insert, select, update

from research_app.contracts import ResearchReport, RunStatus, Stage
from research_app.db.schema import claims_table, report_versions, research_runs, run_events
from research_app.evidence.verifier import VerificationResult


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
) -> tuple[str, bool]:
    """Atomically verify-gate and persist an immutable report version.

    Returns `(report_digest, created)`. Replaying an identical version is idempotent
    and returns `(existing_digest, False)`.
    """
    if not verification.passed and not allow_partial:
        codes = ", ".join(f.code for f in verification.findings)
        raise PublicationRejectedError(f"Verification failed; refusing COMPLETE publication ({codes})")

    target_status = RunStatus.COMPLETE if verification.passed else RunStatus.PARTIAL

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
                    verification_status="verified" if verification.passed else "unverified",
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
