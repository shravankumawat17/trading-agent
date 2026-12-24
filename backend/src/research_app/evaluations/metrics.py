"""Q5: Point-in-time walk-forward split with purge/embargo and uncalibrated forecast suppression."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class WalkForwardSplit:
    train_indices: tuple[int, ...]
    test_indices: tuple[int, ...]
    purged_indices: tuple[int, ...]


def purged_walk_forward_split(
    n_periods: int,
    *,
    train_size: int,
    test_size: int,
    embargo: int = 1,
) -> WalkForwardSplit:
    """Create a leakage-free temporal split with purge/embargo buffer between train and test."""
    if train_size <= 0 or test_size <= 0 or embargo < 0:
        raise ValueError("Invalid split sizes")
    if train_size + embargo + test_size > n_periods:
        raise ValueError("Insufficient periods for requested purged walk-forward split")
    train_idx = tuple(range(train_size))
    purged_idx = tuple(range(train_size, train_size + embargo))
    test_idx = tuple(range(train_size + embargo, train_size + embargo + test_size))
    return WalkForwardSplit(train_indices=train_idx, test_indices=test_idx, purged_indices=purged_idx)


def hit_rate(returns: list[Decimal]) -> Decimal | None:
    if not returns:
        return None
    wins = sum(1 for r in returns if r > 0)
    return Decimal(wins) / Decimal(len(returns))


def calibrate_probability_gate(
    *,
    out_of_sample_count: int,
    min_required_samples: int = 30,
    raw_probability: Decimal,
) -> Decimal | None:
    """Suppress uncalibrated profit probabilities until sufficient OOS evidence exists."""
    if out_of_sample_count < min_required_samples:
        return None
    return max(Decimal(0), min(Decimal(1), raw_probability))


def evaluate_ranking_walk_forward(
    price_series_by_id: dict[str, list[tuple[datetime, Decimal]]],
    *,
    train_size: int,
    test_size: int,
    embargo: int = 1,
    capital_inr: Decimal = Decimal("5000.00"),
    buy_fee_inr: Decimal = Decimal("10.00"),
    synthetic: bool = True,
) -> dict[str, Any]:
    """Leakage-free point-in-time evaluation of the ranking method against equal-weight and cash baselines.

    Uses `purged_walk_forward_split` so ranking only sees `train_indices` and outcomes are measured
    on `test_indices` after `embargo`. Never claims predictive performance from synthetic data.
    """
    import hashlib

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
    from research_app.screening.engine import compute_factor_scores, hard_filter, rank_candidates

    if not price_series_by_id:
        raise ValueError("price_series_by_id cannot be empty")

    from datetime import UTC

    maps_by_id: dict[str, dict[datetime, Decimal]] = {}
    for iid, pts in price_series_by_id.items():
        if not pts:
            raise ValueError(f"Empty price series for {iid}")
        prev_ts: datetime | None = None
        ts_map: dict[datetime, Decimal] = {}
        for ts, price in pts:
            if ts.tzinfo is None:
                raise ValueError(f"Naive timestamp in {iid}; timezone-aware timestamps required")
            ts_utc = ts.astimezone(UTC)
            if prev_ts is not None:
                if ts_utc == prev_ts:
                    raise ValueError(f"Duplicate timestamp {ts_utc.isoformat()} in {iid}")
                if ts_utc < prev_ts:
                    raise ValueError(f"Out-of-order timestamp {ts_utc.isoformat()} in {iid}")
            if price <= 0:
                raise ValueError(f"Non-positive price in {iid} at {ts_utc.isoformat()}")
            prev_ts = ts_utc
            ts_map[ts_utc] = price
        maps_by_id[iid] = ts_map

    common_timestamps = sorted(set.intersection(*(set(m.keys()) for m in maps_by_id.values())))
    required_len = train_size + embargo + test_size
    if len(common_timestamps) < required_len:
        raise ValueError(
            f"Mismatched or insufficient overlapping trading dates: found {len(common_timestamps)}, need {required_len}"
        )

    split = purged_walk_forward_split(
        len(common_timestamps), train_size=train_size, test_size=test_size, embargo=embargo
    )
    train_start_ts = common_timestamps[split.train_indices[0]]
    train_end_ts = common_timestamps[split.train_indices[-1]]
    test_start_ts = common_timestamps[split.test_indices[0]]
    test_end_ts = common_timestamps[split.test_indices[-1]]

    rights = Rights(source_id="synthetic" if synthetic else "local_authorized", local_storage=True)
    instruments: list[InstrumentIdentity] = []
    observations: list[SourceObservation] = []

    for iid in sorted(price_series_by_id):
        ts_map = maps_by_id[iid]
        instruments.append(InstrumentIdentity(instrument_id=iid, name=iid, asset_type=AssetType.EQUITY, active=True))
        # Only common_timestamps within train_indices are visible at train_end_ts!
        train_pts = [(common_timestamps[i], ts_map[common_timestamps[i]]) for i in split.train_indices]
        q_ts, q_price = train_pts[-1]
        q_ev = EvidenceRef(
            evidence_id=f"eval-q-{iid}",
            source_id=rights.source_id,
            artifact_id=f"eval-{iid}",
            digest=hashlib.sha256(f"{iid}:{q_price}".encode()).hexdigest(),
            locator="eval://quote",
            instrument_id=iid,
            available_at=q_ts,
            retrieved_at=q_ts,
            rights=rights,
        )
        observations.append(
            SourceObservation(
                instrument_id=iid,
                kind="quote",
                value=q_price,
                unit="INR",
                observed_at=q_ts,
                available_at=q_ts,
                retrieved_at=q_ts,
                status=DataStatus.OK,
                evidence=q_ev,
            )
        )
        for idx, (ts, price) in enumerate(train_pts):
            c_ev = EvidenceRef(
                evidence_id=f"eval-c-{iid}-{idx}",
                source_id=rights.source_id,
                artifact_id=f"eval-{iid}-{idx}",
                digest=hashlib.sha256(f"{iid}:{idx}:{price}".encode()).hexdigest(),
                locator="eval://candle",
                instrument_id=iid,
                available_at=ts,
                retrieved_at=ts,
                rights=rights,
            )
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
                    evidence=c_ev,
                )
            )

    req = ResearchRequest(
        capital_inr=capital_inr,
        asset_types=[AssetType.EQUITY],
        horizon={"unit": "trading_session", "value": test_size},
        as_of=train_end_ts,
    )
    snap = DatasetSnapshot(
        snapshot_id="eval-snap",
        as_of=train_end_ts,
        digest="e" * 64,
        instruments=instruments,
        observations=observations,
        synthetic=synthetic,
    )
    filtered = hard_filter(snap, req, buy_fee_inr=buy_fee_inr)
    scores, feats, meta = compute_factor_scores(snap, filtered, req, buy_fee_inr=buy_fee_inr)
    ranked = [c for c in rank_candidates(filtered, scores, features=feats) if c.eligible]

    def _net_return(iid: str) -> Decimal | None:
        ts_map = maps_by_id[iid]
        entry_p = ts_map[test_start_ts]
        exit_p = ts_map[test_end_ts]
        if capital_inr < entry_p + buy_fee_inr or entry_p <= 0:
            return Decimal("0.0000")
        qty = int((capital_inr - buy_fee_inr) // entry_p)
        if qty <= 0:
            return Decimal("0.0000")
        spent = Decimal(qty) * entry_p + buy_fee_inr
        end_val = Decimal(qty) * exit_p + (capital_inr - spent)
        return ((end_val - capital_inr) / capital_inr).quantize(Decimal("0.0001"))

    top_id = ranked[0].instrument_id if ranked else None
    top_ret = _net_return(top_id) if top_id else Decimal("0.0000")

    ew_rets = [r for iid in sorted(price_series_by_id) if (r := _net_return(iid)) is not None]
    ew_avg = (
        (sum(ew_rets, Decimal(0)) / Decimal(len(ew_rets))).quantize(Decimal("0.0001")) if ew_rets else Decimal("0.0000")
    )

    return {
        "evaluation_mode": "single_split",
        "synthetic": synthetic,
        "live_performance_verified": False,
        "sample_size": len(price_series_by_id),
        "common_dates_count": len(common_timestamps),
        "train_window": f"{train_start_ts.date().isoformat()}..{train_end_ts.date().isoformat()}",
        "test_window": f"{test_start_ts.date().isoformat()}..{test_end_ts.date().isoformat()}",
        "embargo_bars": embargo,
        "method_version": meta["weights_version"],
        "coverage_status": meta["coverage_status"],
        "costs_included": f"buy_fee_inr={buy_fee_inr}",
        "costs_excluded": ["brokerage_stt_gst_stamp_duty", "slippage", "exit_fee"],
        "ranked_top_pick": top_id,
        "ranked_net_return": str(top_ret),
        "equal_weight_net_return": str(ew_avg),
        "cash_return": "0.0000",
        "disclaimer": (
            "Synthetic fixture walk-forward evaluation only; does not verify live predictive performance."
            if synthetic
            else "Out-of-sample walk-forward evaluation on local authorized dataset."
        ),
    }
