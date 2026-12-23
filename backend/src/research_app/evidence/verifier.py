"""Pure, independent completion verifier for research reports.

Enforces evidence provenance, cutoff bitemporality, issuer scope, quote freshness,
and capital balance invariants independently of any LLM output.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal

from research_app.contracts import (
    DatasetSnapshot,
    DataStatus,
    ResearchReport,
    ResearchRequest,
    RunStatus,
)

VERIFIER_VERSION = "1.0.0"


@dataclass(frozen=True)
class VerificationFinding:
    code: str
    message: str
    blocking: bool = True


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    findings: tuple[VerificationFinding, ...]
    recommended_status: RunStatus
    verifier_version: str
    report_digest: str


def compute_report_digest(report: ResearchReport) -> str:
    return hashlib.sha256(report.model_dump_json().encode()).hexdigest()


def verify_report_draft(
    *,
    request: ResearchRequest,
    snapshot: DatasetSnapshot,
    report: ResearchReport,
) -> VerificationResult:
    findings: list[VerificationFinding] = []
    evidence_by_id = {obs.evidence.evidence_id: obs for obs in snapshot.observations}
    instrument_ids = {inst.instrument_id for inst in snapshot.instruments}

    # 1. Check observations for post-cutoff leakage.
    for obs in snapshot.observations:
        if obs.available_at is not None and obs.available_at > request.as_of:
            findings.append(
                VerificationFinding(
                    code="POST_CUTOFF_EVIDENCE",
                    message=f"Evidence {obs.evidence.evidence_id} available_at {obs.available_at} exceeds cutoff {request.as_of}",
                )
            )
        if obs.evidence.instrument_id is not None and obs.evidence.instrument_id != obs.instrument_id:
            findings.append(
                VerificationFinding(
                    code="WRONG_ISSUER_EVIDENCE",
                    message=f"Evidence {obs.evidence.evidence_id} issuer mismatch: {obs.evidence.instrument_id} != {obs.instrument_id}",
                )
            )

    # 2. Check eligible candidates do not rely on stale/missing mandatory observations.
    obs_by_inst = {obs.instrument_id: obs for obs in snapshot.observations if obs.kind in {"quote", "nav"}}
    for decision in report.candidates:
        if decision.instrument_id not in instrument_ids:
            findings.append(
                VerificationFinding(
                    code="UNKNOWN_INSTRUMENT",
                    message=f"Candidate {decision.instrument_id} absent from snapshot {snapshot.snapshot_id}",
                )
            )
        for eid in decision.evidence_ids:
            if eid not in evidence_by_id:
                findings.append(
                    VerificationFinding(
                        code="FABRICATED_EVIDENCE",
                        message=f"Candidate {decision.instrument_id} cites unknown evidence {eid}",
                    )
                )
        if decision.eligible:
            obs = obs_by_inst.get(decision.instrument_id)
            if obs is None or obs.status in (
                DataStatus.STALE,
                DataStatus.MISSING,
                DataStatus.ERROR,
                DataStatus.BLOCKED,
            ):
                findings.append(
                    VerificationFinding(
                        code="STALE_OR_MISSING_MANDATORY_QUOTE",
                        message=f"Eligible candidate {decision.instrument_id} lacks fresh valid observation",
                    )
                )

    # 3. Check all material claims cite valid evidence.
    for claim in report.claims:
        if claim.kind in ("observed", "calculated") and not claim.evidence_ids:
            findings.append(
                VerificationFinding(
                    code="UNATTRIBUTED_CLAIM",
                    message=f"Claim {claim.claim_id} ({claim.kind}) has no evidence citations",
                )
            )
        for eid in claim.evidence_ids:
            if eid not in evidence_by_id:
                findings.append(
                    VerificationFinding(
                        code="FABRICATED_CLAIM_EVIDENCE",
                        message=f"Claim {claim.claim_id} cites unknown evidence {eid}",
                    )
                )

    # 4. Verify allocation capital balance and eligibility.
    if report.allocation is not None:
        alloc = report.allocation
        total = alloc.cash_left_inr + sum((p.cost_inr + p.fees_inr for p in alloc.positions), Decimal(0))
        if total != alloc.capital_inr or alloc.capital_inr != request.capital_inr:
            findings.append(
                VerificationFinding(
                    code="ALLOCATION_BALANCE_MISMATCH",
                    message=f"Allocation total {total} does not equal requested capital {request.capital_inr}",
                )
            )
        eligible_ids = {c.instrument_id for c in report.candidates if c.eligible}
        for pos in alloc.positions:
            if pos.instrument_id not in eligible_ids:
                findings.append(
                    VerificationFinding(
                        code="INFEASIBLE_ALLOCATION_POSITION",
                        message=f"Allocated instrument {pos.instrument_id} is not eligible",
                    )
                )

    passed = not any(f.blocking for f in findings)
    recommended = RunStatus.COMPLETE if passed else RunStatus.PARTIAL
    return VerificationResult(
        passed=passed,
        findings=tuple(findings),
        recommended_status=recommended,
        verifier_version=VERIFIER_VERSION,
        report_digest=compute_report_digest(report),
    )
