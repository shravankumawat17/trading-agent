"""Separate persistent durable research worker process.

Usage:
    python -m research_app.runtime.worker [--once] [--poll-interval 0.5] [--lease-seconds 60]

Claims tasks from PostgreSQL using DurableQueue (FOR UPDATE SKIP LOCKED + fencing tokens),
executes DATA snapshot -> QUANT hard_filter/rank/allocate -> CORE supervisor/verifier/publisher,
and processes queued follow-up messages through the configured ModelGateway.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
from decimal import Decimal

from sqlalchemy import select

from research_app.contracts import (
    CandidateDecision,
    Claim,
    DatasetSnapshot,
    Delegation,
    ModelResult,
    ResearchReport,
    ResearchRequest,
    RunStatus,
    Stage,
    TaskStatus,
    WorkerResult,
)
from research_app.db.schema import research_runs, stage_artifacts
from research_app.engine.queue import BudgetDelta, BudgetExceededError, StaleFenceError
from research_app.engine.supervisor import deterministic_fan_in, validate_delegation
from research_app.evidence.verifier import sanitize_report_claims
from research_app.models.gateway import ModelGateway, ModelGatewayError, ModelUsage, gateway_from_environment
from research_app.models.research import analyze_snapshot, research_context, select_research_gateway
from research_app.observability import METRICS, configure_logging, correlation_context, log_event
from research_app.portfolio.calculations.ledger import allocate_capital
from research_app.reports.publisher import publish_report
from research_app.runtime.service import IntegratedService, utc_now
from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates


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
        context_summary = (
            f"Run {run_id} outcome={report.outcome}, "
            f"candidates={[f'{c.instrument_id}:{c.status}({c.reason_code})' for c in report.candidates[:12]]}"
            if report
            else f"Run {run_id}"
        )
        prompt_label = (
            "Authoritative synthetic context" if (report is None or report.synthetic) else "Authoritative context"
        )
        prompt = f"User follow-up: {user_text}\n{prompt_label}: {context_summary}"
        try:
            snap_raw = service.get_stage_artifact(run_id, "snapshot")
            selected = gateway
            if snap_raw and report:
                snapshot = DatasetSnapshot.model_validate(snap_raw)
                context, _ = research_context(snapshot, report.candidates, report.allocation)
                selected = select_research_gateway(gateway, snapshot)
                prompt = (
                    "You are RupeeLens, an evidence-first Indian stock market research assistant. "
                    "Answer concisely using the real INR market data and evidence IDs below. State uncertainty honestly.\n"
                    f"Question: {user_text}\nEvidence: {context}"
                )
            model_res, usage = selected.generate(prompt)
            reply_text = f"{model_res.summary.strip()}\n\n— {usage.provider}/{usage.model} ({usage.tokens} tokens)"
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
    worker_logger = configure_logging()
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

        task_t0 = time.perf_counter()
        with correlation_context(run_id=run_id, task_id=lease.task_id, attempt_no=lease.attempt_no):
            try:
                if lease.task_type == "snapshot":
                    service.queue.advance_stage(run_id=run_id, stage=Stage.SNAPSHOT, now=utc_now())
                    from research_app.runtime.market_data import worker_snapshot_with_meta

                    effective_cutoff = service.queue.get_or_lock_effective_cutoff(
                        lease, requested_as_of=request.as_of, now=utc_now()
                    )
                    heartbeat_stop = threading.Event()

                    def maintain_snapshot_lease(stop=heartbeat_stop, claimed=lease):
                        while not stop.wait(max(1, lease_seconds / 3)):
                            if not service.queue.heartbeat(claimed, utc_now(), extend_seconds=lease_seconds):
                                return

                    heartbeat_thread = threading.Thread(target=maintain_snapshot_lease, daemon=True)
                    heartbeat_thread.start()
                    try:
                        snapshot, snap_meta = worker_snapshot_with_meta(
                            request,
                            service.fixture_data,
                            effective_cutoff=effective_cutoff,
                            before_request=lambda claimed=lease: service.queue.reserve_provider_call(
                                claimed, now=utc_now()
                            ),
                        )
                    finally:
                        heartbeat_stop.set()
                        heartbeat_thread.join()
                    service.commit_stage_result(
                        lease,
                        now=utc_now(),
                        artifact_key="snapshot",
                        artifact_payload=snapshot.model_dump(mode="json"),
                        result_artifact_id=snapshot.snapshot_id,
                        observations=snapshot.observations,
                        actual_usage=None,
                        snapshot_cutoff=snapshot.as_of,
                        extra_artifacts={"snapshot_meta": snap_meta},
                    )
                    processed += 1

                elif lease.task_type == "screen":
                    service.queue.advance_stage(run_id=run_id, stage=Stage.HARD_FILTER, now=utc_now())
                    snap_raw = service.get_stage_artifact(run_id, "snapshot")
                    if snap_raw is None:
                        raise RuntimeError("Missing persisted snapshot artifact for screen stage")
                    snapshot = DatasetSnapshot.model_validate(snap_raw)
                    filtered = hard_filter(snapshot, request)
                    scores, features, screen_meta = compute_factor_scores(snapshot, filtered, request)
                    decisions = rank_candidates(filtered, scores, features=features)
                    eligible_ranked = [d for d in decisions if d.eligible and d.rank is not None]
                    eligible_any = [d for d in decisions if d.eligible]
                    target_cands = eligible_ranked or eligible_any
                    investigate_ids = [target_cands[0].instrument_id] if target_cands else []
                    service.queue.advance_stage(run_id=run_id, stage=Stage.FEATURE_SCREEN, now=utc_now())
                    service.commit_screen_with_barrier(
                        lease,
                        now=utc_now(),
                        artifact_payload={
                            "items": [d.model_dump(mode="json") for d in decisions],
                            "features": {k: v.model_dump(mode="json") for k, v in features.items()},
                            "meta": screen_meta,
                        },
                        result_artifact_id=f"{run_id}:candidates",
                        investigate_candidate_ids=investigate_ids,
                    )
                    processed += 1

                elif lease.task_type == "investigate":
                    service.queue.advance_stage(run_id=run_id, stage=Stage.DEEP_RESEARCH, now=utc_now())
                    snap_raw = service.get_stage_artifact(run_id, "snapshot")
                    cand_raw = service.get_stage_artifact(run_id, "candidates")
                    if snap_raw is None or cand_raw is None:
                        raise RuntimeError("Missing persisted artifacts for investigate stage")
                    snapshot = DatasetSnapshot.model_validate(snap_raw)
                    target_id = lease.candidate_id
                    if not target_id:
                        raise RuntimeError("Investigate task missing candidate_id")
                    delegation = Delegation(
                        run_id=run_id,
                        task_id=lease.task_id,
                        parent_task_id="stage:screen",
                        role="candidate_evidence_auditor",
                        instrument_ids=[target_id],
                        allowed_tools=["read_snapshot", "quant_metrics"],
                        obligations=["verify_quote_and_history_coverage", "report_missing_inputs"],
                        snapshot_id=snapshot.snapshot_id,
                        as_of=request.as_of,
                        budget=request.budget,
                    )
                    validate_delegation(
                        delegation,
                        parent_allowed_tools=frozenset({"read_snapshot", "quant_metrics"}),
                        depth=0,
                        max_depth=1,
                    )
                    cand_item = next((c for c in cand_raw["items"] if c["instrument_id"] == target_id), None)
                    feat = (cand_raw.get("features") or {}).get(target_id) or {}
                    ev_ids = list(dict.fromkeys((cand_item or {}).get("evidence_ids") or []))
                    obs_for_target = [o for o in snapshot.observations if o.instrument_id == target_id]
                    quote_obs = next((o for o in obs_for_target if o.kind in {"quote", "nav"}), None)
                    claims: list[Claim] = []
                    if quote_obs is not None and quote_obs.value is not None:
                        claims.append(
                            Claim(
                                claim_id=f"investigate-obs-{target_id}",
                                text=(
                                    f"Persisted task {lease.task_id} verified {target_id} {quote_obs.kind} "
                                    f"INR {quote_obs.value} (observed_at={quote_obs.observed_at.isoformat()})."
                                ),
                                kind="observed",
                                evidence_ids=[quote_obs.evidence.evidence_id],
                                instrument_id=target_id,
                                metric=quote_obs.kind,
                                value=quote_obs.value,
                                unit=quote_obs.unit,
                                observed_at=quote_obs.observed_at,
                            )
                        )
                    missing_fields = list(feat.get("missing_fields") or [])
                    worker_res = WorkerResult(
                        task_id=lease.task_id,
                        run_id=run_id,
                        status=TaskStatus.SUCCEEDED,
                        claims=claims,
                        evidence_ids=ev_ids,
                        missing=missing_fields,
                    )
                    service.commit_stage_result(
                        lease,
                        now=utc_now(),
                        artifact_key=f"investigation:{target_id}",
                        artifact_payload={
                            "delegation": delegation.model_dump(mode="json"),
                            "attempt_no": lease.attempt_no,
                            "worker_result": worker_res.model_dump(mode="json"),
                        },
                        result_artifact_id=f"{run_id}:investigation:{target_id}",
                    )
                    processed += 1

                elif lease.task_type == "allocate":
                    service.queue.advance_stage(run_id=run_id, stage=Stage.ALLOCATE, now=utc_now())
                    snap_raw = service.get_stage_artifact(run_id, "snapshot")
                    cand_raw = service.get_stage_artifact(run_id, "candidates")
                    if snap_raw is None or cand_raw is None:
                        raise RuntimeError("Missing persisted artifacts for allocate stage")
                    snapshot = DatasetSnapshot.model_validate(snap_raw)
                    candidates = [CandidateDecision.model_validate(c) for c in cand_raw["items"]]
                    allocation = allocate_capital(candidates, request, synthetic=snapshot.synthetic)
                    model_stop = threading.Event()

                    def maintain_model_lease(stop=model_stop, claimed=lease):
                        while not stop.wait(max(1, lease_seconds / 3)):
                            if not service.queue.heartbeat(claimed, utc_now(), extend_seconds=lease_seconds):
                                return

                    model_heartbeat = threading.Thread(target=maintain_model_lease, daemon=True)
                    model_heartbeat.start()
                    model_unavailable_note: str | None = None
                    try:
                        model_res, usage, model_claim = analyze_snapshot(
                            model_svc,
                            snapshot,
                            candidates,
                            allocation,
                            request,
                        )
                    except ModelGatewayError as exc:
                        model_unavailable_note = (
                            f"Model unavailable ({exc}); deterministic report generated from verified inputs only."
                        )
                        model_res = ModelResult(
                            summary=model_unavailable_note,
                            tool_requests=[],
                            synthetic=snapshot.synthetic,
                        )
                        usage = ModelUsage(calls=0, tokens=0, provider="deterministic-fallback", model="none")
                        fallback_eids = [ev for c in candidates if c.eligible for ev in c.evidence_ids][:5]
                        model_claim = Claim(
                            claim_id="deterministic-fallback-summary",
                            text=f"Deterministic summary from verified inputs (model unavailable): {len([c for c in candidates if c.eligible])} eligible of {len(candidates)} screened.",
                            kind="interpretation",
                            evidence_ids=fallback_eids,
                        )
                    finally:
                        model_stop.set()
                        model_heartbeat.join()
                    allowed_evidence = {obs.evidence.evidence_id for obs in snapshot.observations}
                    tasks_for_run = service.list_tasks(run_id)
                    inv_tasks = [t for t in tasks_for_run if t["task_type"] == "investigate"]
                    failed_inv_tasks = [t for t in inv_tasks if t["status"] == TaskStatus.FAILED.value]
                    pending_inv_tasks = [
                        t
                        for t in inv_tasks
                        if t["status"]
                        in {
                            TaskStatus.PENDING.value,
                            TaskStatus.READY.value,
                            TaskStatus.RUNNING.value,
                            TaskStatus.RETRY_WAIT.value,
                        }
                    ]
                    if pending_inv_tasks:
                        raise RuntimeError("Investigate barrier not satisfied; refusing early allocation")

                    worker_results: list[WorkerResult] = []
                    investigated_ids: list[str] = []
                    for c in candidates:
                        inv_raw = service.get_stage_artifact(run_id, f"investigation:{c.instrument_id}")
                        if inv_raw and "worker_result" in inv_raw:
                            worker_results.append(WorkerResult.model_validate(inv_raw["worker_result"]))
                            investigated_ids.append(c.instrument_id)
                    fan_in = deterministic_fan_in(
                        expected_run_id=run_id,
                        allowed_evidence_ids=allowed_evidence,
                        results=worker_results,
                    )
                    service.queue.advance_stage(run_id=run_id, stage=Stage.VERIFY, now=utc_now())
                    is_golden_fixture = (
                        snapshot.synthetic
                        and request.capital_inr == Decimal("5000.00")
                        and {"EQ-A", "EQ-D"} <= {c.instrument_id for c in candidates if c.eligible}
                    )
                    has_ranked = any(c.rank is not None for c in candidates)
                    has_eligible = any(c.eligible for c in candidates)
                    if is_golden_fixture:
                        outcome = "FIXTURE"
                    elif has_ranked:
                        outcome = "RANKED"
                    elif has_eligible:
                        outcome = "NO_EDGE"
                    else:
                        outcome = "NO_ELIGIBLE"
                    screen_meta = cand_raw.get("meta") or {}
                    snap_meta = service.get_stage_artifact(run_id, "snapshot_meta") or {}
                    counts = dict(screen_meta.get("counts") or {})
                    investigation_tasks_summary = {
                        "scheduled": len(inv_tasks),
                        "completed": sum(1 for t in inv_tasks if t["status"] == TaskStatus.SUCCEEDED.value),
                        "failed": len(failed_inv_tasks),
                        "pending": len(pending_inv_tasks),
                    }
                    history_failures = snap_meta.get("history_failures") or []
                    provider_usage = snap_meta.get("provider_usage") or {}
                    features_raw = cand_raw.get("features") or {}
                    factor_claims: list[Claim] = []
                    for c in candidates:
                        if c.eligible and c.rank is not None and c.instrument_id in features_raw:
                            feat = features_raw[c.instrument_id]
                            vals = feat.get("values") or {}
                            missing = feat.get("missing_fields") or []
                            factor_claims.append(
                                Claim(
                                    claim_id=f"factor-{c.instrument_id}",
                                    text=(
                                        f"{c.instrument_id} rank={c.rank} score={c.score} "
                                        f"(method={feat.get('method_version')}, bars={vals.get('history_bars')}, "
                                        f"momentum={vals.get('momentum_return')}, vol={vals.get('annualized_volatility')}, "
                                        f"drawdown={vals.get('max_drawdown')}, missing={missing})"
                                    ),
                                    kind="calculated",
                                    evidence_ids=c.evidence_ids,
                                    calculation_ids=[f"{feat.get('method_version')}:{c.instrument_id}"],
                                    instrument_id=c.instrument_id,
                                    metric="composite_score",
                                    value=c.score,
                                    unit="score",
                                    method=str(feat.get("method_version") or ""),
                                )
                            )
                    scope_note = (
                        f"Scope: searched={counts.get('searched', len(snapshot.instruments))}, "
                        f"quoted={counts.get('quoted', 0)}, eligible={counts.get('eligible', 0)}, "
                        f"with_any_history={counts.get('with_any_history', 0)}, "
                        f"sufficient_history={counts.get('sufficient_history', 0)}, "
                        f"ranked={counts.get('ranked', 0)}, "
                        f"data_limited={counts.get('data_limited', 0)}, excluded={counts.get('excluded', 0)}, "
                        f"investigations={investigation_tasks_summary}. "
                        f"Method={screen_meta.get('weights_version', 'n/a')} "
                        f"(min_bars={screen_meta.get('min_history_bars', 'n/a')}, coverage={screen_meta.get('coverage_status', 'n/a')}); "
                        f"tie_break={screen_meta.get('tie_break', 'instrument_id')}."
                    )
                    subagent_note = (
                        f"Persisted coverage-audit investigation task ran for {', '.join(investigated_ids)}; remaining candidates were evaluated by deterministic hard-filter and factor screening only."
                        if investigated_ids
                        else (
                            f"Required investigation task failed ({failed_inv_tasks[0].get('last_error')}); published partial report."
                            if failed_inv_tasks
                            else "No persisted investigation task ran (no eligible candidates)."
                        )
                    )
                    unavailable_note = (
                        "Data coverage inventory: price quotes and daily OHLCV history (up to 365d for max 20 stage-1 candidates) are active. "
                        "Unavailable unless explicitly sourced: 5-10y corporate fundamentals (P/E, P/B, ROE), peer/sector classification, and news/catalysts. "
                        "Deterministic factor scores describe historical inputs and do not predict future returns."
                    )
                    history_failure_notes = (
                        [
                            f"History acquisition incomplete for {len(history_failures)} instrument(s): "
                            + ", ".join(f"{hf['instrument_id']}({hf['error_category']})" for hf in history_failures[:6])
                        ]
                        if history_failures
                        else []
                    )
                    insufficient_note = (
                        [
                            f"No eligible candidate met the minimum {screen_meta.get('min_history_bars', 10)}-bar history requirement; ranking used reduced-coverage quote/fee ordering only."
                        ]
                        if screen_meta.get("all_insufficient_history")
                        else []
                    )
                    narrative_note = (
                        model_unavailable_note
                        if model_unavailable_note
                        else f"Research narrative generated by {usage.provider}/{usage.model}; interpretive text is not independently fact-checked."
                    )
                    from research_app.instruments.calendar import MarketCalendar

                    market_status = MarketCalendar().status_at(snapshot.as_of)
                    coverage_payload = {
                        "counts": counts,
                        "investigation_tasks": investigation_tasks_summary,
                        "method": screen_meta.get("weights_version"),
                        "min_history_bars": screen_meta.get("min_history_bars"),
                        "coverage_status": screen_meta.get("coverage_status"),
                        "tie_break": screen_meta.get("tie_break"),
                        "weights": screen_meta.get("weights"),
                        "history_window": snap_meta.get("history_window", "fixture_only"),
                        "effective_cutoff": snapshot.as_of.isoformat(),
                        "requested_as_of": (snapshot.requested_as_of or request.as_of).isoformat(),
                        "market_state": market_status.state,
                        "market_state_reason": market_status.reason,
                        "provider_usage": provider_usage,
                        "history_failures": history_failures,
                        "instrument_coverage": screen_meta.get("instrument_coverage", {}),
                        "source_inventory": {
                            "quotes": "active" if counts.get("quoted", 0) > 0 else "unavailable",
                            "daily_ohlcv_history": f"bounded_max_20_up_to_365d ({counts.get('with_any_history', 0)} with bars)",
                            "fundamentals": "unavailable",
                            "peers": "unavailable",
                            "news_catalysts": "unavailable",
                        },
                    }
                    report = ResearchReport(
                        run_id=run_id,
                        version=1,
                        as_of=snapshot.as_of,
                        requested_as_of=snapshot.requested_as_of or request.as_of,
                        outcome=outcome,
                        candidates=candidates,
                        allocation=allocation,
                        claims=[model_claim, *factor_claims, *fan_in.claims],
                        limitations=[
                            narrative_note,
                            scope_note,
                            subagent_note,
                            unavailable_note,
                            *history_failure_notes,
                            *insufficient_note,
                        ]
                        + (
                            []
                            if snapshot.synthetic
                            else [
                                "Broad discovery uses batched cash-market quotes. Daily history is acquired for at most 20 stage-1 shortlisted instruments. Fund NAV and sector classification require additional sources."
                            ]
                        ),
                        coverage=coverage_payload,
                        synthetic=snapshot.synthetic or model_res.synthetic,
                    )
                    report, verification = sanitize_report_claims(request=request, snapshot=snapshot, report=report)
                    force_partial = bool(failed_inv_tasks) or (outcome == "NO_EDGE" and not snapshot.synthetic)
                    publish_report(
                        service.engine,
                        owner_id=lease.owner_id,
                        run_id=run_id,
                        input_hash=run_row["input_hash"],
                        report=report,
                        verification=verification,
                        now=utc_now(),
                        allow_partial=not verification.passed or force_partial,
                        force_partial=force_partial,
                        queue=service.queue,
                        lease=lease,
                        result_artifact_id=f"{run_id}:report:v1",
                        actual_usage=BudgetDelta(
                            model_calls=usage.calls, model_tokens=usage.tokens, paid_inr=Decimal("0.00")
                        ),
                    )
                    processed += 1
            except (StaleFenceError, BudgetExceededError) as exc:
                # Worker was paused/cancelled/reclaimed or budget-paused mid-flight; respect fence safely.
                METRICS.inc("worker.task.fenced")
                log_event(worker_logger, logging.INFO, "worker.task.fenced", task_type=lease.task_type, reason=str(exc))
                continue
            except ModelGatewayError as exc:
                METRICS.inc("worker.task.failed")
                log_event(
                    worker_logger, logging.WARNING, "worker.task.model_error", task_type=lease.task_type, error=str(exc)
                )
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
                METRICS.inc("worker.task.failed")
                log_event(
                    worker_logger,
                    logging.WARNING,
                    "worker.task.failed",
                    task_type=lease.task_type,
                    retryable=not non_retryable,
                    error=msg,
                )
                service.queue.fail_task(
                    lease,
                    error_code="CONFIG_OR_UNSUPPORTED_ERROR" if non_retryable else "WORKER_TASK_ERROR",
                    error_message=msg,
                    retryable=not non_retryable,
                    now=utc_now(),
                )
            else:
                elapsed_ms = (time.perf_counter() - task_t0) * 1000.0
                METRICS.inc(f"worker.task.{lease.task_type}.ok")
                METRICS.observe_ms(f"worker.task.{lease.task_type}.ms", elapsed_ms)
                log_event(
                    worker_logger,
                    logging.INFO,
                    "worker.task.completed",
                    task_type=lease.task_type,
                    duration_ms=round(elapsed_ms, 2),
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

    worker_logger = configure_logging()
    service = IntegratedService(database_url)
    service.ensure_initialized(seed_golden=False)
    shutdown_event = threading.Event()

    def _request_shutdown(signum: int, _frame: object) -> None:
        log_event(worker_logger, logging.INFO, "worker.shutdown_requested", signal=signum)
        shutdown_event.set()

    for sig in (signal.SIGINT, getattr(signal, "SIGTERM", None)):
        if sig is not None:
            try:
                signal.signal(sig, _request_shutdown)
            except ValueError:
                pass

    log_event(
        worker_logger,
        logging.INFO,
        "worker.started",
        provider=os.getenv("MODEL_PROVIDER", "fake"),
        once=args.once,
    )
    try:
        while not shutdown_event.is_set():
            count = run_worker_tick(service, lease_seconds=args.lease_seconds, step_delay=args.step_delay)
            if args.once or shutdown_event.is_set():
                return 0
            if count == 0:
                shutdown_event.wait(args.poll_interval)
        return 0
    except KeyboardInterrupt:
        log_event(worker_logger, logging.INFO, "worker.stopped")
        return 0
    finally:
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())
