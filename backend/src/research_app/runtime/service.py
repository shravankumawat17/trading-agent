"""PostgreSQL-backed integrated application service.

Connects HTTP routes directly to FoundationRepository, DurableQueue, PortfolioRepository,
report_versions, evidence_records, messages, price_marks, and QUANT's FIFO ledger kernel.
Zero in-memory business-state dictionaries are used when DATABASE_URL is configured.
"""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from research_app.contracts import (
    AssetSeries,
    Candle,
    DataStatus,
    EntryResult,
    EvidenceRef,
    NavPoint,
    Portfolio,
    PortfolioEntry,
    PortfolioValuation,
    PriceMark,
    ResearchReport,
    ResearchRequest,
    Run,
    RunEvent,
    RunStatus,
    Session,
    Stage,
)
from research_app.db.repository import FoundationRepository
from research_app.db.schema import (
    evidence_records,
    http_idempotency,
    messages,
    portfolios,
    price_marks,
    report_versions,
    research_runs,
    run_tasks,
    sessions,
    stage_artifacts,
)
from research_app.engine.queue import DurableQueue, RunVersionConflictError
from research_app.evidence.verifier import verify_report_draft
from research_app.fixtures import FIXTURE_INSTRUMENTS, FixtureClock, FixtureData
from research_app.portfolio.calculations.ledger import value_portfolio_ledger
from research_app.portfolio.repository import IdempotencyConflictError, PortfolioRepository
from research_app.reports.publisher import publish_report
from research_app.screening.engine import hard_filter, rank_candidates

DEFAULT_OWNER_ID = "owner-local"
GOLDEN_SESSION_ID = "00000000-0000-0000-0000-000000000001"
GOLDEN_RUN_ID = "00000000-0000-0000-0000-000000000002"
GOLDEN_PORTFOLIO_ID = "00000000-0000-0000-0000-000000000003"
GOLDEN_ENTRY_ID = "00000000-0000-0000-0000-000000000004"

# Canonical golden EQ-A mark (INR 925) produces 3,700 / 3,630 / +70 on 4 units @ 905 + 10 fee.
GOLDEN_MARK_OVERRIDES = {"EQ-A": Decimal("925.00")}


def utc_now() -> datetime:
    return datetime.now(UTC)


