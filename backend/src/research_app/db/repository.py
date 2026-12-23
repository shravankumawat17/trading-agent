"""Small G0 PostgreSQL persistence adapter. The full scheduler belongs to C1."""

from datetime import datetime
from typing import Any

from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import RowMapping

from .schema import research_runs, run_events, sessions, users


def _session(row: RowMapping) -> dict[str, Any]:
    return {"id": row["id"], "title": row["title"], "created_at": row["created_at"]}


def _run(row: RowMapping) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "request": row["input_json"],
        "status": row["status"],
        "stage": row["phase"],
        "version": row["version"],
        "synthetic": row["synthetic"],
    }


class FoundationRepository:
    """Owner-scoped run admission, fixture lifecycle and event reads."""

    def __init__(self, database_url: str) -> None:
        self.engine = create_engine(database_url)
        if self.engine.dialect.name != "postgresql":
            self.engine.dispose()
            raise ValueError("FoundationRepository requires PostgreSQL")

    def close(self) -> None:
        self.engine.dispose()

    def ensure_owner(self, owner_id: str, now: datetime) -> None:
        with self.engine.begin() as conn:
            conn.execute(pg_insert(users).values(id=owner_id, created_at=now).on_conflict_do_nothing())

    def create_session(self, *, owner_id: str, session_id: str, title: str, now: datetime) -> dict[str, Any]:
        with self.engine.begin() as conn:
            row = (
                conn.execute(
                    insert(sessions)
                    .values(
                        id=session_id,
                        owner_id=owner_id,
                        title=title,
                        created_at=now,
                        last_activity_at=now,
                    )
                    .returning(sessions)
                )
                .mappings()
                .one()
            )
        return _session(row)

    def list_sessions(self, owner_id: str) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(sessions)
                    .where(sessions.c.owner_id == owner_id)
                    .order_by(sessions.c.created_at, sessions.c.id)
                )
                .mappings()
                .all()
            )
        return [_session(row) for row in rows]

    def create_run(
        self,
        *,
        owner_id: str,
        session_id: str,
        run_id: str,
        request: dict,
        input_hash: str,
        cutoff: datetime,
        now: datetime,
        policy_version: str = "1",
    ) -> dict[str, Any]:
        with self.engine.begin() as conn:
            row = (
                conn.execute(
                    insert(research_runs)
                    .values(
                        id=run_id,
                        owner_id=owner_id,
                        session_id=session_id,
                        input_json=request,
                        parent_run_id=request.get("parent_run_id"),
                        input_hash=input_hash,
                        cutoff_ts=cutoff,
                        policy_version=policy_version,
                        status="QUEUED",
                        phase="ADMIT",
                        budget=request.get("budget", {}),
                        created_at=now,
                        updated_at=now,
                    )
                    .returning(research_runs)
                )
                .mappings()
                .one()
            )
        return _run(row)

    def get_run(self, owner_id: str, run_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(research_runs).where(
                        research_runs.c.id == run_id,
                        research_runs.c.owner_id == owner_id,
                    )
                )
                .mappings()
                .one_or_none()
            )
        return _run(row) if row is not None else None

    def update_run(
        self, *, owner_id: str, run_id: str, status: str, stage: str, expected_version: int, now: datetime
    ) -> dict[str, Any] | None:
        """A version compare-and-set for fixture runs; transition policy belongs to C1."""
        with self.engine.begin() as conn:
            row = (
                conn.execute(
                    update(research_runs)
                    .where(
                        research_runs.c.id == run_id,
                        research_runs.c.owner_id == owner_id,
                        research_runs.c.version == expected_version,
                    )
                    .values(status=status, phase=stage, version=expected_version + 1, updated_at=now)
                    .returning(research_runs)
                )
                .mappings()
                .one_or_none()
            )
        return _run(row) if row is not None else None

    def append_event(
        self, *, owner_id: str, run_id: str, event_type: str, payload: dict, now: datetime
    ) -> dict[str, Any]:
        with self.engine.begin() as conn:
            seq = conn.execute(
                update(research_runs)
                .where(
                    research_runs.c.id == run_id,
                    research_runs.c.owner_id == owner_id,
                )
                .values(event_seq=research_runs.c.event_seq + 1)
                .returning(research_runs.c.event_seq)
            ).scalar_one_or_none()
            if seq is None:
                raise KeyError("Run not found")
            row = (
                conn.execute(
                    insert(run_events)
                    .values(
                        run_id=run_id,
                        seq=seq,
                        event_type=event_type,
                        payload=payload,
                        committed_at=now,
                    )
                    .returning(run_events)
                )
                .mappings()
                .one()
            )
        return dict(row)

    def events_after(self, owner_id: str, run_id: str, after: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        if after < 0 or not 1 <= limit <= 1000:
            raise ValueError("Invalid event cursor or limit")
        with self.engine.connect() as conn:
            rows = (
                conn.execute(
                    select(run_events)
                    .join(
                        research_runs,
                        run_events.c.run_id == research_runs.c.id,
                    )
                    .where(
                        run_events.c.run_id == run_id, research_runs.c.owner_id == owner_id, run_events.c.seq > after
                    )
                    .order_by(run_events.c.seq)
                    .limit(limit)
                )
                .mappings()
                .all()
            )
        return [dict(row) for row in rows]
