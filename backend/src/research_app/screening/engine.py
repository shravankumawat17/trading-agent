"""Q3: Deterministic point-in-time hard filter, feature screening, and transparent ranking."""

from __future__ import annotations

from decimal import Decimal

from research_app.contracts import (
    AssetType,
    CandidateDecision,
    DatasetSnapshot,
    DataStatus,
    ResearchRequest,
    Stage,
)

POLICY_VERSION = "screen-v1.0.0"
DEFAULT_BUY_FEE_INR = Decimal("10.00")


def hard_filter(
    snapshot: DatasetSnapshot,
    request: ResearchRequest,
    *,
    buy_fee_inr: Decimal = DEFAULT_BUY_FEE_INR,
) -> list[CandidateDecision]:
    """Apply hard eligibility rules with explicit point-in-time and freshness checks."""
    observations = {obs.instrument_id: obs for obs in snapshot.observations if obs.kind in {"quote", "nav"}}
    excluded_set = set(request.excluded_instruments)
    decisions: list[CandidateDecision] = []

    for inst in sorted(snapshot.instruments, key=lambda i: i.instrument_id):
        obs = observations.get(inst.instrument_id)
        price = obs.value if obs is not None else None
        ev_ids = [obs.evidence.evidence_id] if obs is not None else []

        if inst.asset_type not in request.asset_types:
            status, reason = "excluded", "OUT_OF_SCOPE"
        elif inst.instrument_id in excluded_set:
            status, reason = "excluded", "USER_EXCLUDED"
        elif not inst.active:
            status, reason = "excluded", "NOT_TRADABLE"
        elif obs is None or price is None or obs.status == DataStatus.MISSING:
            status, reason = "data_limited", "MISSING_REQUIRED_QUOTE"
        elif obs.available_at is not None and obs.available_at > request.as_of:
            status, reason = "data_limited", "FUTURE_OBSERVATION_EXCLUDED"
        elif obs.status != DataStatus.OK:
            status, reason = "data_limited", "STALE_QUOTE"
        else:
            if inst.asset_type in (AssetType.MUTUAL_FUND, AssetType.COMMODITY_FUND):
                min_cost = (inst.minimum_purchase_inr or Decimal(100)) + buy_fee_inr
            else:
                min_cost = price * inst.lot_size + buy_fee_inr
            if min_cost > request.capital_inr:
                status, reason = "excluded", "MINIMUM_COST_EXCEEDS_BUDGET"
            else:
                status, reason = "eligible", "ELIGIBLE"

        decisions.append(
            CandidateDecision(
                instrument_id=inst.instrument_id,
                stage=Stage.HARD_FILTER,
                eligible=status == "eligible",
                reason_code=reason,
                status=status,
                price_inr=price,
                evidence_ids=ev_ids,
            )
        )
    return decisions


def rank_candidates(
    decisions: list[CandidateDecision],
    factor_scores: dict[str, Decimal] | None = None,
) -> list[CandidateDecision]:
    """Deterministic ordinal ranking of eligible candidates with stable instrument_id tie-break."""
    scores = factor_scores or {}
    eligible = [d for d in decisions if d.eligible]
    non_eligible = [d for d in decisions if not d.eligible]

    eligible_sorted = sorted(
        eligible,
        key=lambda d: (-scores.get(d.instrument_id, Decimal(0)), d.instrument_id),
    )
    ranked: list[CandidateDecision] = []
    for idx, dec in enumerate(eligible_sorted, start=1):
        ranked.append(
            dec.model_copy(
                update={
                    "stage": Stage.FEATURE_SCREEN,
                    "rank": idx,
                    "score": scores.get(dec.instrument_id, Decimal(0)),
                    "status": "shortlisted",
                }
            )
        )
    ranked.extend(sorted(non_eligible, key=lambda d: d.instrument_id))
    return ranked
