"""Current SQLAlchemy metadata. Preserve schema_v1 as historical migration input."""

from .schema_v1 import (
    messages,
    metadata,
    research_runs,
    run_events,
    run_requirements,
    run_tasks,
    sessions,
    task_attempts,
    task_dependencies,
    users,
)
from .schema_v2 import (
    budget_reservations,
    claims_table,
    evidence_records,
    portfolio_entries,
    portfolios,
    price_marks,
    report_versions,
    tool_calls,
)
from .schema_v3 import http_idempotency, stage_artifacts

__all__ = [
    "budget_reservations",
    "claims_table",
    "evidence_records",
    "http_idempotency",
    "messages",
    "metadata",
    "portfolio_entries",
    "portfolios",
    "price_marks",
    "report_versions",
    "research_runs",
    "run_events",
    "run_requirements",
    "run_tasks",
    "sessions",
    "stage_artifacts",
    "task_attempts",
    "task_dependencies",
    "tool_calls",
    "users",
]
