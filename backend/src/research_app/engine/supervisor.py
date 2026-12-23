"""Supervisor delegation, scope validation, and deterministic subagent fan-in.

Max delegation depth is 1; child workers cannot recursively spawn subagents or broaden tools.
"""

from __future__ import annotations

from dataclasses import dataclass

from research_app.contracts import Claim, Delegation, TaskStatus, WorkerResult


class DelegationScopeError(PermissionError):
    """Raised when a delegation or worker result violates scope, depth, or privilege rules."""


@dataclass(frozen=True)
class FanInSummary:
    run_id: str
    worker_count: int
    claims: tuple[Claim, ...]
    evidence_ids: tuple[str, ...]
    missing: tuple[str, ...]
    conflicts: tuple[str, ...]
    needs_repair: bool


def validate_delegation(
    delegation: Delegation,
    *,
    parent_allowed_tools: set[str] | frozenset[str],
    depth: int = 0,
    max_depth: int = 1,
) -> None:
    if depth >= max_depth:
        raise DelegationScopeError(f"Delegation depth {depth + 1} exceeds max_depth={max_depth}")
    if not set(delegation.allowed_tools).issubset(parent_allowed_tools):
        raise DelegationScopeError("Child task cannot broaden allowed_tools beyond parent scope")
    if "delegate" in delegation.allowed_tools:
        raise DelegationScopeError("Child task cannot hold recursive 'delegate' capability")


def deterministic_fan_in(
    *,
    expected_run_id: str,
    allowed_evidence_ids: set[str] | frozenset[str] | None,
    results: list[WorkerResult],
) -> FanInSummary:
    """Order-invariant aggregation of worker results with conflict detection and deduplication."""
    for res in results:
        if res.run_id != expected_run_id:
            raise DelegationScopeError(
                f"WorkerResult for task {res.task_id} belongs to run '{res.run_id}', expected '{expected_run_id}'"
            )

    # Sort canonically by task_id so output is identical regardless of worker completion order.
    ordered = sorted(results, key=lambda r: r.task_id)

    claim_by_id: dict[str, Claim] = {}
    evidence_set: set[str] = set()
    missing_set: set[str] = set()
    conflict_set: set[str] = set()
    claim_texts_by_key: dict[tuple[str, str], str] = {}

    for res in ordered:
        for eid in res.evidence_ids:
            if allowed_evidence_ids is None or eid in allowed_evidence_ids:
                evidence_set.add(eid)
        for m in res.missing:
            missing_set.add(m)
        for c in res.conflicts:
            conflict_set.add(c)
        for claim in res.claims:
            if claim.claim_id in claim_by_id:
                existing = claim_by_id[claim.claim_id]
                if existing.text != claim.text:
                    conflict_set.add(f"CLAIM_CONFLICT:{claim.claim_id}")
            else:
                claim_by_id[claim.claim_id] = claim
            key = (claim.kind, ",".join(sorted(claim.evidence_ids)))
            prev_text = claim_texts_by_key.get(key)
            if prev_text is not None and prev_text != claim.text:
                conflict_set.add(f"EVIDENCE_CLAIM_CONFLICT:{claim.claim_id}")
            else:
                claim_texts_by_key[key] = claim.text

    any_incomplete = any(res.status != TaskStatus.SUCCEEDED for res in ordered)
    needs_repair = bool(missing_set or conflict_set or any_incomplete)

    return FanInSummary(
        run_id=expected_run_id,
        worker_count=len(ordered),
        claims=tuple(claim_by_id[cid] for cid in sorted(claim_by_id)),
        evidence_ids=tuple(sorted(evidence_set)),
        missing=tuple(sorted(missing_set)),
        conflicts=tuple(sorted(conflict_set)),
        needs_repair=needs_repair,
    )
