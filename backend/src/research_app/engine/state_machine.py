"""Authoritative finite state machine for durable research runs."""

from __future__ import annotations

from research_app.contracts import RunStatus, Stage

ADMISSIBLE_RUN_STATES: frozenset[RunStatus] = frozenset({RunStatus.QUEUED, RunStatus.RUNNING})
TERMINAL_RUN_STATES: frozenset[RunStatus] = frozenset({RunStatus.COMPLETE, RunStatus.CANCELLED, RunStatus.FAILED})
RESUMABLE_RUN_STATES: frozenset[RunStatus] = frozenset(
    {
        RunStatus.PAUSED,
        RunStatus.BUDGET_PAUSED,
        RunStatus.WAITING_INPUT,
        RunStatus.BLOCKED_DATA,
        RunStatus.PARTIAL,
        RunStatus.WAITING_RETRY,
    }
)

STAGE_ORDER: tuple[Stage, ...] = (
    Stage.ADMIT,
    Stage.PLAN,
    Stage.SNAPSHOT,
    Stage.HARD_FILTER,
    Stage.FEATURE_SCREEN,
    Stage.DEEP_RESEARCH,
    Stage.COMPARE,
    Stage.ALLOCATE,
    Stage.VERIFY,
    Stage.PUBLISH,
)

ALLOWED_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.QUEUED: frozenset(
        {
            RunStatus.RUNNING,
            RunStatus.PAUSING,
            RunStatus.PAUSED,
            RunStatus.CANCELLING,
            RunStatus.CANCELLED,
            RunStatus.FAILED,
        }
    ),
    RunStatus.RUNNING: frozenset(
        {
            RunStatus.RUNNING,
            RunStatus.WAITING_RETRY,
            RunStatus.WAITING_INPUT,
            RunStatus.BLOCKED_DATA,
            RunStatus.PAUSING,
            RunStatus.PAUSED,
            RunStatus.BUDGET_PAUSED,
            RunStatus.CANCELLING,
            RunStatus.CANCELLED,
            RunStatus.FAILED,
            RunStatus.PARTIAL,
            RunStatus.COMPLETE,
        }
    ),
    RunStatus.WAITING_RETRY: frozenset({RunStatus.QUEUED, RunStatus.CANCELLING, RunStatus.CANCELLED, RunStatus.FAILED}),
    RunStatus.WAITING_INPUT: frozenset({RunStatus.QUEUED, RunStatus.CANCELLING, RunStatus.CANCELLED}),
    RunStatus.BLOCKED_DATA: frozenset({RunStatus.QUEUED, RunStatus.PARTIAL, RunStatus.CANCELLING, RunStatus.CANCELLED}),
    RunStatus.PAUSING: frozenset({RunStatus.PAUSED, RunStatus.CANCELLING, RunStatus.CANCELLED}),
    RunStatus.PAUSED: frozenset({RunStatus.QUEUED, RunStatus.CANCELLING, RunStatus.CANCELLED}),
    RunStatus.BUDGET_PAUSED: frozenset(
        {RunStatus.QUEUED, RunStatus.PARTIAL, RunStatus.CANCELLING, RunStatus.CANCELLED}
    ),
    RunStatus.CANCELLING: frozenset({RunStatus.CANCELLED}),
    RunStatus.CANCELLED: frozenset(),
    RunStatus.FAILED: frozenset(),
    RunStatus.PARTIAL: frozenset({RunStatus.QUEUED, RunStatus.CANCELLING, RunStatus.CANCELLED}),
    RunStatus.COMPLETE: frozenset(),
}


class InvalidTransitionError(ValueError):
    """Raised when a requested run state transition violates the FSM."""


def validate_transition(current: RunStatus, target: RunStatus) -> None:
    if target not in ALLOWED_TRANSITIONS.get(current, frozenset()):
        raise InvalidTransitionError(f"Transition {current.value} -> {target.value} is not permitted")


def next_stage(current: Stage) -> Stage | None:
    idx = STAGE_ORDER.index(current)
    if idx + 1 >= len(STAGE_ORDER):
        return None
    return STAGE_ORDER[idx + 1]
