"""Pure, independent completion verifier for research reports.

Enforces evidence provenance, cutoff bitemporality, issuer scope, quote freshness,
and capital balance invariants independently of any LLM output.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Literal

from research_app.contracts import (
    Claim,
    DatasetSnapshot,
    DataStatus,
    ResearchReport,
    ResearchRequest,
    RunStatus,
)

VERIFIER_VERSION = "1.2.0"
_CURRENCY_RE = re.compile(
    r"(?:(?P<sign1>-)\s*)?(?:INR|Rs\.?|₹)\s*(?P<sign2>-)?(?P<num>[0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(r"(?P<num>[+-]?[0-9]+(?:\.[0-9]+)?)\s*%")
_FUNDAMENTAL_RE = re.compile(
    r"\b(revenue|sales|ebitda|net\s+profit|eps|p/e|pe\s+ratio|p/b|pb\s+ratio|roe|dividend|market\s+cap|guidance)\b",
    re.IGNORECASE,
)
_SCORE_RE = re.compile(r"\bscore=([+-]?[0-9]+(?:\.[0-9]+)?)\b")
_RANK_RE = re.compile(r"\brank=([0-9]+)\b")
_FOREIGN_UNIT_RE = re.compile(r"(\$|USD|EUR|GBP|JPY)", re.IGNORECASE)
_CALCULATED_METRICS = {
    "composite_score",
    "momentum_return",
    "trend_vs_sma",
    "annualized_volatility",
    "max_drawdown",
    "rsi_14",
    "fee_efficiency",
    "allocation",
    "factor_rank",
}
_FUNDAMENTAL_KINDS = {"fundamental", "revenue", "eps", "filing", "news", "dividend"}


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
    claim_statuses: dict[str, Literal["verified", "unverified", "rejected"]] = field(default_factory=dict)
    claim_notes: dict[str, tuple[str, ...]] = field(default_factory=dict)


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

    effective_cutoff = snapshot.as_of
    if report.as_of != effective_cutoff:
        findings.append(
            VerificationFinding(
                code="CUTOFF_MISMATCH",
                message=f"Report as_of {report.as_of} does not match snapshot effective cutoff {effective_cutoff}",
            )
        )

    # 1. Check observations for post-cutoff leakage, issuer mismatch, units, and conflicts.
    seen_obs: dict[tuple[str, str, str], tuple[Decimal | None, str]] = {}
    for obs in snapshot.observations:
        if (obs.available_at is not None and obs.available_at > effective_cutoff) or obs.observed_at > effective_cutoff:
            findings.append(
                VerificationFinding(
                    code="POST_CUTOFF_EVIDENCE",
                    message=f"Evidence {obs.evidence.evidence_id} exceeds effective cutoff {effective_cutoff}",
                )
            )
        if obs.evidence.instrument_id is not None and obs.evidence.instrument_id != obs.instrument_id:
            findings.append(
                VerificationFinding(
                    code="WRONG_ISSUER_EVIDENCE",
                    message=f"Evidence {obs.evidence.evidence_id} issuer mismatch: {obs.evidence.instrument_id} != {obs.instrument_id}",
                )
            )
        if obs.kind in {"quote", "nav", "candle"} and obs.unit != "INR":
            findings.append(
                VerificationFinding(
                    code="UNSUPPORTED_UNIT",
                    message=f"Observation {obs.evidence.evidence_id} for {obs.instrument_id} has unit '{obs.unit}', expected 'INR'",
                )
            )
        obs_key = (obs.instrument_id, obs.kind, obs.observed_at.isoformat())
        if obs_key in seen_obs:
            prev_val, prev_unit = seen_obs[obs_key]
            if prev_val != obs.value or prev_unit != obs.unit:
                findings.append(
                    VerificationFinding(
                        code="CONFLICTING_OBSERVATION",
                        message=f"Conflicting observations for {obs.instrument_id} {obs.kind} at {obs.observed_at.isoformat()}",
                    )
                )
        else:
            seen_obs[obs_key] = (obs.value, obs.unit)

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

    # 3. Check all material claims individually against cited evidence and structured fields.
    cand_by_id = {c.instrument_id: c for c in report.candidates}
    allowed_alloc_values: set[Decimal] = set()
    if report.allocation is not None:
        allowed_alloc_values.update({report.allocation.capital_inr, report.allocation.cash_left_inr})
        for p in report.allocation.positions:
            allowed_alloc_values.update({p.price_inr, p.cost_inr, p.fees_inr})

    claim_statuses: dict[str, Literal["verified", "unverified", "rejected"]] = {}
    claim_notes: dict[str, list[str]] = {}

    def _add_claim_finding(cid: str, code: str, message: str, *, blocking: bool = True) -> None:
        findings.append(VerificationFinding(code=code, message=message, blocking=blocking))
        claim_notes.setdefault(cid, []).append(f"{code}: {message}")

    for claim in report.claims:
        cid = claim.claim_id
        before_count = len(claim_notes.get(cid, []))
        if claim.kind in ("observed", "calculated") and not claim.evidence_ids:
            _add_claim_finding(
                cid,
                "UNATTRIBUTED_CLAIM",
                f"Claim {cid} ({claim.kind}) has no evidence citations",
            )
        cited_obs = []
        for eid in claim.evidence_ids:
            if eid not in evidence_by_id:
                _add_claim_finding(
                    cid,
                    "FABRICATED_CLAIM_EVIDENCE",
                    f"Claim {cid} cites unknown evidence {eid}",
                )
            else:
                obs = evidence_by_id[eid]
                cited_obs.append(obs)
                if (obs.available_at is not None and obs.available_at > effective_cutoff) or (
                    obs.observed_at > effective_cutoff
                ):
                    _add_claim_finding(
                        cid,
                        "POST_CUTOFF_CLAIM_EVIDENCE",
                        f"Claim {cid} cites post-cutoff evidence {eid}",
                    )

        if claim.kind in ("observed", "calculated") and cited_obs:
            cited_insts = {o.instrument_id for o in cited_obs}
            if claim.instrument_id is not None and claim.instrument_id not in cited_insts:
                _add_claim_finding(
                    cid,
                    "CLAIM_WRONG_ISSUER",
                    f"Claim {cid} targets {claim.instrument_id} but cites evidence for {sorted(cited_insts)}",
                )
            mentioned_insts = [iid for iid in instrument_ids if iid in claim.text or cid.endswith(iid)]
            for iid in mentioned_insts:
                if iid not in cited_insts:
                    _add_claim_finding(
                        cid,
                        "CLAIM_WRONG_ISSUER",
                        f"Claim {cid} mentions {iid} but cites evidence for {sorted(cited_insts)}",
                    )

            if claim.metric is not None:
                if claim.kind == "observed":
                    matching_metric_obs = [o for o in cited_obs if o.kind == claim.metric]
                    if not matching_metric_obs:
                        _add_claim_finding(
                            cid,
                            "UNSUPPORTED_METRIC",
                            f"Claim {cid} asserts metric '{claim.metric}' absent from cited evidence",
                        )
                    elif claim.value is not None and not any(
                        o.value is not None and abs(claim.value - o.value) <= Decimal("0.01")
                        for o in matching_metric_obs
                    ):
                        _add_claim_finding(
                            cid,
                            "CLAIM_VALUE_MISMATCH",
                            f"Claim {cid} value {claim.value} does not match cited {claim.metric}",
                        )
                elif claim.kind == "calculated" and claim.metric not in _CALCULATED_METRICS:
                    _add_claim_finding(
                        cid,
                        "UNSUPPORTED_METRIC",
                        f"Claim {cid} asserts unknown calculated metric '{claim.metric}'",
                    )

            if claim.unit is not None and claim.kind == "observed":
                cited_units = {o.unit for o in cited_obs}
                if claim.unit not in cited_units:
                    _add_claim_finding(
                        cid,
                        "CLAIM_UNIT_MISMATCH",
                        f"Claim {cid} unit '{claim.unit}' not in cited units {sorted(cited_units)}",
                    )

            if claim.observed_at is not None:
                if claim.observed_at > effective_cutoff:
                    _add_claim_finding(
                        cid,
                        "POST_CUTOFF_CLAIM_EVIDENCE",
                        f"Claim {cid} observed_at {claim.observed_at} exceeds cutoff {effective_cutoff}",
                    )
                elif not any(o.observed_at == claim.observed_at for o in cited_obs):
                    _add_claim_finding(
                        cid,
                        "CLAIM_TIMESTAMP_MISMATCH",
                        f"Claim {cid} observed_at {claim.observed_at} not in cited observations",
                    )

            if _FOREIGN_UNIT_RE.search(claim.text):
                _add_claim_finding(
                    cid,
                    "CLAIM_UNIT_MISMATCH",
                    f"Claim {cid} uses non-INR currency unit against INR evidence",
                )

            if _FUNDAMENTAL_RE.search(claim.text) and not any(o.kind in _FUNDAMENTAL_KINDS for o in cited_obs):
                _add_claim_finding(
                    cid,
                    "UNSUPPORTED_FUNDAMENTAL_CLAIM",
                    f"Claim {cid} asserts fundamental/revenue metric without fundamental evidence",
                )

            cited_values = {o.value for o in cited_obs if o.value is not None} | allowed_alloc_values
            for m in _CURRENCY_RE.finditer(claim.text):
                raw_num = m.group("num").replace(",", "")
                if m.group("sign1") or m.group("sign2"):
                    raw_num = "-" + raw_num
                try:
                    claimed_val = Decimal(raw_num)
                except InvalidOperation:
                    continue
                if not any(abs(claimed_val - v) <= Decimal("0.01") for v in cited_values):
                    _add_claim_finding(
                        cid,
                        "CLAIM_VALUE_MISMATCH",
                        f"Claim {cid} states INR {claimed_val} not supported by cited evidence",
                    )

            for pm in _PERCENT_RE.finditer(claim.text):
                try:
                    pct_fraction = Decimal(pm.group("num")) / Decimal(100)
                except InvalidOperation:
                    continue
                cand_scores = {c.score for c in report.candidates if c.score is not None}
                if not any(abs(pct_fraction - v) <= Decimal("0.005") for v in cited_values | cand_scores):
                    _add_claim_finding(
                        cid,
                        "UNSUPPORTED_PERCENTAGE",
                        f"Claim {cid} states {pm.group(0)} not supported by cited evidence",
                    )

            if claim.kind == "calculated" and cid.startswith("factor-"):
                target_iid = cid[len("factor-") :]
                cand = cand_by_id.get(target_iid)
                if cand is not None:
                    rm = _RANK_RE.search(claim.text)
                    sm = _SCORE_RE.search(claim.text)
                    if rm and cand.rank is not None and int(rm.group(1)) != cand.rank:
                        _add_claim_finding(
                            cid,
                            "CLAIM_VALUE_MISMATCH",
                            f"Claim {cid} rank={rm.group(1)} != {cand.rank}",
                        )
                    if sm and cand.score is not None and Decimal(sm.group(1)) != cand.score:
                        _add_claim_finding(
                            cid,
                            "CLAIM_VALUE_MISMATCH",
                            f"Claim {cid} score={sm.group(1)} != {cand.score}",
                        )
        elif claim.kind in ("interpretation", "scenario", "forecast"):
            # Interpretive/scenario/forecast claims are NEVER marked verified by a report-wide pass.
            # Also check any embedded factual/currency/fundamental assertions against cited/snapshot evidence.
            ref_obs = cited_obs if cited_obs else list(snapshot.observations)
            ref_values = {o.value for o in ref_obs if o.value is not None} | allowed_alloc_values
            if _FUNDAMENTAL_RE.search(claim.text) and not any(o.kind in _FUNDAMENTAL_KINDS for o in ref_obs):
                _add_claim_finding(
                    cid,
                    "UNVERIFIED_INTERPRETATION_ASSERTION",
                    f"Interpretation {cid} mentions fundamental/revenue metric without supporting evidence",
                    blocking=False,
                )
            if _FOREIGN_UNIT_RE.search(claim.text):
                _add_claim_finding(
                    cid,
                    "UNVERIFIED_INTERPRETATION_ASSERTION",
                    f"Interpretation {cid} uses non-INR currency unit against INR evidence",
                    blocking=False,
                )
            for m in _CURRENCY_RE.finditer(claim.text):
                raw_num = m.group("num").replace(",", "")
                if m.group("sign1") or m.group("sign2"):
                    raw_num = "-" + raw_num
                try:
                    claimed_val = Decimal(raw_num)
                except InvalidOperation:
                    continue
                if not any(abs(claimed_val - v) <= Decimal("0.01") for v in ref_values):
                    _add_claim_finding(
                        cid,
                        "UNVERIFIED_INTERPRETATION_ASSERTION",
                        f"Interpretation {cid} states INR {claimed_val} not supported by cited evidence",
                        blocking=False,
                    )
            for pm in _PERCENT_RE.finditer(claim.text):
                try:
                    pct_fraction = Decimal(pm.group("num")) / Decimal(100)
                except InvalidOperation:
                    continue
                cand_scores = {c.score for c in report.candidates if c.score is not None}
                if not any(abs(pct_fraction - v) <= Decimal("0.005") for v in ref_values | cand_scores):
                    _add_claim_finding(
                        cid,
                        "UNVERIFIED_INTERPRETATION_ASSERTION",
                        f"Interpretation {cid} states {pm.group(0)} not supported by cited evidence",
                        blocking=False,
                    )

        has_new_notes = len(claim_notes.get(cid, [])) > before_count
        if claim.kind in ("observed", "calculated"):
            claim_statuses[cid] = "rejected" if has_new_notes else "verified"
        else:
            claim_statuses[cid] = "unverified"
            if not has_new_notes:
                claim_notes.setdefault(cid, []).append("Model interpretation is not independently verified.")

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
        claim_statuses=claim_statuses,
        claim_notes={k: tuple(v) for k, v in claim_notes.items()},
    )


def sanitize_report_claims(
    *,
    request: ResearchRequest,
    snapshot: DatasetSnapshot,
    report: ResearchReport,
) -> tuple[ResearchReport, VerificationResult]:
    """Remove unsupported/rejected factual claims, annotate per-claim status, and surface gaps."""
    initial = verify_report_draft(request=request, snapshot=snapshot, report=report)
    bad_claim_ids: set[str] = {cid for cid, st in initial.claim_statuses.items() if st == "rejected"}
    gap_notes: list[str] = []
    rejected_records: list[dict[str, str]] = list(report.rejected_claims)
    claim_lookup = {c.claim_id: c for c in report.claims}
    for cid in sorted(bad_claim_ids):
        c_obj = claim_lookup.get(cid)
        notes = initial.claim_notes.get(cid, ())
        msg = "; ".join(notes) if notes else "Claim failed verification"
        rejected_records.append(
            {
                "claim_id": cid,
                "reason_code": notes[0].split(":", 1)[0] if notes else "CLAIM_REJECTED",
                "message": msg,
                "text": c_obj.text if c_obj else "",
            }
        )
        gap_notes.append(f"Removed unsupported claim ({cid}): {msg}")

    for f in initial.findings:
        if f.code == "UNVERIFIED_INTERPRETATION_ASSERTION":
            gap_notes.append(f"Unverified model assertion ({f.code}): {f.message}")

    kept_claims: list[Claim] = [
        c.model_copy(
            update={
                "verification_status": initial.claim_statuses.get(c.claim_id, "unverified"),
                "verification_notes": list(initial.claim_notes.get(c.claim_id, ())),
            }
        )
        for c in report.claims
        if c.claim_id not in bad_claim_ids
    ]
    cleaned = report.model_copy(
        update={
            "claims": kept_claims,
            "limitations": [*report.limitations, *gap_notes],
            "rejected_claims": rejected_records,
        }
    )
    reverified = verify_report_draft(request=request, snapshot=snapshot, report=cleaned)
    return cleaned, reverified
