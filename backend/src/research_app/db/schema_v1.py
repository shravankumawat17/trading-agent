"""Frozen G0 PostgreSQL schema. Future changes require a new migration."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

users = Table(
    "users",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), ForeignKey("users.id"), nullable=False, index=True),
    Column("title", String(200), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("last_activity_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("owner_id", "id", name="uq_sessions_owner_id"),
)
research_runs = Table(
    "research_runs",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("session_id", String(64), nullable=False, index=True),
    Column("parent_run_id", String(64), nullable=True),
    Column("input_json", JSONB, nullable=False),
    Column("input_hash", String(64), nullable=False),
    Column("cutoff_ts", DateTime(timezone=True), nullable=False),
    Column("policy_version", String(40), nullable=False),
    Column("status", String(30), nullable=False),
    Column("phase", String(30), nullable=False),
    Column("version", Integer, server_default="1", nullable=False),
    Column("event_seq", Integer, server_default="0", nullable=False),
    Column("budget", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("terminal_reason", Text, nullable=True),
    Column("synthetic", Boolean, server_default="true", nullable=False),
    UniqueConstraint("owner_id", "id", name="uq_runs_owner_id"),
    ForeignKeyConstraint(["owner_id", "session_id"], ["sessions.owner_id", "sessions.id"]),
    ForeignKeyConstraint(["owner_id", "parent_run_id"], ["research_runs.owner_id", "research_runs.id"]),
    CheckConstraint("version >= 1", name="version_positive"),
    CheckConstraint("event_seq >= 0", name="event_seq_nonnegative"),
    CheckConstraint(
        "status IN ('QUEUED','RUNNING','WAITING_RETRY','WAITING_INPUT','BLOCKED_DATA','PAUSING',"
        "'PAUSED','BUDGET_PAUSED','CANCELLING','CANCELLED','FAILED','PARTIAL','COMPLETE')",
        name="status_enum",
    ),
    CheckConstraint(
        "phase IN ('ADMIT','PLAN','SNAPSHOT','HARD_FILTER','FEATURE_SCREEN','DEEP_RESEARCH',"
        "'COMPARE','ALLOCATE','VERIFY','PUBLISH')",
        name="phase_enum",
    ),
)

messages = Table(
    "messages",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("session_id", String(64), nullable=False),
    Column("ordinal", Integer, nullable=False),
    Column("role", String(30), nullable=False),
    Column("content", JSONB, nullable=False),
    Column("child_run_id", String(64), nullable=True),
    ForeignKeyConstraint(["owner_id", "session_id"], ["sessions.owner_id", "sessions.id"]),
    ForeignKeyConstraint(["owner_id", "child_run_id"], ["research_runs.owner_id", "research_runs.id"]),
    UniqueConstraint("session_id", "ordinal"),
    CheckConstraint("ordinal >= 1", name="ordinal_positive"),
)
run_requirements = Table(
    "run_requirements",
    metadata,
    Column("run_id", String(64), ForeignKey("research_runs.id"), primary_key=True),
    Column("name", String(120), primary_key=True),
    Column("revision", Integer, primary_key=True),
    Column("required", Boolean, nullable=False),
    Column("status", String(40), nullable=False),
    Column("evidence_ids", JSONB, nullable=False),
    Column("reason", Text, nullable=True),
    CheckConstraint("revision >= 1", name="revision_positive"),
)
run_tasks = Table(
    "run_tasks",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("owner_id", String(64), nullable=False),
    Column("run_id", String(64), nullable=False),
    Column("task_type", String(80), nullable=False),
    Column("candidate_id", String(100), nullable=True),
    Column("input_sha256", String(64), nullable=False),
    Column("idempotency_key", String(200), nullable=False),
    Column("status", String(30), nullable=False),
    Column("priority", Integer, nullable=False, server_default="0"),
    Column("attempt_count", Integer, nullable=False, server_default="0"),
    Column("attempt_limit", Integer, nullable=False),
    Column("available_at", DateTime(timezone=True), nullable=False, index=True),
    Column("lease_until", DateTime(timezone=True), nullable=True),
    Column("lease_token", String(128), nullable=True),
    Column("last_error", JSONB, nullable=True),
    Column("result_artifact_id", String(64), nullable=True),
    ForeignKeyConstraint(["owner_id", "run_id"], ["research_runs.owner_id", "research_runs.id"]),
    UniqueConstraint("run_id", "id", name="uq_tasks_run_id"),
    UniqueConstraint("run_id", "idempotency_key", name="uq_tasks_run_key"),
    CheckConstraint("attempt_count >= 0 AND attempt_limit >= 1", name="attempt_bounds"),
    CheckConstraint(
        "status IN ('PENDING','READY','RUNNING','RETRY_WAIT','SUCCEEDED','FAILED','BLOCKED','CANCELLED')",
        name="status_enum",
    ),
)
task_dependencies = Table(
    "task_dependencies",
    metadata,
    Column("run_id", String(64), primary_key=True),
    Column("task_id", String(64), primary_key=True),
    Column("predecessor_id", String(64), primary_key=True),
    Column("condition", String(40), nullable=False),
    ForeignKeyConstraint(["run_id", "task_id"], ["run_tasks.run_id", "run_tasks.id"], name="fk_dependencies_task"),
    ForeignKeyConstraint(
        ["run_id", "predecessor_id"], ["run_tasks.run_id", "run_tasks.id"], name="fk_dependencies_predecessor"
    ),
    CheckConstraint("task_id <> predecessor_id", name="no_self_dependency"),
)
task_attempts = Table(
    "task_attempts",
    metadata,
    Column("task_id", String(64), ForeignKey("run_tasks.id"), primary_key=True),
    Column("attempt_no", Integer, primary_key=True),
    Column("lease_token", String(128), nullable=False, unique=True),
    Column("provider", String(80), nullable=True),
    Column("model", String(80), nullable=True),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("error_code", String(80), nullable=True),
    Column("request_hash", String(64), nullable=False),
    Column("usage", JSONB, nullable=True),
    CheckConstraint("attempt_no >= 1", name="attempt_positive"),
)
run_events = Table(
    "run_events",
    metadata,
    Column("run_id", String(64), ForeignKey("research_runs.id"), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("event_type", String(80), nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("committed_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("seq >= 1", name="seq_positive"),
)
