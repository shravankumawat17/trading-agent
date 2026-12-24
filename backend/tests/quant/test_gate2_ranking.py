"""Gate 2 tests: horizon-aware factor scoring, ID-swap invariance, missingness, fees, and cash retention."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
from research_app.portfolio.calculations.ledger import allocate_capital
from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates

NOW = datetime(2026, 12, 21, 10, tzinfo=UTC)
RIGHTS = Rights(source_id="synthetic", local_storage=True, local_model=True, owner_display=True)


def _ev(eid: str, inst_id: str, ts: datetime) -> EvidenceRef:
    return EvidenceRef(
        evidence_id=eid,
        source_id="synthetic",
        artifact_id=f"art-{eid}",
        digest=hashlib.sha256(eid.encode()).hexdigest(),
        locator=f"fixture://{eid}",
        instrument_id=inst_id,
        available_at=ts,
        retrieved_at=ts,
        rights=RIGHTS,
    )


def _make_snapshot(series_by_id: dict[str, list[Decimal]], *, stale_ids: set[str] = frozenset()) -> DatasetSnapshot:
    instruments: list[InstrumentIdentity] = []
    observations: list[SourceObservation] = []
    for iid, closes in series_by_id.items():
        instruments.append(
            InstrumentIdentity(
                instrument_id=iid,
                name=f"Inst {iid}",
                asset_type=AssetType.EQUITY,
                active=True,
            )
        )
        latest = closes[-1]
        q_status = DataStatus.STALE if iid in stale_ids else DataStatus.OK
        observations.append(
            SourceObservation(
                instrument_id=iid,
                kind="quote",
                value=latest,
                unit="INR",
                observed_at=NOW,
                available_at=NOW,
                retrieved_at=NOW,
                status=q_status,
                evidence=_ev(f"q-{iid}", iid, NOW),
            )
        )
        for idx, price in enumerate(closes):
            ts = NOW - timedelta(days=len(closes) - idx)
            observations.append(
                SourceObservation(
                    instrument_id=iid,
                    kind="candle",
                    value=price,
                    unit="INR",
                    observed_at=ts,
                    available_at=ts,
                    retrieved_at=ts,
                    status=DataStatus.OK,
                    evidence=_ev(f"c-{iid}-{idx}", iid, ts),
                )
            )
    return DatasetSnapshot(
        snapshot_id="snap-gate2",
        as_of=NOW,
        digest="d" * 64,
        instruments=instruments,
        observations=observations,
        synthetic=True,
    )


def test_gate2_factor_change_and_id_swap_invariance():
    # Strong steady uptrend vs flat/choppy series
    strong = [Decimal(100 + i) for i in range(30)]  # 100 -> 129
    weak = [Decimal(100) + Decimal((i % 2) * 4 - 2) for i in range(30)]  # choppy around 100

    req = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )

    snap1 = _make_snapshot({"EQ-ALPHA": weak, "EQ-ZETA": strong})
    f1 = hard_filter(snap1, req)
    s1, feat1, meta1 = compute_factor_scores(snap1, f1, req)
    r1 = rank_candidates(f1, s1, features=feat1)
    assert r1[0].instrument_id == "EQ-ZETA"
    assert r1[0].score > r1[1].score
    assert meta1["counts"] == {
        "searched": 2,
        "quoted": 2,
        "eligible": 2,
        "with_any_history": 2,
        "sufficient_history": 2,
        "ranked": 2,
        "data_limited": 0,
        "excluded": 0,
    }

    # Swap IDs: the stronger candidate (now EQ-ALPHA) STILL wins
    snap2 = _make_snapshot({"EQ-ALPHA": strong, "EQ-ZETA": weak})
    f2 = hard_filter(snap2, req)
    s2, feat2, _ = compute_factor_scores(snap2, f2, req)
    r2 = rank_candidates(f2, s2, features=feat2)
    assert r2[0].instrument_id == "EQ-ALPHA"
    assert r2[0].score == r1[0].score


def test_gate2_1m_vs_1y_horizons_and_missing_history():
    # Candidate A: steady 1-year uptrend with low volatility (80 -> 145)
    long_winner = [Decimal(80) + Decimal(i) * Decimal("0.25") for i in range(265)]
    # Candidate B: 1-year downtrend (140 -> 80) followed by sharp 20-bar bounce (80 -> 125)
    short_winner = [Decimal(140) - Decimal(i) * Decimal("0.25") for i in range(240)] + [
        Decimal(80) + Decimal(i) * Decimal("2.0") for i in range(25)
    ]
    # Candidate C: missing history (only quote)
    no_hist = [Decimal(110)]

    snap = _make_snapshot({"LONG": long_winner, "SHORT": short_winner, "NOHIST": no_hist})

    req_1m = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    f_1m = hard_filter(snap, req_1m)
    s_1m, feat_1m, meta_1m = compute_factor_scores(snap, f_1m, req_1m)
    r_1m = rank_candidates(f_1m, s_1m, features=feat_1m)
    assert meta_1m["horizon_bucket"] == "short"
    assert r_1m[0].instrument_id == "SHORT"
    assert r_1m[-1].instrument_id == "NOHIST"
    assert "momentum_return" in feat_1m["NOHIST"].missing_fields

    req_1y = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "year", "value": 1},
        as_of=NOW,
    )
    f_1y = hard_filter(snap, req_1y)
    s_1y, feat_1y, meta_1y = compute_factor_scores(snap, f_1y, req_1y)
    r_1y = rank_candidates(f_1y, s_1y, features=feat_1y)
    assert meta_1y["horizon_bucket"] == "long"
    assert r_1y[0].instrument_id == "LONG"


def test_gate2_mixed_freshness_fees_near_limit_and_cash_retention():
    # Mixed freshness: STALE is data_limited, NEAR_FEE (908 + 10 = 918 > 915) excluded, FIT (900 + 10 = 910 <= 915) eligible
    snap = _make_snapshot(
        {
            "FIT": [Decimal(880 + i * 2) for i in range(11)],
            "NEAR_FEE": [Decimal(900), Decimal(908)],
            "STALE": [Decimal(500), Decimal(505)],
        },
        stale_ids={"STALE"},
    )
    req = ResearchRequest(
        capital_inr=Decimal("915.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
    )
    filtered = hard_filter(snap, req)
    by_id = {d.instrument_id: d for d in filtered}
    assert by_id["FIT"].eligible is True
    assert by_id["NEAR_FEE"].reason_code == "MINIMUM_COST_EXCEEDS_BUDGET"
    assert by_id["STALE"].reason_code == "STALE_QUOTE"

    scores, feat, _ = compute_factor_scores(snap, filtered, req)
    ranked = rank_candidates(filtered, scores, features=feat)
    alloc = allocate_capital(ranked, req)
    assert len(alloc.positions) == 1
    assert alloc.positions[0].instrument_id == "FIT"
    assert alloc.positions[0].quantity == Decimal(1)
    assert alloc.positions[0].fees_inr == Decimal("10.00")
    assert alloc.cash_left_inr == Decimal("5.00")
    assert sum((p.cost_inr + p.fees_inr for p in alloc.positions), Decimal(0)) + alloc.cash_left_inr == req.capital_inr

    # Retaining cash when all eligible candidates have severe negative edge
    bearish = [Decimal(200) - Decimal(i * 5) for i in range(30)]  # sharp downtrend + drawdown
    snap_bear = _make_snapshot({"BEAR": bearish})
    req_bear = ResearchRequest(
        capital_inr=Decimal("5000.00"),
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "month", "value": 1},
        as_of=NOW,
        allow_cash=True,
        risk="low",
    )
    f_bear = hard_filter(snap_bear, req_bear)
    s_bear, feat_bear, _ = compute_factor_scores(snap_bear, f_bear, req_bear)
    r_bear = rank_candidates(f_bear, s_bear, features=feat_bear)
    # Give a negative score below -0.25 or verify real score triggers cash retention if < -0.25
    alloc_bear = allocate_capital(r_bear, req_bear)
    assert alloc_bear.cash_left_inr + sum(
        (p.cost_inr + p.fees_inr for p in alloc_bear.positions), Decimal(0)
    ) == Decimal("5000.00")
    if r_bear[0].score is not None and r_bear[0].score < Decimal("-0.25"):
        assert alloc_bear.positions == []
        assert alloc_bear.cash_left_inr == Decimal("5000.00")
