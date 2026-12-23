"""Separate persistent durable research worker process.

Usage:
    python -m research_app.runtime.worker [--once] [--poll-interval 0.5] [--lease-seconds 60]

Claims tasks from PostgreSQL using DurableQueue (FOR UPDATE SKIP LOCKED + fencing tokens),
executes DATA snapshot -> QUANT hard_filter/rank/allocate -> CORE supervisor/verifier/publisher,
and processes queued follow-up messages through the configured ModelGateway.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from decimal import Decimal

from sqlalchemy import select

from research_app.contracts import (
    CandidateDecision,
    Claim,
    DatasetSnapshot,
    ResearchReport,
    ResearchRequest,
    RunStatus,
    Stage,
    TaskStatus,
    WorkerResult,
)
from research_app.db.schema import research_runs, stage_artifacts
from research_app.engine.queue import BudgetDelta, StaleFenceError
from research_app.engine.supervisor import deterministic_fan_in
from research_app.evidence.verifier import verify_report_draft
from research_app.models.gateway import ModelGateway, ModelGatewayError, gateway_from_environment
from research_app.models.research import analyze_snapshot, research_context, select_research_gateway
from research_app.portfolio.calculations.ledger import allocate_capital
from research_app.reports.publisher import publish_report
from research_app.runtime.service import IntegratedService, utc_now
from research_app.screening.engine import hard_filter, rank_candidates


def _process_pending_followups(service: IntegratedService, gateway: ModelGateway) -> int:
    """Process any queued user follow-up messages stored in stage_artifacts."""
    handled = 0
    with service.engine.connect() as conn:
        rows = (
            conn.execute(select(stage_artifacts).where(stage_artifacts.c.artifact_key.like("followup:%")))
            .mappings()
            .all()
        )
    for row in rows:
        payload = dict(row["payload_json"] or {})
        if payload.get("status") != "PENDING":
            continue
        run_id = row["run_id"]
        session_id = payload["session_id"]
        user_text = payload["text"]
        report = service.get_report(run_id, version=1)
        now = utc_now()
        # Refuse to forward live/non-synthetic report context to an unverified hosted model gateway.
        model_provider = os.getenv("MODEL_PROVIDER", "fake")
        if report is not None and not report.synthetic and model_provider != "fake":
            service.append_message(
                session_id=session_id,
                role="assistant",
                text="Follow-up blocked: hosted model processing is disabled for live Upstox market data under current rights policy.",
                child_run_id=run_id,
                report_version=report.version,
                status="blocked",
                synthetic=True,
                now=now,
            )
            payload["status"] = "BLOCKED"
            service.repo.append_event(
                owner_id=service.owner_id,
                run_id=run_id,
                event_type="followup.blocked",
                payload={"message_id": payload["message_id"], "reason": "HOSTED_MODEL_RIGHTS_POLICY"},
                now=now,
            )
            service.put_stage_artifact(run_id, row["artifact_key"], payload, now)
            handled += 1
            continue
        context_summary = (
            f"Run {run_id} outcome={report.outcome}, "
            f"candidates={[f'{c.instrument_id}:{c.status}({c.reason_code})' for c in report.candidates]}"
            if report
            else f"Run {run_id} (report not yet published)"
        )
        prompt_label = (
            "Authoritative synthetic context" if (report is None or report.synthetic) else "Authoritative context"
        )
        prompt = f"User follow-up: {user_text}\n{prompt_label}: {context_summary}"
        try:
            from research_app.models.gateway import LocalModelGateway, NvidiaModelGateway

            snap_raw = service.get_stage_artifact(run_id, "snapshot")
            selected = LocalModelGateway() if isinstance(gateway, NvidiaModelGateway) else gateway
            if snap_raw and report:
                snapshot = DatasetSnapshot.model_validate(snap_raw)
                context, _ = research_context(snapshot, report.candidates, report.allocation)
                selected = select_research_gateway(selected, snapshot)
                prompt = f"Answer only from supplied evidence. Cite evidence IDs and state uncertainty.\nQuestion: {user_text}\nEvidence: {context}"
            model_res, usage = selected.generate(prompt)
            reply_text = (
                f"{model_res.summary} "
                f"(provider={usage.provider}, model={usage.model}, tokens={usage.tokens}). "
                f"Context: {context_summary}."
            )
            ev_ids = [ev for c in (report.candidates if report else []) for ev in c.evidence_ids][:5]
            service.append_message(
                session_id=session_id,
                role="assistant",
                text=reply_text,
                child_run_id=run_id,
                report_version=report.version if report else None,
                evidence_ids=ev_ids,
                status="completed",
                synthetic=model_res.synthetic,
                now=now,
            )
            payload["status"] = "COMPLETED"
            service.repo.append_event(
                owner_id=service.owner_id,
                run_id=run_id,
                event_type="followup.replied",
                payload={"message_id": payload["message_id"], "provider": usage.provider},
                now=now,
            )
        except ModelGatewayError as exc:
            service.append_message(
                session_id=session_id,
                role="assistant",
                text=f"Follow-up blocked: model provider failed safely ({exc}). No fabricated reply emitted.",
                child_run_id=run_id,
                report_version=report.version if report else None,
                status="blocked",
                synthetic=True,
                now=now,
            )
            payload["status"] = "BLOCKED"
            service.repo.append_event(
                owner_id=service.owner_id,
                run_id=run_id,
                event_type="followup.blocked",
                payload={"message_id": payload["message_id"], "reason": "MODEL_GATEWAY_ERROR"},
                now=now,
            )
        service.put_stage_artifact(run_id, row["artifact_key"], payload, now)
        handled += 1
    return handled


def run_worker_tick(
    service: IntegratedService,
    *,
    gateway: ModelGateway | None = None,
    lease_seconds: int = 60,
    step_delay: float = 0.0,
) -> int:
    """Execute up to one reclaim + one task step per active run. Returns count of tasks processed."""
    model_svc = gateway or gateway_from_environment()
    processed = 0

    with service.engine.connect() as conn:
        active_runs = (
            conn.execute(
                select(research_runs).where(
                    research_runs.c.status.in_((RunStatus.QUEUED.value, RunStatus.RUNNING.value))
                )
            )
            .mappings()
            .all()
        )

    for run_row in active_runs:
        run_id = run_row["id"]
        now = utc_now()
        service.queue.reclaim_expired_leases(run_id, now)

        lease = service.queue.claim_next_task(
            run_id=run_id,
            now=now,
            lease_seconds=lease_seconds,
            provider="worker",
            model=os.getenv("MODEL_PROVIDER", "fake"),
        )
        if lease is None:
            continue

        request = ResearchRequest.model_validate(run_row["input_json"])
        if step_delay > 0:
            time.sleep(step_delay)

        try:
            if lease.task_type == "snapshot":
                service.queue.advance_stage(run_id=run_id, stage=Stage.SNAPSHOT, now=utc_now())
                from research_app.runtime.market_data import worker_snapshot

                heartbeat_stop = threading.Event()

                def maintain_snapshot_lease(stop=heartbeat_stop, claimed=lease):
                    while not stop.wait(max(1, lease_seconds / 3)):
                        if not service.queue.heartbeat(claimed, utc_now(), extend_seconds=lease_seconds):
                            return

                heartbeat_thread = threading.Thread(target=maintain_snapshot_lease, daemon=True)
                heartbeat_thread.start()
                try:
                    snapshot = worker_snapshot(request, service.fixture_data)
                finally:
                    heartbeat_stop.set()
                    heartbeat_thread.join()
                service.save_evidence_for_snapshot(run_id, snapshot.observations)
                service.put_stage_artifact(run_id, "snapshot", snapshot.model_dump(mode="json"), utc_now())
                service.queue.complete_task(
                    lease,
                    now=utc_now(),
                    result_artifact_id=snapshot.snapshot_id,
                    actual_usage=BudgetDelta(provider_calls=1),
                )
                processed += 1

            elif lease.task_type == "screen":
                service.queue.advance_stage(run_id=run_id, stage=Stage.HARD_FILTER, now=utc_now())
                snap_raw = service.get_stage_artifact(run_id, "snapshot")
                if snap_raw is None:
                    raise RuntimeError("Missing persisted snapshot artifact for screen stage")
                snapshot = DatasetSnapshot.model_validate(snap_raw)
                decisions = rank_candidates(hard_filter(snapshot, request))
                service.put_stage_artifact(
                    run_id,
                    "candidates",
                    {"items": [d.model_dump(mode="json") for d in decisions]},
                    utc_now(),
                )
                service.queue.advance_stage(run_id=run_id, stage=Stage.FEATURE_SCREEN, now=utc_now())
                service.queue.complete_task(lease, now=utc_now(), result_artifact_id=f"{run_id}:candidates")
                processed += 1

            elif lease.task_type == "allocate":
                service.queue.advance_stage(run_id=run_id, stage=Stage.ALLOCATE, now=utc_now())
                snap_raw = service.get_stage_artifact(run_id, "snapshot")
                cand_raw = service.get_stage_artifact(run_id, "candidates")
                if snap_raw is None or cand_raw is None:
                    raise RuntimeError("Missing persisted artifacts for allocate stage")
                snapshot = DatasetSnapshot.model_validate(snap_raw)
                candidates = [CandidateDecision.model_validate(c) for c in cand_raw["items"]]
                allocation = allocate_capital(candidates, request)
                model_stop = threading.Event()

                def maintain_model_lease(stop=model_stop, claimed=lease):
                    while not stop.wait(max(1, lease_seconds / 3)):
                        if not service.queue.heartbeat(claimed, utc_now(), extend_seconds=lease_seconds):
                            return

                model_heartbeat = threading.Thread(target=maintain_model_lease, daemon=True)
                model_heartbeat.start()
                try:
                    model_res, usage, model_claim = analyze_snapshot(
                        model_svc, snapshot, candidates, allocation, request
                    )
                finally:
                    model_stop.set()
                    model_heartbeat.join()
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
                service.queue.advance_stage(run_id=run_id, stage=Stage.VERIFY, now=utc_now())
                has_eligible = any(c.eligible for c in candidates)
                outcome = ("FIXTURE" if snapshot.synthetic else "RANKED") if has_eligible else "NO_ELIGIBLE"
                report = ResearchReport(
                    run_id=run_id,
                    version=1,
                    as_of=request.as_of,
                    outcome=outcome,
                    candidates=candidates,
                    allocation=allocation,
                    claims=[model_claim, *fan_in.claims],
                    limitations=[
                        f"Research narrative generated by {usage.provider}/{usage.model}; interpretive text is not independently fact-checked."
                    ]
                    + (
                        []
                        if snapshot.synthetic
                        else [
                            "Broad discovery uses batched cash-market quotes. Daily history is acquired for at most 20 affordable instruments in canonical ID order. Ranking currently uses deterministic rules, not validated return forecasts. Fund NAV and sector classification require additional sources."
                        ]
                    ),
                    synthetic=snapshot.synthetic or model_res.synthetic,
                )
                verification = verify_report_draft(request=request, snapshot=snapshot, report=report)
                service.queue.complete_task(
                    lease,
                    now=utc_now(),
                    result_artifact_id=f"{run_id}:report:v1",
                    actual_usage=BudgetDelta(
                        model_calls=usage.calls, model_tokens=usage.tokens, paid_inr=Decimal("0.00")
                    ),
                )
                publish_report(
                    service.engine,
                    owner_id=lease.owner_id,
                    run_id=run_id,
                    input_hash=run_row["input_hash"],
                    report=report,
                    verification=verification,
                    now=utc_now(),
                    allow_partial=not verification.passed,
                )
                processed += 1
        except StaleFenceError:
            # Worker was paused/cancelled/reclaimed mid-flight; respect fence safely.
            continue
        except ModelGatewayError as exc:
            service.queue.fail_task(
                lease,
                error_code="MODEL_GATEWAY_ERROR",
                error_message=str(exc),
                retryable=False,
                now=utc_now(),
            )
        except Exception as exc:  # noqa: BLE001 — isolate worker task failures into durable RETRY_WAIT/FAILED state
            msg = str(exc)
            non_retryable = any(
                marker in msg
                for marker in (
                    "Unsupported DATA_PROVIDER",
                    "UPSTOX_OWNER_CONSENT",
                    "authorization required",
                    "does not support fund NAV",
                    "Sector filtering is not supported",
                    "missing or unsupported",
                )
            )
            service.queue.fail_task(
                lease,
                error_code="CONFIG_OR_UNSUPPORTED_ERROR" if non_retryable else "WORKER_TASK_ERROR",
                error_message=msg,
                retryable=not non_retryable,
                now=utc_now(),
            )

    processed += _process_pending_followups(service, model_svc)
    return processed


def main(argv: list[str] | None = None) -> int:
    from research_app.ingestion.upstox_auth import load_ignored_env_file

    load_ignored_env_file()
    parser = argparse.ArgumentParser(description="RupeeLens durable PostgreSQL research worker")
    parser.add_argument("--once", action="store_true", help="Run one polling tick and exit")
    parser.add_argument("--poll-interval", type=float, default=0.5, help="Seconds between idle polls")
    parser.add_argument("--lease-seconds", type=int, default=60, help="Task lease duration in seconds")
    parser.add_argument("--step-delay", type=float, default=0.0, help="Optional delay per stage (for pause/cancel QA)")
    args = parser.parse_args(argv)

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required to start the durable worker.", file=sys.stderr)
        return 2

    service = IntegratedService(database_url)
    service.ensure_initialized(seed_golden=False)
    print(f"Worker started (provider={os.getenv('MODEL_PROVIDER', 'fake')}, once={args.once})", flush=True)
    try:
        while True:
            count = run_worker_tick(service, lease_seconds=args.lease_seconds, step_delay=args.step_delay)
            if args.once:
                return 0
            if count == 0:
                time.sleep(args.poll_interval)
    except KeyboardInterrupt:
        print("Worker stopped cleanly.", flush=True)
        return 0
    finally:
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())