def _hash_payload(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class IntegratedService:
    """Single PostgreSQL-backed facade shared by FastAPI HTTP routes and tests."""

    def __init__(self, database_url: str, *, owner_id: str = DEFAULT_OWNER_ID) -> None:
        self.database_url = database_url
        self.owner_id = owner_id
        self.repo = FoundationRepository(database_url)
        self.queue = DurableQueue(database_url)
        self.portfolio_repo = PortfolioRepository(database_url)
        self.engine = self.repo.engine
        self.fixture_data = FixtureData()
        self.fixture_clock = FixtureClock()

    def close(self) -> None:
        self.portfolio_repo.close()
        self.queue.close()
        self.repo.close()

    def ensure_initialized(self, *, seed_golden: bool = False) -> None:
        now = utc_now()
        self.repo.ensure_owner(self.owner_id, now)
        if seed_golden:
            self.seed_golden_data()

    def seed_golden_data(self) -> None:
        """Idempotently seed canonical synthetic golden session, report, portfolio, and marks."""
        as_of = self.fixture_clock.now()
        self.repo.ensure_owner(self.owner_id, as_of)

        with self.engine.begin() as conn:
            conn.execute(
                pg_insert(sessions)
                .values(
                    id=GOLDEN_SESSION_ID,
                    owner_id=self.owner_id,
                    title="INR 5,000 · 30d Indian Equities (Synthetic)",
                    created_at=as_of,
                    last_activity_at=as_of,
                )
                .on_conflict_do_nothing()
            )
            conn.execute(
                pg_insert(portfolios)
                .values(
                    id=GOLDEN_PORTFOLIO_ID,
                    owner_id=self.owner_id,
                    title="Synthetic portfolio",
                    base_currency="INR",
                    created_at=as_of,
                )
                .on_conflict_do_nothing()
            )
            for ident, price, _active, _asset_type in FIXTURE_INSTRUMENTS:
                mark_price = GOLDEN_MARK_OVERRIDES.get(ident, Decimal(price))
                mark_status = DataStatus.STALE if ident == "EQ-E" else DataStatus.OK
                conn.execute(
                    pg_insert(price_marks)
                    .values(
                        id=f"mark-golden-{ident}",
                        instrument_id=ident,
                        price_inr=mark_price,
                        observed_at=as_of,
                        status=mark_status.value,
                        evidence_id=f"evidence-{ident}",
                    )
                    .on_conflict_do_nothing()
                )

        # Seed golden run + published report once if absent
        if self.repo.get_run(self.owner_id, GOLDEN_RUN_ID) is None:
            req = ResearchRequest(
                capital_inr=Decimal("5000.00"),
                horizon={"value": 30, "unit": "calendar_day"},
                asset_types=["equity"],
                as_of=as_of,
                instructions="Canonical G0 INR 5,000 / 30-day synthetic equity baseline.",
            )
            self.repo.create_run(
                owner_id=self.owner_id,
                session_id=GOLDEN_SESSION_ID,
                run_id=GOLDEN_RUN_ID,
                request=req.model_dump(mode="json"),
                input_hash=_hash_payload(req.model_dump_json()),
                cutoff=as_of,
                now=as_of,
            )
            snap = self.fixture_data.snapshot(req)
            self.save_evidence_for_snapshot(GOLDEN_RUN_ID, snap.observations)
            candidates = rank_candidates(hard_filter(snap, req))
            from research_app.portfolio.calculations.ledger import allocate_capital

            allocation = allocate_capital(candidates, req)
            report = ResearchReport(
                run_id=GOLDEN_RUN_ID,
                version=1,
                as_of=as_of,
                outcome="FIXTURE",
                candidates=candidates,
                allocation=allocation,
                limitations=["Synthetic fixture only; no investment prediction."],
                synthetic=True,
            )
            verification = verify_report_draft(request=req, snapshot=snap, report=report)
            publish_report(
                self.engine,
                owner_id=self.owner_id,
                run_id=GOLDEN_RUN_ID,
                input_hash=_hash_payload(req.model_dump_json()),
                report=report,
                verification=verification,
                now=as_of,
                allow_partial=not verification.passed,
            )
            self.append_message(
                session_id=GOLDEN_SESSION_ID,
                role="user",
                text="Evaluate INR 5,000 for 30 calendar days across Indian cash equities with moderate risk.",
                child_run_id=GOLDEN_RUN_ID,
                now=as_of,
            )
            self.append_message(
                session_id=GOLDEN_SESSION_ID,
                role="assistant",
                text=(
                    "Synthetic fixture run complete for INR 5,000.00 over 30 calendar days. "
                    "EQ-A and EQ-D passed hard filters; EQ-B exceeds budget; EQ-C is inactive; "
                    "EQ-E has a stale quote. Canonical allocation: EQ-A x4 + EQ-D x1 = INR 4,820.00 "
                    "incl. fees, residual cash INR 180.00."
                ),
                child_run_id=GOLDEN_RUN_ID,
                report_version=1,
                evidence_ids=["evidence-EQ-A", "evidence-EQ-D", "evidence-EQ-E"],
                synthetic=True,
                now=as_of,
            )

        # Seed golden EQ-A buy entry idempotently
        try:
            self.portfolio_repo.add_entry(
                owner_id=self.owner_id,
                portfolio_id=GOLDEN_PORTFOLIO_ID,
                entry=PortfolioEntry(
                    instrument_id="EQ-A",
                    kind="buy",
                    quantity=Decimal(4),
                    price_inr=Decimal(905),
                    fees_inr=Decimal(10),
                    executed_at=as_of - timedelta(hours=1),
                ),
                idempotency_key="golden-eq-a-buy-1",
                now=as_of,
            )
        except IdempotencyConflictError:
            pass

    def _idempotency_lookup(self, scope: str, key: str, req_hash: str) -> str | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(http_idempotency).where(
                        http_idempotency.c.scope == scope,
                        http_idempotency.c.idempotency_key == key,
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        if row["request_hash"] != req_hash:
            raise IdempotencyConflictError("Idempotency key reused with different input")
        return str(row["resource_id"])

    def _idempotency_save(self, scope: str, key: str, req_hash: str, resource_id: str, now: datetime) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                pg_insert(http_idempotency)
                .values(
                    scope=scope,
                    idempotency_key=key,
                    request_hash=req_hash,
                    resource_id=resource_id,
                    created_at=now,
                )
                .on_conflict_do_nothing()
            )

    def save_evidence_for_snapshot(self, run_id: str, observations: list[Any], *, conn: Any = None) -> None:
        def _write(c: Any) -> None:
            for obs in observations:
                ev = obs.evidence
                c.execute(
                    pg_insert(evidence_records)
                    .values(
                        evidence_id=f"{run_id}:{ev.evidence_id}",
                        owner_id=self.owner_id,
                        run_id=run_id,
                        instrument_id=ev.instrument_id,
                        source_id=ev.source_id,
                        artifact_id=ev.artifact_id,
                        digest=ev.digest,
                        locator=ev.locator,
                        available_at=ev.available_at,
                        retrieved_at=ev.retrieved_at,
                        rights_json=ev.rights.model_dump(mode="json"),
                        synthetic=ev.source_id == "synthetic",
                    )
                    .on_conflict_do_nothing()
                )

        if conn is not None:
            _write(conn)
            return
        with self.engine.begin() as tx_conn:
            _write(tx_conn)

    def put_stage_artifact(
        self, run_id: str, artifact_key: str, payload: dict[str, Any], now: datetime, *, conn: Any = None
    ) -> None:
        def _write(c: Any) -> None:
            c.execute(
                pg_insert(stage_artifacts)
                .values(
                    run_id=run_id,
                    artifact_key=artifact_key,
                    owner_id=self.owner_id,
                    version=1,
                    payload_json=payload,
                    updated_at=now,
                )
                .on_conflict_do_update(
                    index_elements=["run_id", "artifact_key"],
                    set_={"payload_json": payload, "updated_at": now},
                )
            )

        if conn is not None:
            _write(conn)
            return
        with self.engine.begin() as tx_conn:
            _write(tx_conn)

    def commit_screen_with_barrier(
        self,
        lease: Any,
        *,
        now: datetime,
        artifact_payload: dict[str, Any],
        result_artifact_id: str,
        investigate_candidate_ids: list[str],
    ) -> list[str]:
        """Atomically persist screen output, enqueue bounded investigate task(s) BEFORE allocate, and complete screen."""
        from research_app.db.schema import task_dependencies

        inv_task_ids: list[str] = []
        with self.engine.begin() as conn:
            run_row = (
                conn.execute(select(research_runs).where(research_runs.c.id == lease.run_id).with_for_update())
                .mappings()
                .one_or_none()
            )
            if run_row is None:
                raise KeyError("Run not found")

            alloc_id = conn.execute(
                select(run_tasks.c.id).where(
                    run_tasks.c.run_id == lease.run_id,
                    run_tasks.c.task_type == "allocate",
                )
            ).scalar_one_or_none()

            for cand_id in investigate_candidate_ids:
                idem = f"stage:investigate:{cand_id}"
                existing = conn.execute(
                    select(run_tasks.c.id).where(
                        run_tasks.c.run_id == lease.run_id,
                        run_tasks.c.idempotency_key == idem,
                    )
                ).scalar_one_or_none()
                if existing is not None:
                    tid = str(existing)
                else:
                    tid = str(uuid4())
                    digest = _hash_payload(f"{lease.run_id}:{idem}:investigate")
                    conn.execute(
                        insert(run_tasks).values(
                            id=tid,
                            owner_id=lease.owner_id,
                            run_id=lease.run_id,
                            task_type="investigate",
                            candidate_id=cand_id,
                            input_sha256=digest,
                            idempotency_key=idem,
                            status="PENDING",
                            priority=10,
                            attempt_count=0,
                            attempt_limit=3,
                            available_at=now,
                        )
                    )
                    conn.execute(
                        insert(task_dependencies).values(
                            run_id=lease.run_id,
                            task_id=tid,
                            predecessor_id=lease.task_id,
                            condition="succeeded",
                        )
                    )
                    if alloc_id is not None:
                        conn.execute(
                            pg_insert(task_dependencies)
                            .values(
                                run_id=lease.run_id,
                                task_id=str(alloc_id),
                                predecessor_id=tid,
                                condition="succeeded",
                            )
                            .on_conflict_do_nothing()
                        )
                inv_task_ids.append(tid)

            self.queue.complete_task_in_tx(
                conn,
                lease,
                now=now,
                result_artifact_id=result_artifact_id,
            )
            self.put_stage_artifact(lease.run_id, "candidates", artifact_payload, now, conn=conn)
        return inv_task_ids

    def commit_stage_result(
        self,
        lease: Any,
        *,
        now: datetime,
        artifact_key: str,
        artifact_payload: dict[str, Any],
        result_artifact_id: str,
        observations: list[Any] | None = None,
        actual_usage: Any = None,
        snapshot_cutoff: datetime | None = None,
        extra_artifacts: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Atomically enforce lease fence, complete task, and persist evidence/stage artifacts."""
        from sqlalchemy import update

        with self.engine.begin() as conn:
            self.queue.complete_task_in_tx(
                conn,
                lease,
                now=now,
                result_artifact_id=result_artifact_id,
                actual_usage=actual_usage,
            )
            if snapshot_cutoff is not None:
                conn.execute(
                    update(research_runs)
                    .where(research_runs.c.id == lease.run_id)
                    .values(cutoff_ts=snapshot_cutoff, updated_at=now)
                )
            if observations:
                self.save_evidence_for_snapshot(lease.run_id, observations, conn=conn)
            self.put_stage_artifact(lease.run_id, artifact_key, artifact_payload, now, conn=conn)
            if extra_artifacts:
                for ek, epayload in extra_artifacts.items():
                    self.put_stage_artifact(lease.run_id, ek, epayload, now, conn=conn)

    def get_stage_artifact(self, run_id: str, artifact_key: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(stage_artifacts.c.payload_json).where(
                    stage_artifacts.c.run_id == run_id,
                    stage_artifacts.c.artifact_key == artifact_key,
                )
            ).scalar_one_or_none()
        return dict(row) if row is not None else None

    # ---- Sessions ----
    def create_session(self, title: str, idempotency_key: str) -> Session:
        req_hash = _hash_payload(title)
        existing_id = self._idempotency_lookup("session", idempotency_key, req_hash)
        if existing_id:
            found = self.get_session(existing_id)
            if found:
                return found
        now = utc_now()
        self.repo.ensure_owner(self.owner_id, now)
        sid = str(uuid4())
        row = self.repo.create_session(owner_id=self.owner_id, session_id=sid, title=title, now=now)
        self._idempotency_save("session", idempotency_key, req_hash, sid, now)
        return Session(**row)

    def get_session(self, session_id: str) -> Session | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(select(sessions).where(sessions.c.id == session_id, sessions.c.owner_id == self.owner_id))
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        return Session(id=row["id"], title=row["title"], created_at=row["created_at"])

    def list_sessions(self) -> list[Session]:
        rows = self.repo.list_sessions(self.owner_id)
        return [Session(**r) for r in reversed(rows)]

    # ---- Runs (async enqueue for separate worker) ----
    def enqueue_run(self, session_id: str, request: ResearchRequest, idempotency_key: str) -> Run:
        if self.get_session(session_id) is None:
            raise KeyError("Session not found")
        scope = f"run:{session_id}"
        body = request.model_dump_json()
        req_hash = _hash_payload(body)
        existing_id = self._idempotency_lookup(scope, idempotency_key, req_hash)
        if existing_id:
            found = self.get_run(existing_id)
            if found:
                return found

        now = utc_now()
        rid = str(uuid4())
        self.repo.create_run(
            owner_id=self.owner_id,
            session_id=session_id,
            run_id=rid,
            request=request.model_dump(mode="json"),
            input_hash=req_hash,
            cutoff=request.as_of,
            now=now,
        )
        self.repo.append_event(
            owner_id=self.owner_id,
            run_id=rid,
            event_type="run.admitted",
            payload={"status": RunStatus.QUEUED.value, "stage": Stage.ADMIT.value, "persistence": "postgresql"},
            now=now,
        )

        # Enqueue real durable task DAG for the separate worker process.
        t_snap = self.queue.enqueue_task(
            owner_id=self.owner_id, run_id=rid, task_type="snapshot", idempotency_key="stage:snapshot", now=now
        )
        t_screen = self.queue.enqueue_task(
            owner_id=self.owner_id,
            run_id=rid,
            task_type="screen",
            idempotency_key="stage:screen",
            predecessor_ids=[t_snap],
            now=now,
        )
        self.queue.enqueue_task(
            owner_id=self.owner_id,
            run_id=rid,
            task_type="allocate",
            idempotency_key="stage:allocate",
            predecessor_ids=[t_screen],
            now=now,
        )
        self._idempotency_save(scope, idempotency_key, req_hash, rid, now)
        self.append_message(
            session_id=session_id,
            role="user",
            text=request.instructions.strip()
            or f"Research request: INR {request.capital_inr} · {request.horizon.value} {request.horizon.unit} · {', '.join(t.value for t in request.asset_types)}",
            child_run_id=rid,
            now=now,
        )
        return self.get_run(rid)  # type: ignore[return-value]

    def get_run(self, run_id: str) -> Run | None:
        row = self.repo.get_run(self.owner_id, run_id)
        if row is None:
            return None
        return Run(
            id=row["id"],
            session_id=row["session_id"],
            request=ResearchRequest.model_validate(row["request"]),
            status=RunStatus(row["status"]),
            stage=Stage(row["stage"]),
            version=int(row["version"]),
            synthetic=bool(row["synthetic"]),
        )

    def list_runs_for_session(self, session_id: str) -> list[Run]:
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(research_runs)
                    .where(
                        research_runs.c.owner_id == self.owner_id,
                        research_runs.c.session_id == session_id,
                    )
                    .order_by(research_runs.c.created_at.desc())
                )
                .mappings()
                .all()
            )
        return [
            Run(
                id=r["id"],
                session_id=r["session_id"],
                request=ResearchRequest.model_validate(r["input_json"]),
                status=RunStatus(r["status"]),
                stage=Stage(r["phase"]),
                version=int(r["version"]),
                synthetic=bool(r["synthetic"]),
            )
            for r in rows
        ]

    def list_tasks(self, run_id: str) -> list[dict[str, Any]]:
        if self.get_run(run_id) is None:
            raise KeyError("Run not found")
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(run_tasks)
                    .where(run_tasks.c.run_id == run_id, run_tasks.c.owner_id == self.owner_id)
                    .order_by(run_tasks.c.id)
                )
                .mappings()
                .all()
            )
        return [
            {
                "id": r["id"],
                "run_id": r["run_id"],
                "task_type": r["task_type"],
                "candidate_id": r["candidate_id"],
                "status": r["status"],
                "attempt_count": int(r["attempt_count"]),
                "attempt_limit": int(r["attempt_limit"]),
                "last_error": r["last_error"],
                "result_artifact_id": r["result_artifact_id"],
            }
            for r in rows
        ]

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        if self.get_run(run_id) is None:
            raise KeyError("Run not found")
        rows = self.repo.events_after(self.owner_id, run_id, after=after, limit=1000)
        return [
            RunEvent(
                run_id=r["run_id"],
                seq=int(r["seq"]),
                event_type=r["event_type"],
                committed_at=r["committed_at"],
                payload=r["payload"] or {},
            )
            for r in rows
        ]

    def get_report(self, run_id: str, version: int = 1) -> ResearchReport | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(report_versions.c.report_json).where(
                    report_versions.c.run_id == run_id,
                    report_versions.c.version == version,
                    report_versions.c.owner_id == self.owner_id,
                )
            ).scalar_one_or_none()
        if row is None:
            return None
        return ResearchReport.model_validate(row)

    def pause_run(self, run_id: str, expected_version: int) -> Run:
        try:
            self.queue.request_pause(
                owner_id=self.owner_id, run_id=run_id, expected_version=expected_version, now=utc_now()
            )
        except RunVersionConflictError as exc:
            raise ValueError(str(exc)) from exc
        return self.get_run(run_id)  # type: ignore[return-value]

    def resume_run(self, run_id: str, expected_version: int) -> Run:
        try:
            self.queue.resume_run(
                owner_id=self.owner_id, run_id=run_id, expected_version=expected_version, now=utc_now()
            )
        except RunVersionConflictError as exc:
            raise ValueError(str(exc)) from exc
        return self.get_run(run_id)  # type: ignore[return-value]

    def cancel_run(self, run_id: str, expected_version: int) -> Run:
        try:
            self.queue.request_cancel(
                owner_id=self.owner_id, run_id=run_id, expected_version=expected_version, now=utc_now()
            )
        except RunVersionConflictError as exc:
            raise ValueError(str(exc)) from exc
        return self.get_run(run_id)  # type: ignore[return-value]

    # ---- Messages (real persisted follow-up + worker reply) ----
    def append_message(
        self,
        *,
        session_id: str,
        role: str,
        text: str,
        child_run_id: str | None = None,
        report_version: int | None = None,
        evidence_ids: list[str] | None = None,
        status: str = "recorded",
        synthetic: bool = True,
        now: datetime | None = None,
    ) -> str:
        ts = now or utc_now()
        mid = str(uuid4())
        with self.engine.begin() as conn:
            cur_max = conn.execute(
                select(func.coalesce(func.max(messages.c.ordinal), 0)).where(messages.c.session_id == session_id)
            ).scalar_one()
            conn.execute(
                insert(messages).values(
                    id=mid,
                    owner_id=self.owner_id,
                    session_id=session_id,
                    ordinal=int(cur_max) + 1,
                    role=role,
                    content={
                        "text": text,
                        "status": status,
                        "created_at": ts.isoformat(),
                        "report_version": report_version,
                        "evidence_ids": evidence_ids or [],
                        "synthetic": synthetic,
                    },
                    child_run_id=child_run_id,
                )
            )
        return mid

    def list_messages(self, session_id: str) -> list[dict[str, Any]]:
        if self.get_session(session_id) is None:
            raise KeyError("Session not found")
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(messages)
                    .where(messages.c.session_id == session_id, messages.c.owner_id == self.owner_id)
                    .order_by(messages.c.ordinal)
                )
                .mappings()
                .all()
            )
        out: list[dict[str, Any]] = []
        for r in rows:
            c = r["content"] or {}
            out.append(
                {
                    "id": r["id"],
                    "session_id": r["session_id"],
                    "ordinal": int(r["ordinal"]),
                    "role": r["role"],
                    "text": c.get("text", ""),
                    "status": c.get("status", "recorded"),
                    "created_at": c.get("created_at"),
                    "run_id": r["child_run_id"],
                    "report_version": c.get("report_version"),
                    "evidence_ids": c.get("evidence_ids", []),
                    "synthetic": bool(c.get("synthetic", True)),
                }
            )
        return out

    def enqueue_followup_message(self, session_id: str, text: str, parent_run_id: str | None = None) -> str:
        if self.get_session(session_id) is None:
            raise KeyError("Session not found")
        runs = self.list_runs_for_session(session_id)
        target_run_id = parent_run_id or (runs[0].id if runs else None)
        now = utc_now()
        mid = self.append_message(
            session_id=session_id,
            role="user",
            text=text,
            child_run_id=target_run_id,
            status="queued" if target_run_id else "recorded",
            now=now,
        )
        if target_run_id:
            # Enqueue a follow-up synthesis task on the target run ONLY if run isn't terminal;
            # otherwise create a lightweight follow-up event & mark pending for the worker.
            self.put_stage_artifact(
                target_run_id,
                f"followup:{mid}",
                {"message_id": mid, "session_id": session_id, "text": text, "status": "PENDING"},
                now,
            )
            self.repo.append_event(
                owner_id=self.owner_id,
                run_id=target_run_id,
                event_type="followup.requested",
                payload={"message_id": mid, "session_id": session_id},
                now=now,
            )
        return mid

    def _chat_evidence_dir(self) -> Path:
        root = Path(os.getenv("CHAT_EVIDENCE_DIR", ".local/evidence"))
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _save_chat_evidence(self, ev: EvidenceRef) -> None:
        safe_id = ev.evidence_id.replace("/", "_").replace(":", "_")
        path = self._chat_evidence_dir() / f"{safe_id}.json"
        path.write_text(ev.model_dump_json(indent=2), encoding="utf8")

    def _load_chat_evidence(self, evidence_id: str) -> EvidenceRef | None:
        safe_id = evidence_id.replace("/", "_").replace(":", "_")
        path = self._chat_evidence_dir() / f"{safe_id}.json"
        if not path.is_file():
            return None
        return EvidenceRef.model_validate_json(path.read_text(encoding="utf8"))

    def chat_with_assistant(
        self,
        session_id: str,
        user_text: str,
        parent_run_id: str | None = None,
    ) -> dict[str, Any]:
        """Direct conversational AI turn grounded in market data and strict data-rights routing."""
        if self.get_session(session_id) is None:
            raise KeyError("Session not found")

        from research_app.contracts import Rights
        from research_app.models.gateway import (
            LocalModelGateway,
            ModelGatewayError,
            NvidiaModelGateway,
            evidence_gateway,
            gateway_from_environment,
        )

        now = utc_now()
        user_msg_id = self.append_message(
            session_id=session_id,
            role="user",
            text=user_text,
            child_run_id=parent_run_id,
            status="completed",
            synthetic=self._data_provider() != "upstox",
            now=now,
        )

        # Gather real live Indian stock quotes relevant to the user's question + real EvidenceRefs
        live = self._data_provider() == "upstox"
        persisted_evidence_ids: list[str] = []
        evidence_refs: list[EvidenceRef] = []
        quote_lookups: list[dict[str, Any]] = []
        market_lines: list[str] = []
        matched_instruments: list[Any] = []
        if live:
            try:
                from .market_data import live_quotes_with_observations, match_instruments_for_text

                matched = match_instruments_for_text(user_text, limit=8)
                matched_instruments = matched
                quotes, raw_observations = live_quotes_with_observations([m.instrument_id for m in matched])
                if parent_run_id and raw_observations:
                    self.save_evidence_for_snapshot(parent_run_id, raw_observations)
                for obs in raw_observations:
                    if obs.evidence:
                        self._save_chat_evidence(obs.evidence)
                        evidence_refs.append(obs.evidence)
                        persisted_evidence_ids.append(obs.evidence.evidence_id)
                for m in matched:
                    q = quotes.get(m.instrument_id)
                    if q and q.get("latest_price_inr"):
                        ev_id = q.get("evidence_id")
                        if q.get("evidence_ref"):
                            cached_ev = EvidenceRef.model_validate(q["evidence_ref"])
                            self._save_chat_evidence(cached_ev)
                            if cached_ev not in evidence_refs:
                                evidence_refs.append(cached_ev)
                        if ev_id and ev_id not in persisted_evidence_ids:
                            persisted_evidence_ids.append(ev_id)
                        quote_lookups.append(
                            {
                                "instrument_id": m.instrument_id,
                                "symbol": m.symbol or m.name,
                                "name": m.name,
                                "price_inr": q["latest_price_inr"],
                                "quote_status": q.get("quote_status", q.get("status", "current")),
                                "observed_at": q.get("observed_at"),
                                "evidence_id": ev_id,
                            }
                        )
                        market_lines.append(
                            f"- {m.symbol or m.name} ({m.name}) [{m.instrument_id}]: INR {q['latest_price_inr']} "
                            f"(status={q.get('quote_status', 'current')}, observed={q.get('observed_at')}, evidence={ev_id or 'none'})"
                        )
                    else:
                        market_lines.append(f"- {m.symbol or m.name} ({m.name}) [{m.instrument_id}]: quote unavailable")
            except (OSError, ValueError, RuntimeError) as exc:
                market_lines.append(f"- Live Upstox lookup note: {exc}")
        else:
            for ident, price, active, atype in FIXTURE_INSTRUMENTS[:5]:
                ev_id = f"synthetic-{ident}"
                ev = EvidenceRef(
                    evidence_id=ev_id,
                    source_id="synthetic",
                    artifact_id=f"fixture:{ident}",
                    digest="synthetic-g0-fixture",
                    locator=f"fixture://{ident}",
                    retrieved_at=now,
                    rights=Rights(
                        source_id="synthetic",
                        local_model=True,
                        hosted_model=True,
                        export=True,
                    ),
                )
                self._save_chat_evidence(ev)
                evidence_refs.append(ev)
                persisted_evidence_ids.append(ev_id)
                quote_lookups.append(
                    {
                        "instrument_id": ident,
                        "symbol": ident,
                        "name": ident,
                        "price_inr": str(price),
                        "quote_status": "synthetic",
                        "observed_at": now.isoformat(),
                        "evidence_id": ev_id,
                    }
                )
                market_lines.append(
                    f"- {ident} ({atype.value}): INR {price} (active={active}, synthetic, evidence={ev_id})"
                )

        history = self.list_messages(session_id)[-8:]
        prior_turns = history[:-1]
        history_text = "\n".join(f"{m['role'].upper()}: {m['text']}" for m in prior_turns)

        report_context = ""
        has_private_context = bool(prior_turns)
        if parent_run_id:
            rep = self.get_report(parent_run_id, version=1)
            if rep:
                has_private_context = True
                report_context = f"\nPinned Research Run ({parent_run_id}, outcome={rep.outcome}): " + ", ".join(
                    f"{c.instrument_id}={c.status}({c.reason_code}, INR {c.price_inr})" for c in rep.candidates[:10]
                )

        # Shared data-rights policy: never send Upstox-restricted data or private context to hosted NVIDIA.
        # When NVIDIA is configured on live Upstox, fetch public Yahoo Finance (.NS/.BO) data for NVIDIA instead.
        configured_gateway = gateway_from_environment()
        model_market_lines = market_lines
        model_evidence_refs = evidence_refs
        model_report_context = report_context

        if isinstance(configured_gateway, NvidiaModelGateway) and live:
            from .public_research import fetch_public_research_quotes

            public_lines, public_refs = fetch_public_research_quotes(matched_instruments)
            for ev in public_refs:
                self._save_chat_evidence(ev)
                if ev.evidence_id not in persisted_evidence_ids:
                    persisted_evidence_ids.append(ev.evidence_id)
            model_market_lines = public_lines or [
                "- Public Yahoo Finance quote lookup returned no matches; answer using general Indian market principles and note live Upstox quotes are shown in the UI cards."
            ]
            model_evidence_refs = public_refs
            model_report_context = ""

        try:
            selected_gateway = evidence_gateway(configured_gateway, model_evidence_refs)
            if isinstance(selected_gateway, NvidiaModelGateway) and (
                (live and any(not e.rights.hosted_model for e in model_evidence_refs))
                or (has_private_context and bool(model_report_context))
            ):
                selected_gateway = LocalModelGateway()
        except ModelGatewayError as exc:
            selected_gateway = None
            rights_error = str(exc)
        else:
            rights_error = None

        prompt = (
            "You are RupeeLens, an evidence-first Indian stock market research assistant. "
            "Use the INR market data below to guide the user clearly on stock selection, affordability, "
            "capital allocation, pros/cons, and key risks. Never invent prices, never promise guaranteed profits, "
            "and remind the user that final order execution happens on their external broker.\n\n"
            f"Market Data:\n{chr(10).join(model_market_lines)}\n"
            f"{model_report_context}\n"
            f"{('Recent Conversation:' + chr(10) + history_text + chr(10)) if history_text else ''}"
            f"User Question: {user_text}"
        )

        if selected_gateway is None:
            reply_text = (
                f"Data-rights policy blocked model inference ({rights_error}). Verified market data:\n"
                + "\n".join(market_lines)
            )
            reply_status = "error"
            is_synth = not live
            usage = None
            actual_provider = "policy-blocked"
            actual_model = ""
        else:
            try:
                model_res, usage = selected_gateway.generate(prompt)
                reply_text = model_res.summary.strip()
                reply_status = "completed"
                is_synth = bool(model_res.synthetic)
                actual_provider = usage.provider
                actual_model = usage.model
            except ModelGatewayError as exc:
                actual_provider = (
                    "ollama-local"
                    if isinstance(selected_gateway, LocalModelGateway)
                    else os.getenv("MODEL_PROVIDER", "fake")
                )
                actual_model = (
                    os.getenv("LOCAL_RESEARCH_MODEL", "qwen3.5:2b")
                    if isinstance(selected_gateway, LocalModelGateway)
                    else os.getenv("NVIDIA_MODEL", "")
                )
                reply_text = (
                    f"Data-only summary (local model '{actual_model}' unavailable; hosted inference blocked by data-rights policy: {exc}):\n"
                    + "\n".join(market_lines)
                )
                reply_status = "data_only"
                is_synth = not live
                usage = None

        asst_now = utc_now()
        asst_msg_id = self.append_message(
            session_id=session_id,
            role="assistant",
            text=reply_text,
            child_run_id=parent_run_id,
            evidence_ids=persisted_evidence_ids[:6],
            status=reply_status,
            synthetic=is_synth,
            now=asst_now,
        )
        return {
            "user_message_id": user_msg_id,
            "assistant_message_id": asst_msg_id,
            "text": reply_text,
            "status": reply_status,
            "provider": actual_provider,
            "model": actual_model,
            "tokens": usage.tokens if usage else 0,
            "lookups": quote_lookups,
            "evidence_ids": persisted_evidence_ids[:6],
            "synthetic": is_synth,
        }

    # ---- Evidence & Instruments ----
    def get_evidence(self, evidence_id: str) -> EvidenceRef | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(evidence_records)
                    .where(
                        evidence_records.c.owner_id == self.owner_id,
                        (evidence_records.c.evidence_id == evidence_id)
                        | (evidence_records.c.evidence_id.like(f"%:{evidence_id}")),
                    )
                    .order_by(evidence_records.c.retrieved_at.desc())
                    .limit(1)
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return self._load_chat_evidence(evidence_id)
        ev_id = str(row["evidence_id"]).split(":", 1)[-1]
        return EvidenceRef(
            evidence_id=ev_id,
            source_id=row["source_id"],
            artifact_id=row["artifact_id"],
            digest=row["digest"],
            locator=row["locator"],
            instrument_id=row["instrument_id"],
            available_at=row["available_at"],
            retrieved_at=row["retrieved_at"],
            rights=row["rights_json"],
        )

    def _data_provider(self) -> str:
        provider = os.getenv("DATA_PROVIDER", "synthetic")
        if provider not in {"synthetic", "upstox"}:
            raise ValueError(f"Unsupported DATA_PROVIDER: {provider!r}")
        return provider

    def list_instruments(
        self,
        *,
        q: str = "",
        exchange: str = "all",
        asset_type: str = "all",
        page: int = 1,
        page_size: int = 50,
        with_quotes: bool = False,
        paginate: bool = False,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        if self._data_provider() == "upstox":
            from .market_data import FEATURED_INDIAN_IDS, catalog, live_quotes_map

            all_insts = catalog()
            featured_rank = {fid: idx for idx, fid in enumerate(FEATURED_INDIAN_IDS)}
            # Put featured NSE leaders first when browsing unfiltered, while keeping all 22,925 accessible
            all_insts_sorted = sorted(
                all_insts,
                key=lambda i: (
                    0 if i.instrument_id in featured_rank else 1,
                    featured_rank.get(i.instrument_id, 999999),
                    0 if ":NSE:" in i.instrument_id else 1,
                    i.instrument_id,
                ),
            )
            q_lower = q.strip().lower()
            filtered = [
                i
                for i in all_insts_sorted
                if (asset_type == "all" or i.asset_type.value == asset_type)
                and (exchange == "all" or f":{exchange.upper()}:" in i.instrument_id)
                and (
                    not q_lower
                    or q_lower in i.instrument_id.lower()
                    or q_lower in i.name.lower()
                    or q_lower in (i.symbol or "").lower()
                )
            ]
            if q_lower:
                filtered.sort(
                    key=lambda i: (
                        0
                        if (i.symbol or "").lower() == q_lower
                        else 1
                        if (i.symbol or "").lower().startswith(q_lower)
                        else 2
                        if i.instrument_id in featured_rank
                        else 3
                        if i.name.lower().startswith(q_lower)
                        else 4,
                        featured_rank.get(i.instrument_id, 999999),
                        0 if ":NSE:" in i.instrument_id else 1,
                        i.instrument_id,
                    )
                )
            total = len(filtered)
            if paginate:
                safe_page = max(1, page)
                safe_size = max(1, min(100, page_size))
                start = (safe_page - 1) * safe_size
                page_insts = filtered[start : start + safe_size]
                quotes = live_quotes_map([i.instrument_id for i in page_insts]) if with_quotes else {}
                items = []
                for i in page_insts:
                    qinfo = quotes.get(i.instrument_id, {})
                    items.append(
                        {
                            **i.model_dump(mode="json"),
                            "latest_price_inr": qinfo.get("latest_price_inr"),
                            "status": qinfo.get("status", "missing"),
                            "quote_status": qinfo.get("quote_status", "missing"),
                            "change_label": qinfo.get("change_label", "—"),
                            "change_dir": qinfo.get("change_dir", "flat"),
                            "volume": None,
                            "high": None,
                            "low": None,
                            "as_of": qinfo.get("observed_at"),
                            "evidence_id": qinfo.get("evidence_id"),
                            "source_id": qinfo.get("source_id", "upstox"),
                            "synthetic": False,
                        }
                    )
                return {
                    "items": items,
                    "total": total,
                    "page": safe_page,
                    "page_size": safe_size,
                    "total_pages": max(1, (total + safe_size - 1) // safe_size),
                }

            # Non-paginated legacy callers: still enrich top 40 featured stocks with live quotes if requested
            quotes = live_quotes_map([i.instrument_id for i in filtered[:40]]) if with_quotes else {}
            return [
                {
                    **i.model_dump(mode="json"),
                    "latest_price_inr": quotes.get(i.instrument_id, {}).get("latest_price_inr"),
                    "status": quotes.get(i.instrument_id, {}).get("status", "missing"),
                    "change_label": quotes.get(i.instrument_id, {}).get("change_label", "—"),
                    "change_dir": quotes.get(i.instrument_id, {}).get("change_dir", "flat"),
                    "as_of": quotes.get(i.instrument_id, {}).get("observed_at", utc_now().isoformat()),
                    "synthetic": False,
                }
                for i in filtered
            ]
        now = self.fixture_clock.now()
        out: list[dict[str, Any]] = []
        for ident, price, active, atype in FIXTURE_INSTRUMENTS:
            data_status = DataStatus.STALE if ident == "EQ-E" else DataStatus.OK
            out.append(
                {
                    "instrument_id": ident,
                    "name": f"Synthetic {ident}",
                    "asset_type": atype.value,
                    "latest_price_inr": str(price),
                    "active": active,
                    "status": data_status.value,
                    "currency": "INR",
                    "as_of": now.isoformat(),
                    "synthetic": True,
                }
            )
        if paginate:
            return {"items": out, "total": len(out), "page": 1, "page_size": len(out), "total_pages": 1}
        return out

    def get_asset_series(self, asset_id: str) -> AssetSeries | None:
        if self._data_provider() == "upstox":
            from .market_data import asset_series

            return asset_series(asset_id)
        prices = {ident: price for ident, price, _, _ in FIXTURE_INSTRUMENTS}
        if asset_id not in prices:
            return None
        price = prices[asset_id]
        now = self.fixture_clock.now()
        if asset_id in {"MF-A", "GOLD-F"}:
            return AssetSeries(
                instrument_id=asset_id,
                as_of=now,
                series_type="nav",
                nav=[
                    NavPoint(timestamp=now - timedelta(days=offset), nav=Decimal(price - offset))
                    for offset in range(3, -1, -1)
                ],
                synthetic=True,
            )
        return AssetSeries(
            instrument_id=asset_id,
            as_of=now,
            series_type="candles",
            candles=[
                Candle(
                    timestamp=now - timedelta(days=offset),
                    open=price - 1 - offset,
                    high=price + 1 - offset,
                    low=price - 2 - offset,
                    close=price - offset,
                    volume=1000,
                )
                for offset in range(3, -1, -1)
            ],
            synthetic=True,
        )

    # ---- Portfolios ----
    def list_portfolios(self) -> list[Portfolio]:
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(portfolios).where(portfolios.c.owner_id == self.owner_id).order_by(portfolios.c.created_at)
                )
                .mappings()
                .all()
            )
        return [Portfolio(id=r["id"], title=r["title"]) for r in rows]

    def create_portfolio(self, title: str) -> Portfolio:
        now = utc_now()
        self.repo.ensure_owner(self.owner_id, now)
        return self.portfolio_repo.create_portfolio(owner_id=self.owner_id, title=title, now=now)

    def add_entry(self, portfolio_id: str, entry: PortfolioEntry, idempotency_key: str) -> EntryResult:
        return self.portfolio_repo.add_entry(
            owner_id=self.owner_id,
            portfolio_id=portfolio_id,
            entry=entry,
            idempotency_key=idempotency_key,
            now=utc_now(),
        )

    def portfolio_timeline(self, portfolio_id: str) -> list[EntryResult]:
        return self.portfolio_repo.timeline(owner_id=self.owner_id, portfolio_id=portfolio_id)

    def portfolio_summary(self, portfolio_id: str) -> PortfolioValuation:
        entries = self.portfolio_repo.timeline(owner_id=self.owner_id, portfolio_id=portfolio_id)
        reversed_ids = {
            e.entry.original_entry_id for e in entries if e.entry.kind == "reversal" and e.entry.original_entry_id
        }
        ledger = [e.entry for e in entries if e.entry.kind != "reversal" and e.id not in reversed_ids]
        live = self._data_provider() == "upstox"
        fixture_ids = {ident for ident, _, _, _ in FIXTURE_INSTRUMENTS}
        if live and ledger:
            from .market_data import current_quotes

            # Require live marks only for non-fixture instruments with a non-zero net open position.
            net_qty: dict[str, Decimal] = {}
            for e in ledger:
                delta = e.quantity or Decimal(0)
                if e.kind == "buy":
                    net_qty[e.instrument_id] = net_qty.get(e.instrument_id, Decimal(0)) + delta
                elif e.kind == "sell":
                    net_qty[e.instrument_id] = net_qty.get(e.instrument_id, Decimal(0)) - delta
            open_ids = {iid for iid, qty in net_qty.items() if qty > 0}
            live_open_ids = open_ids - fixture_ids
            synthetic_open_ids = open_ids & fixture_ids
            if not open_ids:
                result = value_portfolio_ledger(ledger, [], utc_now())
                return result.model_copy(update={"synthetic": False})
            if live_open_ids:
                observations = current_quotes(live_open_ids)
                as_of = utc_now()
                marks = [
                    PriceMark(
                        instrument_id=o.instrument_id,
                        price_inr=o.value,
                        observed_at=o.observed_at,
                        status=o.status,
                        evidence_id=o.evidence.evidence_id,
                    )
                    for o in observations
                    if o.kind == "quote" and o.value is not None
                ]
                if any(m.status != DataStatus.OK for m in marks) or {m.instrument_id for m in marks} != live_open_ids:
                    raise ValueError("Current portfolio marks are missing or stale; valuation unavailable")
                with self.engine.begin() as conn:
                    for mark in marks:
                        ident = hashlib.sha256(mark.model_dump_json().encode()).hexdigest()
                        conn.execute(pg_insert(price_marks).values(id=ident, **mark.model_dump()).on_conflict_do_nothing())
                if synthetic_open_ids:
                    with self.engine.connect() as conn:
                        mark_rows = conn.execute(select(price_marks)).mappings().all()
                    marks.extend(
                        PriceMark(
                            instrument_id=r["instrument_id"],
                            price_inr=r["price_inr"],
                            observed_at=r["observed_at"],
                            status=DataStatus(r["status"]),
                            evidence_id=r["evidence_id"],
                        )
                        for r in mark_rows
                        if r["instrument_id"] in synthetic_open_ids
                    )
                result = value_portfolio_ledger(ledger, marks, as_of)
                return result.model_copy(update={"synthetic": bool(synthetic_open_ids)})
        as_of = self.fixture_clock.now()
        # Load latest persisted marks from PostgreSQL
        with self.engine.connect() as conn:
            mark_rows = conn.execute(select(price_marks)).mappings().all()
        marks = [
            PriceMark(
                instrument_id=r["instrument_id"],
                price_inr=r["price_inr"],
                observed_at=r["observed_at"],
                status=DataStatus(r["status"]),
                evidence_id=r["evidence_id"],
            )
            for r in mark_rows
        ]
        if not ledger:
            return PortfolioValuation(
                market_value_inr=Decimal("0.00"),
                cost_basis_inr=Decimal("0.00"),
                unrealized_pnl_inr=Decimal("0.00"),
                realized_pnl_inr=Decimal("0.00"),
                as_of=as_of,
                synthetic=not live,
            )
        return value_portfolio_ledger(ledger, marks, as_of)
