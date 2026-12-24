"""9/10 verification tests: eligibility vs rankability, timestamp-aligned PIT evaluation, and coverage counts."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from research_app.contracts import (
    AssetType,
    DatasetSnapshot,
    DataStatus,
    EvidenceRef,
    InstrumentIdentity,
    ResearchRequest,
    Rights,
    SourceObservation,
)
from research_app.evaluations.metrics import evaluate_ranking_walk_forward
from research_app.portfolio.calculations.ledger import allocate_capital
from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
RIGHTS = Rights(source_id="synthetic", local_storage=True, local_model=True, owner_display=True)


def _ev(eid: str, iid: str, ts: datetime = NOW) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=eid,
        source_id="synthetic",
        artifact_id=f"art-{eid}",
        digest=hashlib.sha256(eid.encode()).hexdigest(),
        locator=f"fixture://{eid}",
        instrument_id=iid,
        available_at=ts,
        retrieved_at=ts,
        rights=RIGHTS,
    )


def test_item3_insufficient_history_candidates_are_eligible_but_not_ranked_or_allocated():
    insts = [
        InstrumentIdentity(instrument_id="ONE-BAR", name="One Bar", asset_type=AssetType.EQUITY, active=True),
        InstrumentIdentity(instrument_id="TWO-BAR", name="Two Bar", asset_type=AssetType.EQUITY, active=True),
    ]
    obs: list[SourceObservation] = [
        SourceObservation(
            instrument_id="ONE-BAR",
            kind="quote",
            value=Decimal("500.00"),
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("q1", "ONE-BAR"),
        ),
        SourceObservation(
            instrument_id="TWO-BAR",
            kind="quote",
            value=Decimal("600.00"),
            unit="INR",
            observed_at=NOW,
            available_at=NOW,
            retrieved_at=NOW,
            status=DataStatus.OK,
            evidence=_ev("q2", "TWO-BAR"),
        ),
        SourceObservation(
            instrument_id="ONE-BAR",
            kind="candle",
            value=Decimal("500.00"),
            unit="INR",
            observed_at=NOW - timedelta(days=1),
            available_at=NOW - timedelta(days=1),
            retrieved_at=NOW - timedelta(days=1),
            status=DataStatus.OK,
            evidence=_ev("c1-0", "ONE-BAR", NOW - timedelta(days=1)),
        ),
        SourceObservation(
            instrument_id="TWO-BAR",
            kind="candle",
            value=Decimal("590.00"),
            unit="INR",
            observed_at=NOW - timedelta(days=2),
            available_at=NOW - timedelta(days=2),
            retrieved_at=NOW - timedelta(days=2),
            status=DataStatus.OK,
            evidence=_ev("c2-0", "TWO-BAR", NOW - timedelta(days=2)),
        ),
        SourceObservation(
            instrument_id="TWO-BAR",
            kind="candle",
            value=Decimal("600.00"),
            unit="INR",
            observed_at=NOW - timedelta(days=1),
            available_at=NOW - timedelta(days=1),
            retrieved_at=NOW - timedelta(days=1),
            status=DataStatus.OK,
            evidence=_ev("c2-1", "TWO-BAR", NOW - timedelta(days=1)),
        ),
    ]
    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    snap = DatasetSnapshot(
        snapshot_id="s-i3", as_of=NOW, digest="a" * 64, instruments=insts, observations=obs, synthetic=True
    )
    filtered = hard_filter(snap, req)
    scores, feats, meta = compute_factor_scores(snap, filtered, req)
    decisions = rank_candidates(filtered, scores, features=feats)

    assert meta["coverage_status"] == "insufficient_history"
    assert meta["counts"]["eligible"] == 2
    assert meta["counts"]["with_any_history"] == 2
    assert meta["counts"]["sufficient_history"] == 0
    assert meta["counts"]["ranked"] == 0
    assert all(d.eligible is True for d in decisions)
    assert all(d.rank is None and d.score is None for d in decisions)
    assert all(d.status == "eligible" and d.reason_code == "INSUFFICIENT_HISTORY_FOR_RANKING" for d in decisions)

    # Normal allocation preserves 100% cash when no candidate is rankable!
    alloc = allocate_capital(decisions, req)
    assert alloc.positions == []
    assert alloc.cash_left_inr == Decimal("5000.00")


def test_item4_pit_evaluation_rejects_100day_shifted_and_invalid_series():
    base_dates = [NOW - timedelta(days=30 - i) for i in range(20)]
    shifted_dates = [d - timedelta(days=100) for d in base_dates]

    s1 = [(d, Decimal(100 + i)) for i, d in enumerate(base_dates)]
    s2_shifted = [(d, Decimal(100 + i)) for i, d in enumerate(shifted_dates)]

    # 100-day shifted series MUST be rejected instead of reporting s1's dates!
    with pytest.raises(ValueError, match="Mismatched or insufficient overlapping trading dates"):
        evaluate_ranking_walk_forward({"A": s1, "B": s2_shifted}, train_size=12, test_size=6, embargo=2)

    # Duplicate timestamp rejected
    dup = [(base_dates[0], Decimal(100)), (base_dates[0], Decimal(101))]
    with pytest.raises(ValueError, match="Duplicate timestamp"):
        evaluate_ranking_walk_forward({"A": dup}, train_size=1, test_size=1, embargo=0)

    # Out-of-order timestamp rejected
    ooo = [(base_dates[1], Decimal(100)), (base_dates[0], Decimal(101))]
    with pytest.raises(ValueError, match="Out-of-order timestamp"):
        evaluate_ranking_walk_forward({"A": ooo}, train_size=1, test_size=1, embargo=0)

    # Naive timestamp rejected
    naive = [(datetime(2026, 12, 1, 10, 0), Decimal(100))]
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate_ranking_walk_forward({"A": naive}, train_size=1, test_size=1, embargo=0)
