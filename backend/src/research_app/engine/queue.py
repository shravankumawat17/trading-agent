"""PostgreSQL durable task queue with fenced leases, cycle rejection, and budget reservation.

Lock ordering invariant: ALWAYS lock `research_runs` row FIRST, then `run_tasks` row(s).
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import Connection, Engine, and_, create_engine, func, insert, select, update

from research_app.contracts import RunStatus, Stage, TaskStatus
from research_app.db.schema import (
    budget_reservations,
    research_runs,
    run_events,
    run_tasks,
    task_attempts,
    task_dependencies,
)
from research_app.engine.state_machine import (
    ADMISSIBLE_RUN_STATES,
    RESUMABLE_RUN_STATES,
    TERMINAL_RUN_STATES,
    validate_transition,
)


class StaleFenceError(RuntimeError):
    """Raised when a stale or cancelled worker attempts to commit state."""


class CycleDependencyError(ValueError):
    """Raised when adding a task dependency would create a cycle."""


class BudgetExceededError(RuntimeError):
    """Raised when reserving budget would exceed the run's configured limit."""


class RunVersionConflictError(RuntimeError):
    """Raised when optimistic version check fails on a run command."""


@dataclass(frozen=True)
class TaskLease:
    task_id: str
    run_id: str
    owner_id: str
    task_type: str
    candidate_id: str | None
    attempt_no: int
    lease_token: str
    lease_until: datetime
    reservation_id: str | None


@dataclass(frozen=True)
class BudgetDelta:
    model_calls: int = 0
    model_tokens: int = 0
    provider_calls: int = 0
    paid_inr: Decimal = Decimal("0.00")


def _lock_run(conn: Connection, run_id: str, owner_id: str | None = None) -> dict[str, Any] | None:
    stmt = select(research_runs).where(research_runs.c.id == run_id)
    if owner_id is not None:
        stmt = stmt.where(research_runs.c.owner_id == owner_id)
    row = conn.execute(stmt.with_for_update()).mappings().one_or_none()
    return dict(row) if row is not None else None


def _emit_event(conn: Connection, run_id: str, event_type: str, payload: dict[str, Any], now: datetime) -> int:
    seq = conn.execute(
        update(research_runs)
        .where(research_runs.c.id == run_id)
        .values(event_seq=research_runs.c.event_seq + 1, updated_at=now)
        .returning(research_runs.c.event_seq)
    ).scalar_one()
    conn.execute(
        insert(run_events).values(
            run_id=run_id,
            seq=seq,
            event_type=event_type,
            payload=payload,
            committed_at=now,
        )
    )
    return int(seq)


def _would_create_cycle(conn: Connection, run_id: str, task_id: str, predecessor_ids: list[str]) -> bool:
    if task_id in predecessor_ids:
        return True
    rows = conn.execute(
        select(task_dependencies.c.task_id, task_dependencies.c.predecessor_id).where(
            task_dependencies.c.run_id == run_id
        )
    ).all()
    graph: dict[str, set[str]] = {}
    for t_id, p_id in rows:
        graph.setdefault(t_id, set()).add(p_id)
    graph.setdefault(task_id, set()).update(predecessor_ids)

    # Check if `task_id` is reachable from any of its predecessors (cycle).
    stack = list(predecessor_ids)
    visited: set[str] = set()
    while stack:
        node = stack.pop()
        if node == task_id:
            return True
        if node in visited:
            continue
        visited.add(node)
        stack.extend(graph.get(node, ()))
    return False


