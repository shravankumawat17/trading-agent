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

__all__ = [
    "messages",
    "metadata",
    "research_runs",
    "run_events",
    "run_requirements",
    "run_tasks",
    "sessions",
    "task_attempts",
    "task_dependencies",
    "users",
]
