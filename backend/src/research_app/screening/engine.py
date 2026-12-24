"""Q3: Deterministic point-in-time hard filter, feature screening, and transparent ranking."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from research_app.contracts import (
    AssetType,
    CandidateDecision,
    DatasetSnapshot,
    DataStatus,
    FeatureResult,
    Horizon,
    ResearchRequest,
    Stage,
)
from research_app.quant.indicators import annualized_volatility, max_drawdown, rsi, sma
from research_app.quant.markets import price_returns

POLICY_VERSION = "screen-v1.2.0"
DEFAULT_BUY_FEE_INR = Decimal("10.00")
MIN_HISTORY_BARS_SHORT = 10
MIN_HISTORY_BARS_LONG = 60


@dataclass(frozen=True)
class FactorWeights:
    version: str
    horizon_bucket: str
    momentum: Decimal
    trend: Decimal
    volatility_penalty: Decimal
    drawdown_penalty: Decimal
    fee_efficiency: Decimal


def horizon_days(horizon: Horizon) -> int:
    if horizon.unit == "calendar_day":
        return horizon.value
    if horizon.unit == "trading_session":
        return round(horizon.value * 1.45)
    if horizon.unit == "month":
        return horizon.value * 30
    return horizon.value * 365


def select_factor_weights(request: ResearchRequest) -> FactorWeights:
    days = horizon_days(request.horizon)
    if days <= 45:
        bucket = "short"
        w_mom = Decimal("0.40")
        w_trend = Decimal("0.20")
        w_vol = Decimal("0.20")
        w_dd = Decimal("0.15")
        w_fee = Decimal("0.05")
    else:
        bucket = "long"
        w_mom = Decimal("0.30")
        w_trend = Decimal("0.15")
        w_vol = Decimal("0.25")
        w_dd = Decimal("0.25")
        w_fee = Decimal("0.05")

    if request.risk == "low" or request.objective == "capital_preservation":
        shift = min(Decimal("0.15"), w_mom)
        w_mom -= shift
        w_vol += shift / Decimal(2)
        w_dd += shift / Decimal(2)
    elif request.risk == "high":
        w_mom += Decimal("0.10")
        w_vol -= Decimal("0.05")
        w_dd -= Decimal("0.05")

    version = f"factors-{bucket}-{request.risk}-v1.0.0"
    return FactorWeights(
        version=version,
        horizon_bucket=bucket,
        momentum=w_mom,
        trend=w_trend,
        volatility_penalty=w_vol,
        drawdown_penalty=w_dd,
        fee_efficiency=w_fee,
    )


def _clamp(val: Decimal, lo: Decimal, hi: Decimal) -> Decimal:
    return max(lo, min(hi, val))


def min_history_bars_for_horizon(horizon: Horizon) -> int:
    return MIN_HISTORY_BARS_SHORT if horizon_days(horizon) <= 45 else MIN_HISTORY_BARS_LONG


def compute_factor_scores(
    snapshot: DatasetSnapshot,
    decisions: list[CandidateDecision],
    request: ResearchRequest,
    *,
    buy_fee_inr: Decimal = DEFAULT_BUY_FEE_INR,
) -> tuple[dict[str, Decimal], dict[str, FeatureResult], dict[str, Any]]:
    """Compute horizon-aware, inspectable factor scores from verified snapshot observations.

    Candidates with fewer than `min_history_bars_for_horizon(request.horizon)` valid candles
    are scored under `reduced_coverage_quote_fee_only` and sorted strictly below sufficient-history
    candidates in `rank_candidates`. Scores are deterministic historical descriptors, not return forecasts.
    """
    weights = select_factor_weights(request)
    days = horizon_days(request.horizon)
    min_bars = min_history_bars_for_horizon(request.horizon)
    lookback_bars = 20 if days <= 45 else 252
    sma_window = 20 if days <= 45 else 50
    inst_by_id = {i.instrument_id: i for i in snapshot.instruments}

    scores: dict[str, Decimal] = {}
    features: dict[str, FeatureResult] = {}

    searched = len(snapshot.instruments)
    quoted = len(
        {
            o.instrument_id
            for o in snapshot.observations
            if o.kind in {"quote", "nav"}
            and o.value is not None
            and o.status in {DataStatus.OK, DataStatus.STALE, DataStatus.PARTIAL}
        }
    )
    eligible_count = sum(1 for d in decisions if d.eligible)
    data_limited_count = sum(1 for d in decisions if d.status == "data_limited")
    excluded_count = sum(1 for d in decisions if d.status == "excluded")
    sufficient_history_count = 0
    with_any_history_count = 0
    instrument_coverage: dict[str, dict[str, Any]] = {}

    obs_by_inst: dict[str, list[Any]] = {}
    for o in snapshot.observations:
        obs_by_inst.setdefault(o.instrument_id, []).append(o)

    for inst in snapshot.instruments:
        i_obs = obs_by_inst.get(inst.instrument_id, [])
        q_obs = next((o for o in i_obs if o.kind in {"quote", "nav"}), None)
        c_obs = [o for o in i_obs if o.kind == "candle" and o.value is not None and o.status == DataStatus.OK]
        latest_obs = c_obs[-1] if c_obs else q_obs
        instrument_coverage[inst.instrument_id] = {
            "source_ids": sorted({o.evidence.source_id for o in i_obs}),
            "quote_status": q_obs.status.value if q_obs else "missing",
            "history_bars": len(c_obs),
            "available_at": latest_obs.available_at.isoformat() if latest_obs and latest_obs.available_at else None,
            "retrieved_at": latest_obs.retrieved_at.isoformat() if latest_obs else None,
            "rights": latest_obs.evidence.rights.model_dump(mode="json") if latest_obs else None,
            "rankable": False,
            "missing_inputs": ["fundamentals", "peers", "news_catalysts"],
        }

    for dec in decisions:
        if not dec.eligible:
            continue
        inst = inst_by_id.get(dec.instrument_id)
        if inst is None:
            continue

        candles = sorted(
            (
                o
                for o in snapshot.observations
                if o.instrument_id == dec.instrument_id
                and o.kind == "candle"
                and o.value is not None
                and o.status == DataStatus.OK
                and (o.available_at is None or o.available_at <= snapshot.as_of)
                and o.observed_at <= snapshot.as_of
            ),
            key=lambda o: o.observed_at,
        )
        closes: list[Decimal | None] = [c.value for c in candles if c.value is not None]
        ev_ids = list(dict.fromkeys([*dec.evidence_ids, *(c.evidence.evidence_id for c in candles[-10:])]))
        missing: list[str] = []
        has_sufficient_history = len(closes) >= min_bars
        if len(closes) > 0:
            with_any_history_count += 1
        if has_sufficient_history:
            sufficient_history_count += 1
            if dec.instrument_id in instrument_coverage:
                instrument_coverage[dec.instrument_id]["rankable"] = True
        elif dec.instrument_id in instrument_coverage:
            instrument_coverage[dec.instrument_id]["missing_inputs"].append("sufficient_price_history")

        if has_sufficient_history:
            start_idx = max(0, len(closes) - 1 - lookback_bars)
            start_p = closes[start_idx]
            end_p = closes[-1]
            assert start_p is not None and end_p is not None and start_p > 0
            momentum: Decimal | None = (end_p / start_p) - Decimal(1)

            sma_series = sma(closes, min(sma_window, len(closes)))
            latest_sma = sma_series[-1]
            trend_vs_sma: Decimal | None = (
                ((end_p / latest_sma) - Decimal(1)) if latest_sma and latest_sma > 0 else None
            )

            vol = annualized_volatility(price_returns(closes))
            mdd = max_drawdown(closes)
            rsi_series = rsi(closes, 14)
            latest_rsi = rsi_series[-1]
            if latest_rsi is None:
                missing.append("rsi_14")
            if trend_vs_sma is None:
                missing.append("trend_vs_sma")
        else:
            momentum = None
            trend_vs_sma = None
            vol = None
            mdd = None
            latest_rsi = None
            missing.extend(
                [
                    "insufficient_history_bars",
                    "momentum_return",
                    "trend_vs_sma",
                    "annualized_volatility",
                    "max_drawdown",
                    "rsi_14",
                ]
            )

        price = dec.price_inr or Decimal(0)
        if inst.asset_type in (AssetType.MUTUAL_FUND, AssetType.COMMODITY_FUND):
            min_cost = (inst.minimum_purchase_inr or Decimal(100)) + buy_fee_inr
        else:
            min_cost = price * inst.lot_size + buy_fee_inr
        fee_eff = Decimal(1) - _clamp(buy_fee_inr / max(min_cost, Decimal(1)), Decimal(0), Decimal(1))

        if has_sufficient_history:
            composite = weights.fee_efficiency * fee_eff
            if momentum is not None:
                composite += weights.momentum * _clamp(momentum, Decimal("-0.50"), Decimal("0.50"))
            if trend_vs_sma is not None:
                composite += weights.trend * _clamp(trend_vs_sma, Decimal("-0.30"), Decimal("0.30"))
            if vol is not None:
                composite -= weights.volatility_penalty * _clamp(vol, Decimal(0), Decimal("1.50"))
            if mdd is not None:
                composite += weights.drawdown_penalty * _clamp(mdd, Decimal("-1.00"), Decimal(0))
            method_name = f"horizon_factor_{weights.horizon_bucket}"
            method_ver = weights.version
        else:
            composite = weights.fee_efficiency * fee_eff
            method_name = "reduced_coverage_quote_fee_only"
            method_ver = "reduced-coverage-v1.0.0"

        score = composite.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        scores[dec.instrument_id] = score
        features[dec.instrument_id] = FeatureResult(
            instrument_id=dec.instrument_id,
            snapshot_id=snapshot.snapshot_id,
            method=method_name,
            method_version=method_ver,
            values={
                "momentum_return": momentum.quantize(Decimal("0.0001")) if momentum is not None else None,
                "trend_vs_sma": trend_vs_sma.quantize(Decimal("0.0001")) if trend_vs_sma is not None else None,
                "annualized_volatility": vol.quantize(Decimal("0.0001")) if vol is not None else None,
                "max_drawdown": mdd.quantize(Decimal("0.0001")) if mdd is not None else None,
                "rsi_14": latest_rsi.quantize(Decimal("0.01")) if latest_rsi is not None else None,
                "fee_efficiency": fee_eff.quantize(Decimal("0.0001")),
                "history_bars": Decimal(len(closes)),
                "sufficient_history": Decimal(1) if has_sufficient_history else Decimal(0),
                "composite_score": score,
            },
            units={
                "momentum_return": "fraction",
                "trend_vs_sma": "fraction",
                "annualized_volatility": "annualized_fraction",
                "max_drawdown": "fraction",
                "rsi_14": "index_0_100",
                "fee_efficiency": "fraction",
                "history_bars": "count",
                "sufficient_history": "boolean_0_1",
                "composite_score": "score",
            },
            evidence_ids=ev_ids,
            missing_fields=missing,
        )

    coverage_status = (
        "no_eligible"
        if eligible_count == 0
        else (
            "full"
            if sufficient_history_count == eligible_count
            else ("partial_coverage" if sufficient_history_count > 0 else "insufficient_history")
        )
    )
    metadata = {
        "policy_version": POLICY_VERSION,
        "weights_version": weights.version,
        "horizon_bucket": weights.horizon_bucket,
        "horizon_days": days,
        "min_history_bars": min_bars,
        "coverage_status": coverage_status,
        "all_insufficient_history": eligible_count > 0 and sufficient_history_count == 0,
        "weights": {
            "momentum_return": str(weights.momentum),
            "trend_vs_sma": str(weights.trend),
            "volatility_penalty": str(weights.volatility_penalty),
            "drawdown_penalty": str(weights.drawdown_penalty),
            "fee_efficiency": str(weights.fee_efficiency),
        },
        "tie_break": "sufficient_history_desc, score_desc, history_bars_desc, instrument_id_asc",
        "counts": {
            "searched": searched,
            "quoted": quoted,
            "eligible": eligible_count,
            "with_any_history": with_any_history_count,
            "sufficient_history": sufficient_history_count,
            "ranked": sufficient_history_count,
            "data_limited": data_limited_count,
            "excluded": excluded_count,
        },
        "instrument_coverage": instrument_coverage,
    }
    return scores, features, metadata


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
        elif (obs.available_at is not None and obs.available_at > snapshot.as_of) or obs.observed_at > snapshot.as_of:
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
    *,
    features: dict[str, FeatureResult] | None = None,
    allow_reduced_coverage: bool = False,
) -> list[CandidateDecision]:
    """Deterministic ordinal ranking of rankable candidates.

    When `features` is provided and `allow_reduced_coverage=False`, only candidates meeting
    the minimum history threshold (`sufficient_history == 1`) receive a rank and `shortlisted`
    status; insufficient-history candidates remain `eligible` with `rank=None` and
    `reason_code='INSUFFICIENT_HISTORY_FOR_RANKING'`.
    """
    scores = factor_scores or {}
    feat_map = features or {}
    eligible = [d for d in decisions if d.eligible]
    non_eligible = [d for d in decisions if not d.eligible]

    if features is not None and not allow_reduced_coverage:
        rankable = [
            d
            for d in eligible
            if (feat_map.get(d.instrument_id) is not None)
            and int(feat_map[d.instrument_id].values.get("sufficient_history") or 0) == 1
        ]
        unrankable = [d for d in eligible if d not in rankable]
    else:
        rankable = eligible
        unrankable = []

    def _sort_key(d: CandidateDecision) -> tuple[int, Decimal, Decimal, str]:
        feat = feat_map.get(d.instrument_id)
        suff = int(feat.values.get("sufficient_history") or 0) if feat else 0
        bars = (feat.values.get("history_bars") or Decimal(0)) if feat else Decimal(0)
        return (0 if suff else 1, -scores.get(d.instrument_id, Decimal(0)), -bars, d.instrument_id)

    rankable_sorted = sorted(rankable, key=_sort_key)
    ranked: list[CandidateDecision] = []
    for idx, dec in enumerate(rankable_sorted, start=1):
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
    for dec in sorted(unrankable, key=lambda d: d.instrument_id):
        ranked.append(
            dec.model_copy(
                update={
                    "stage": Stage.FEATURE_SCREEN,
                    "rank": None,
                    "score": None,
                    "status": "eligible",
                    "reason_code": "INSUFFICIENT_HISTORY_FOR_RANKING",
                }
            )
        )
    ranked.extend(sorted(non_eligible, key=lambda d: d.instrument_id))
    return ranked