class DurableQueue:
    """Authoritative PostgreSQL-backed durable queue and run lifecycle controller."""

    def __init__(self, database_url: str) -> None:
        self.engine: Engine = create_engine(database_url, pool_pre_ping=True)
        if self.engine.dialect.name != "postgresql":
            self.engine.dispose()
            raise ValueError("DurableQueue requires PostgreSQL")

    def close(self) -> None:
        self.engine.dispose()

    def _current_usage(self, conn: Connection, run_id: str) -> tuple[int, int, int]:
        row = conn.execute(
            select(
                func.coalesce(func.sum(budget_reservations.c.model_calls), 0),
                func.coalesce(func.sum(budget_reservations.c.model_tokens), 0),
                func.coalesce(func.sum(budget_reservations.c.provider_calls), 0),
            ).where(
                budget_reservations.c.run_id == run_id,
                budget_reservations.c.status.in_(("RESERVED", "COMMITTED")),
            )
        ).one()
        return int(row[0]), int(row[1]), int(row[2])

    def _reserve_in_tx(
        self,
        conn: Connection,
        *,
        owner_id: str,
        run_row: dict[str, Any],
        task_id: str | None,
        delta: BudgetDelta,
        now: datetime,
    ) -> str:
        if delta.paid_inr != Decimal("0.00"):
            raise BudgetExceededError("Paid calls are forbidden (paid_inr must equal 0.00)")
        limits = run_row.get("budget") or {}
        max_calls = int(limits.get("max_model_calls", 40))
        max_tokens = int(limits.get("max_model_tokens", 48000))
        max_provider = int(limits.get("max_provider_calls", 250))
        used_calls, used_tokens, used_provider = self._current_usage(conn, run_row["id"])
        if (
            used_calls + delta.model_calls > max_calls
            or used_tokens + delta.model_tokens > max_tokens
            or used_provider + delta.provider_calls > max_provider
        ):
            raise BudgetExceededError(
                f"Budget limit exceeded for run {run_row['id']}: "
                f"calls {used_calls}+{delta.model_calls}/{max_calls}, "
                f"tokens {used_tokens}+{delta.model_tokens}/{max_tokens}, "
                f"provider {used_provider}+{delta.provider_calls}/{max_provider}"
            )
        res_id = str(uuid4())
        conn.execute(
            insert(budget_reservations).values(
                id=res_id,
                owner_id=owner_id,
                run_id=run_row["id"],
                task_id=task_id,
                model_calls=delta.model_calls,
                model_tokens=delta.model_tokens,
                provider_calls=delta.provider_calls,
                paid_inr=Decimal("0.00"),
                status="RESERVED",
                created_at=now,
                updated_at=now,
            )
        )
        return res_id

    def reserve_provider_call(self, lease: TaskLease, *, now: datetime) -> str:
        """Atomically admit one outbound provider HTTP attempt under the run & lease fence."""
        budget_err: BudgetExceededError | None = None
        res_id: str | None = None
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, lease.run_id)
            if (
                run_row is None
                or RunStatus(run_row["status"]) in (RunStatus.CANCELLING, RunStatus.CANCELLED)
                or RunStatus(run_row["status"]) in TERMINAL_RUN_STATES
            ):
                raise StaleFenceError("Run cancelled, terminal, or missing; refusing provider call")
            if RunStatus(run_row["status"]) == RunStatus.BUDGET_PAUSED:
                raise BudgetExceededError(f"Run {lease.run_id} is already BUDGET_PAUSED")

            task_row = (
                conn.execute(select(run_tasks).where(run_tasks.c.id == lease.task_id).with_for_update())
                .mappings()
                .one_or_none()
            )
            if (
                task_row is None
                or task_row["status"] != TaskStatus.RUNNING.value
                or task_row["lease_token"] != lease.lease_token
            ):
                raise StaleFenceError(f"Stale lease token for task {lease.task_id}")

            try:
                res_id = self._reserve_in_tx(
                    conn,
                    owner_id=run_row["owner_id"],
                    run_row=run_row,
                    task_id=lease.task_id,
                    delta=BudgetDelta(provider_calls=1),
                    now=now,
                )
            except BudgetExceededError as exc:
                budget_err = exc
                conn.execute(
                    update(research_runs)
                    .where(research_runs.c.id == lease.run_id)
                    .values(
                        status=RunStatus.BUDGET_PAUSED.value,
                        version=research_runs.c.version + 1,
                        updated_at=now,
                    )
                )
                conn.execute(
                    update(run_tasks)
                    .where(run_tasks.c.id == lease.task_id)
                    .values(
                        status=TaskStatus.RETRY_WAIT.value,
                        lease_token=None,
                        lease_until=None,
                        available_at=now,
                        last_error={
                            "code": "PROVIDER_BUDGET_EXCEEDED",
                            "message": "Run provider call budget exhausted before outbound request",
                        },
                    )
                )
                conn.execute(
                    update(task_attempts)
                    .where(task_attempts.c.lease_token == lease.lease_token)
                    .values(finished_at=now, error_code="PROVIDER_BUDGET_EXCEEDED")
                )
                _emit_event(
                    conn,
                    lease.run_id,
                    "run.budget_paused",
                    {"task_id": lease.task_id, "reason": "PROVIDER_BUDGET_EXCEEDED"},
                    now,
                )
            else:
                # Mark admitted outbound provider attempt as COMMITTED immediately so retries/crashes do not erase or double-count it.
                conn.execute(
                    update(budget_reservations)
                    .where(budget_reservations.c.id == res_id)
                    .values(status="COMMITTED", updated_at=now)
                )
        if budget_err is not None:
            raise budget_err
        assert res_id is not None
        return res_id

    def get_or_lock_effective_cutoff(self, lease: TaskLease, *, requested_as_of: datetime, now: datetime) -> datetime:
        """Persist and reuse one durable UTC effective cutoff before data acquisition."""
        from datetime import UTC

        from sqlalchemy.dialects.postgresql import insert as pg_insert

        from research_app.db.schema import stage_artifacts

        with self.engine.begin() as conn:
            run_row = _lock_run(conn, lease.run_id)
            if (
                run_row is None
                or RunStatus(run_row["status"]) in (RunStatus.CANCELLING, RunStatus.CANCELLED)
                or RunStatus(run_row["status"]) in TERMINAL_RUN_STATES
            ):
                raise StaleFenceError("Run cancelled, terminal, or missing; refusing cutoff lock")

            task_row = (
                conn.execute(select(run_tasks).where(run_tasks.c.id == lease.task_id).with_for_update())
                .mappings()
                .one_or_none()
            )
            if (
                task_row is None
                or task_row["status"] != TaskStatus.RUNNING.value
                or task_row["lease_token"] != lease.lease_token
            ):
                raise StaleFenceError(f"Stale lease token for task {lease.task_id}")

            existing = conn.execute(
                select(stage_artifacts.c.payload_json).where(
                    stage_artifacts.c.run_id == lease.run_id,
                    stage_artifacts.c.artifact_key == "effective_cutoff",
                )
            ).scalar_one_or_none()
            if existing and "effective_cutoff" in existing:
                return datetime.fromisoformat(str(existing["effective_cutoff"])).astimezone(UTC)

            req_utc = requested_as_of.astimezone(UTC)
            now_utc = now.astimezone(UTC)
            if req_utc > now_utc + timedelta(minutes=2):
                raise ValueError("Requested as_of timestamp cannot be in the future")
            effective = max(req_utc, now_utc) if req_utc >= now_utc - timedelta(minutes=5) else req_utc

            conn.execute(
                update(research_runs)
                .where(research_runs.c.id == lease.run_id)
                .values(cutoff_ts=effective, updated_at=now_utc)
            )
            conn.execute(
                pg_insert(stage_artifacts)
                .values(
                    run_id=lease.run_id,
                    artifact_key="effective_cutoff",
                    owner_id=lease.owner_id,
                    version=1,
                    payload_json={
                        "effective_cutoff": effective.isoformat(),
                        "requested_as_of": req_utc.isoformat(),
                        "locked_at": now_utc.isoformat(),
                    },
                    updated_at=now_utc,
                )
                .on_conflict_do_nothing()
            )
            return effective

    def reserve_budget(
        self, *, owner_id: str, run_id: str, task_id: str | None, delta: BudgetDelta, now: datetime
    ) -> str:
        """Atomically reserve budget under the run lock."""
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id, owner_id=owner_id)
            if run_row is None:
                raise KeyError("Run not found")
            if RunStatus(run_row["status"]) not in ADMISSIBLE_RUN_STATES:
                raise StaleFenceError(f"Run {run_id} is {run_row['status']}; cannot reserve budget")
            return self._reserve_in_tx(conn, owner_id=owner_id, run_row=run_row, task_id=task_id, delta=delta, now=now)

    def enqueue_task(
        self,
        *,
        owner_id: str,
        run_id: str,
        task_type: str,
        idempotency_key: str,
        now: datetime,
        task_id: str | None = None,
        candidate_id: str | None = None,
        predecessor_ids: list[str] | None = None,
        priority: int = 0,
        attempt_limit: int = 3,
        payload_hash: str | None = None,
    ) -> str:
        """Idempotently enqueue a task inside the run lock, rejecting dependency cycles."""
        preds = list(dict.fromkeys(predecessor_ids or []))
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id, owner_id=owner_id)
            if run_row is None:
                raise KeyError("Run not found")
            if RunStatus(run_row["status"]) not in ADMISSIBLE_RUN_STATES:
                raise StaleFenceError(f"Run {run_id} is {run_row['status']}; cannot admit new task")

            existing = conn.execute(
                select(run_tasks.c.id).where(
                    run_tasks.c.run_id == run_id, run_tasks.c.idempotency_key == idempotency_key
                )
            ).scalar_one_or_none()
            if existing is not None:
                return str(existing)

            tid = task_id or str(uuid4())
            if tid in preds:
                raise CycleDependencyError("Task cannot depend on itself")
            if preds:
                pred_rows = conn.execute(
                    select(run_tasks.c.id, run_tasks.c.status).where(
                        run_tasks.c.run_id == run_id, run_tasks.c.id.in_(preds)
                    )
                ).all()
                if len(pred_rows) != len(preds):
                    raise ValueError("All task dependencies must belong to the same run")
                if _would_create_cycle(conn, run_id, tid, preds):
                    raise CycleDependencyError("Task dependency would create a cycle")
                initial_status = (
                    TaskStatus.READY
                    if all(r[1] == TaskStatus.SUCCEEDED.value for r in pred_rows)
                    else TaskStatus.PENDING
                )
            else:
                initial_status = TaskStatus.READY

            digest = payload_hash or hashlib.sha256(f"{run_id}:{idempotency_key}:{task_type}".encode()).hexdigest()
            conn.execute(
                insert(run_tasks).values(
                    id=tid,
                    owner_id=owner_id,
                    run_id=run_id,
                    task_type=task_type,
                    candidate_id=candidate_id,
                    input_sha256=digest,
                    idempotency_key=idempotency_key,
                    status=initial_status.value,
                    priority=priority,
                    attempt_count=0,
                    attempt_limit=attempt_limit,
                    available_at=now,
                )
            )
            for pred_id in preds:
                conn.execute(
                    insert(task_dependencies).values(
                        run_id=run_id,
                        task_id=tid,
                        predecessor_id=pred_id,
                        condition="succeeded",
                    )
                )
            _emit_event(
                conn,
                run_id,
                "task.enqueued",
                {"task_id": tid, "task_type": task_type, "status": initial_status.value},
                now,
            )
            return tid

    def _promote_dependents(self, conn: Connection, run_id: str, completed_task_id: str) -> None:
        dependent_ids = [
            r[0]
            for r in conn.execute(
                select(task_dependencies.c.task_id).where(
                    task_dependencies.c.run_id == run_id,
                    task_dependencies.c.predecessor_id == completed_task_id,
                )
            ).all()
        ]
        for dep_id in dependent_ids:
            unsatisfied = conn.execute(
                select(func.count())
                .select_from(task_dependencies)
                .join(
                    run_tasks,
                    and_(
                        task_dependencies.c.run_id == run_tasks.c.run_id,
                        task_dependencies.c.predecessor_id == run_tasks.c.id,
                    ),
                )
                .where(
                    task_dependencies.c.run_id == run_id,
                    task_dependencies.c.task_id == dep_id,
                    run_tasks.c.status != TaskStatus.SUCCEEDED.value,
                )
            ).scalar_one()
            if int(unsatisfied) == 0:
                conn.execute(
                    update(run_tasks)
                    .where(
                        run_tasks.c.id == dep_id,
                        run_tasks.c.status == TaskStatus.PENDING.value,
                    )
                    .values(status=TaskStatus.READY.value)
                )

    def claim_next_task(
        self,
        *,
        run_id: str,
        now: datetime,
        lease_seconds: int = 60,
        budget_delta: BudgetDelta | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> TaskLease | None:
        """Atomically claim one eligible task under run-then-task lock order with SKIP LOCKED."""
        delta = budget_delta or BudgetDelta()
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id)
            if run_row is None or RunStatus(run_row["status"]) not in ADMISSIBLE_RUN_STATES:
                return None

            task_row = (
                conn.execute(
                    select(run_tasks)
                    .where(
                        run_tasks.c.run_id == run_id,
                        run_tasks.c.status.in_((TaskStatus.READY.value, TaskStatus.RETRY_WAIT.value)),
                        run_tasks.c.available_at <= now,
                        run_tasks.c.attempt_count < run_tasks.c.attempt_limit,
                    )
                    .order_by(run_tasks.c.priority.desc(), run_tasks.c.available_at, run_tasks.c.id)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
                .mappings()
                .one_or_none()
            )
            if task_row is None:
                return None

            reservation_id: str | None = None
            if delta.model_calls or delta.model_tokens or delta.provider_calls:
                try:
                    reservation_id = self._reserve_in_tx(
                        conn,
                        owner_id=run_row["owner_id"],
                        run_row=run_row,
                        task_id=task_row["id"],
                        delta=delta,
                        now=now,
                    )
                except BudgetExceededError:
                    conn.execute(
                        update(research_runs)
                        .where(research_runs.c.id == run_id)
                        .values(status=RunStatus.BUDGET_PAUSED.value, version=research_runs.c.version + 1)
                    )
                    _emit_event(conn, run_id, "run.budget_paused", {"task_id": task_row["id"]}, now)
                    return None

            if run_row["status"] == RunStatus.QUEUED.value:
                conn.execute(
                    update(research_runs)
                    .where(research_runs.c.id == run_id)
                    .values(status=RunStatus.RUNNING.value, version=research_runs.c.version + 1)
                )

            token = secrets.token_hex(24)
            attempt_no = int(task_row["attempt_count"]) + 1
            lease_until = now + timedelta(seconds=lease_seconds)

            conn.execute(
                update(run_tasks)
                .where(run_tasks.c.id == task_row["id"])
                .values(
                    status=TaskStatus.RUNNING.value,
                    attempt_count=attempt_no,
                    lease_token=token,
                    lease_until=lease_until,
                )
            )
            conn.execute(
                insert(task_attempts).values(
                    task_id=task_row["id"],
                    attempt_no=attempt_no,
                    lease_token=token,
                    provider=provider,
                    model=model,
                    started_at=now,
                    request_hash=task_row["input_sha256"],
                )
            )
            _emit_event(
                conn,
                run_id,
                "task.claimed",
                {"task_id": task_row["id"], "task_type": task_row["task_type"], "attempt": attempt_no},
                now,
            )
            return TaskLease(
                task_id=task_row["id"],
                run_id=run_id,
                owner_id=run_row["owner_id"],
                task_type=task_row["task_type"],
                candidate_id=task_row["candidate_id"],
                attempt_no=attempt_no,
                lease_token=token,
                lease_until=lease_until,
                reservation_id=reservation_id,
            )

    def heartbeat(self, lease: TaskLease, now: datetime, extend_seconds: int = 60) -> bool:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, lease.run_id)
            if run_row is None or RunStatus(run_row["status"]) not in ADMISSIBLE_RUN_STATES:
                return False
            res = conn.execute(
                update(run_tasks)
                .where(
                    run_tasks.c.id == lease.task_id,
                    run_tasks.c.status == TaskStatus.RUNNING.value,
                    run_tasks.c.lease_token == lease.lease_token,
                )
                .values(lease_until=now + timedelta(seconds=extend_seconds))
            )
            return res.rowcount == 1

    def complete_task_in_tx(
        self,
        conn: Connection,
        lease: TaskLease,
        *,
        now: datetime,
        result_artifact_id: str | None = None,
        actual_usage: BudgetDelta | None = None,
    ) -> None:
        """Verify run + lease fence and mark task SUCCEEDED inside an existing transaction."""
        run_row = _lock_run(conn, lease.run_id)
        if (
            run_row is None
            or RunStatus(run_row["status"]) in (RunStatus.CANCELLING, RunStatus.CANCELLED)
            or RunStatus(run_row["status"]) in TERMINAL_RUN_STATES
        ):
            raise StaleFenceError("Run cancelled, terminal, or missing; discarding stale worker result")

        task_row = (
            conn.execute(select(run_tasks).where(run_tasks.c.id == lease.task_id).with_for_update())
            .mappings()
            .one_or_none()
        )
        if (
            task_row is None
            or task_row["status"] != TaskStatus.RUNNING.value
            or task_row["lease_token"] != lease.lease_token
        ):
            raise StaleFenceError(f"Stale lease token for task {lease.task_id}")

        conn.execute(
            update(run_tasks)
            .where(run_tasks.c.id == lease.task_id)
            .values(
                status=TaskStatus.SUCCEEDED.value,
                lease_token=None,
                lease_until=None,
                result_artifact_id=result_artifact_id,
            )
        )
        usage_dict = (
            {
                "model_calls": actual_usage.model_calls,
                "model_tokens": actual_usage.model_tokens,
                "provider_calls": actual_usage.provider_calls,
            }
            if actual_usage
            else None
        )
        conn.execute(
            update(task_attempts)
            .where(task_attempts.c.lease_token == lease.lease_token)
            .values(finished_at=now, usage=usage_dict)
        )
        if lease.reservation_id is not None:
            vals: dict[str, Any] = {"status": "COMMITTED", "updated_at": now}
            if actual_usage is not None:
                vals.update(
                    model_calls=actual_usage.model_calls,
                    model_tokens=actual_usage.model_tokens,
                    provider_calls=actual_usage.provider_calls,
                )
            conn.execute(
                update(budget_reservations).where(budget_reservations.c.id == lease.reservation_id).values(**vals)
            )

        self._promote_dependents(conn, lease.run_id, lease.task_id)
        _emit_event(
            conn,
            lease.run_id,
            "task.succeeded",
            {"task_id": lease.task_id, "attempt": lease.attempt_no, "artifact_id": result_artifact_id},
            now,
        )

    def complete_task(
        self,
        lease: TaskLease,
        *,
        now: datetime,
        result_artifact_id: str | None = None,
        actual_usage: BudgetDelta | None = None,
    ) -> None:
        with self.engine.begin() as conn:
            self.complete_task_in_tx(
                conn,
                lease,
                now=now,
                result_artifact_id=result_artifact_id,
                actual_usage=actual_usage,
            )

    def fail_task(
        self,
        lease: TaskLease,
        *,
        error_code: str,
        error_message: str,
        retryable: bool,
        now: datetime,
        backoff_seconds: int = 5,
    ) -> TaskStatus:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, lease.run_id)
            if run_row is None or RunStatus(run_row["status"]) in (RunStatus.CANCELLING, RunStatus.CANCELLED):
                raise StaleFenceError("Run cancelled or missing; discarding failure write")

            task_row = (
                conn.execute(select(run_tasks).where(run_tasks.c.id == lease.task_id).with_for_update())
                .mappings()
                .one_or_none()
            )
            if (
                task_row is None
                or task_row["status"] != TaskStatus.RUNNING.value
                or task_row["lease_token"] != lease.lease_token
            ):
                raise StaleFenceError(f"Stale lease token for task {lease.task_id}")

            can_retry = retryable and int(task_row["attempt_count"]) < int(task_row["attempt_limit"])
            new_status = TaskStatus.RETRY_WAIT if can_retry else TaskStatus.FAILED
            next_time = now + timedelta(seconds=backoff_seconds * int(task_row["attempt_count"])) if can_retry else now
            conn.execute(
                update(run_tasks)
                .where(run_tasks.c.id == lease.task_id)
                .values(
                    status=new_status.value,
                    lease_token=None,
                    lease_until=None,
                    available_at=next_time,
                    last_error={"code": error_code, "message": error_message},
                )
            )
            conn.execute(
                update(task_attempts)
                .where(task_attempts.c.lease_token == lease.lease_token)
                .values(finished_at=now, error_code=error_code)
            )
            if lease.reservation_id is not None:
                conn.execute(
                    update(budget_reservations)
                    .where(budget_reservations.c.id == lease.reservation_id)
                    .values(status="RELEASED", updated_at=now)
                )
            _emit_event(
                conn,
                lease.run_id,
                "task.failed",
                {"task_id": lease.task_id, "error_code": error_code, "status": new_status.value},
                now,
            )
            if new_status == TaskStatus.FAILED and task_row["task_type"] == "investigate":
                self._promote_dependents_allow_failed_investigate(conn, lease.run_id, lease.task_id)
            return new_status

    def _promote_dependents_allow_failed_investigate(self, conn: Connection, run_id: str, failed_task_id: str) -> None:
        """Promote `allocate` to READY when an `investigate` predecessor permanently FAILED so a PARTIAL report can publish."""
        dependent_ids = [
            r[0]
            for r in conn.execute(
                select(task_dependencies.c.task_id).where(
                    task_dependencies.c.run_id == run_id,
                    task_dependencies.c.predecessor_id == failed_task_id,
                )
            ).all()
        ]
        for dep_id in dependent_ids:
            pred_rows = conn.execute(
                select(run_tasks.c.task_type, run_tasks.c.status)
                .select_from(task_dependencies)
                .join(
                    run_tasks,
                    and_(
                        task_dependencies.c.run_id == run_tasks.c.run_id,
                        task_dependencies.c.predecessor_id == run_tasks.c.id,
                    ),
                )
                .where(
                    task_dependencies.c.run_id == run_id,
                    task_dependencies.c.task_id == dep_id,
                )
            ).all()
            if all(
                st == TaskStatus.SUCCEEDED.value or (tt == "investigate" and st == TaskStatus.FAILED.value)
                for tt, st in pred_rows
            ):
                conn.execute(
                    update(run_tasks)
                    .where(
                        run_tasks.c.id == dep_id,
                        run_tasks.c.status == TaskStatus.PENDING.value,
                    )
                    .values(status=TaskStatus.READY.value)
                )

    def reclaim_expired_leases(self, run_id: str, now: datetime) -> list[str]:
        """Reclaim expired RUNNING tasks strictly under run-then-task lock order."""
        reclaimed: list[str] = []
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id)
            if run_row is None:
                return []
            expired_rows = (
                conn.execute(
                    select(run_tasks)
                    .where(
                        run_tasks.c.run_id == run_id,
                        run_tasks.c.status == TaskStatus.RUNNING.value,
                        run_tasks.c.lease_until < now,
                    )
                    .with_for_update()
                )
                .mappings()
                .all()
            )
            for row in expired_rows:
                new_status = (
                    TaskStatus.RETRY_WAIT
                    if int(row["attempt_count"]) < int(row["attempt_limit"])
                    else TaskStatus.FAILED
                )
                conn.execute(
                    update(run_tasks)
                    .where(run_tasks.c.id == row["id"])
                    .values(
                        status=new_status.value,
                        lease_token=None,
                        lease_until=None,
                        available_at=now,
                        last_error={"code": "LEASE_EXPIRED", "message": "Worker lease expired and reclaimed"},
                    )
                )
                if row["lease_token"]:
                    conn.execute(
                        update(task_attempts)
                        .where(task_attempts.c.lease_token == row["lease_token"])
                        .values(finished_at=now, error_code="LEASE_EXPIRED")
                    )
                conn.execute(
                    update(budget_reservations)
                    .where(
                        budget_reservations.c.task_id == row["id"],
                        budget_reservations.c.status == "RESERVED",
                    )
                    .values(status="RELEASED", updated_at=now)
                )
                _emit_event(
                    conn,
                    run_id,
                    "task.reclaimed",
                    {"task_id": row["id"], "status": new_status.value},
                    now,
                )
                if new_status == TaskStatus.FAILED and row["task_type"] == "investigate":
                    self._promote_dependents_allow_failed_investigate(conn, run_id, row["id"])
                reclaimed.append(row["id"])
        return reclaimed

    def request_pause(self, *, owner_id: str, run_id: str, expected_version: int, now: datetime) -> dict[str, Any]:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id, owner_id=owner_id)
            if run_row is None:
                raise KeyError("Run not found")
            if int(run_row["version"]) != expected_version:
                raise RunVersionConflictError("Run version conflict")
            current = RunStatus(run_row["status"])
            validate_transition(current, RunStatus.PAUSED)
            new_ver = expected_version + 1
            conn.execute(
                update(research_runs)
                .where(research_runs.c.id == run_id)
                .values(status=RunStatus.PAUSED.value, version=new_ver, updated_at=now)
            )
            _emit_event(conn, run_id, "run.paused", {"version": new_ver}, now)
            return {**run_row, "status": RunStatus.PAUSED.value, "version": new_ver}

    def resume_run(self, *, owner_id: str, run_id: str, expected_version: int, now: datetime) -> dict[str, Any]:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id, owner_id=owner_id)
            if run_row is None:
                raise KeyError("Run not found")
            if int(run_row["version"]) != expected_version:
                raise RunVersionConflictError("Run version conflict")
            current = RunStatus(run_row["status"])
            if current not in RESUMABLE_RUN_STATES:
                raise ValueError(f"Run in state {current.value} cannot be resumed")
            validate_transition(current, RunStatus.QUEUED)
            new_ver = expected_version + 1
            conn.execute(
                update(research_runs)
                .where(research_runs.c.id == run_id)
                .values(status=RunStatus.QUEUED.value, version=new_ver, updated_at=now)
            )
            _emit_event(conn, run_id, "run.resumed", {"version": new_ver}, now)
            return {**run_row, "status": RunStatus.QUEUED.value, "version": new_ver}

    def request_cancel(self, *, owner_id: str, run_id: str, expected_version: int, now: datetime) -> dict[str, Any]:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id, owner_id=owner_id)
            if run_row is None:
                raise KeyError("Run not found")
            if int(run_row["version"]) != expected_version:
                raise RunVersionConflictError("Run version conflict")
            current = RunStatus(run_row["status"])
            if current in TERMINAL_RUN_STATES:
                raise ValueError(f"Run already terminal: {current.value}")
            new_ver = expected_version + 1
            conn.execute(
                update(research_runs)
                .where(research_runs.c.id == run_id)
                .values(status=RunStatus.CANCELLED.value, version=new_ver, updated_at=now)
            )
            conn.execute(
                update(run_tasks)
                .where(
                    run_tasks.c.run_id == run_id,
                    run_tasks.c.status.in_(
                        (
                            TaskStatus.PENDING.value,
                            TaskStatus.READY.value,
                            TaskStatus.RETRY_WAIT.value,
                            TaskStatus.RUNNING.value,
                        )
                    ),
                )
                .values(status=TaskStatus.CANCELLED.value, lease_token=None, lease_until=None)
            )
            _emit_event(conn, run_id, "run.cancelled", {"version": new_ver}, now)
            return {**run_row, "status": RunStatus.CANCELLED.value, "version": new_ver}

    def advance_stage(self, *, run_id: str, stage: Stage, now: datetime) -> None:
        with self.engine.begin() as conn:
            run_row = _lock_run(conn, run_id)
            if run_row is None or RunStatus(run_row["status"]) in TERMINAL_RUN_STATES:
                return
            conn.execute(
                update(research_runs).where(research_runs.c.id == run_id).values(phase=stage.value, updated_at=now)
            )
            _emit_event(conn, run_id, "stage.changed", {"stage": stage.value}, now)
