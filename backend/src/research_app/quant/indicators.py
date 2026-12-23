"""Deterministic pure-Decimal technical indicators.

Insufficient history or missing inputs always yield None rather than synthetic zero-fill.
"""

from __future__ import annotations

import math
from decimal import Decimal


def sma(closes: list[Decimal | None], window: int) -> list[Decimal | None]:
    if window <= 0:
        raise ValueError("SMA window must be positive")
    out: list[Decimal | None] = [None] * len(closes)
    if len(closes) < window:
        return out
    for i in range(window - 1, len(closes)):
        slice_vals = closes[i - window + 1 : i + 1]
        if any(v is None for v in slice_vals):
            out[i] = None
        else:
            out[i] = sum((v for v in slice_vals if v is not None), Decimal(0)) / Decimal(window)
    return out


def ema(closes: list[Decimal | None], span: int) -> list[Decimal | None]:
    if span <= 0:
        raise ValueError("EMA span must be positive")
    out: list[Decimal | None] = [None] * len(closes)
    if len(closes) < span:
        return out
    seed_slice = closes[:span]
    if any(v is None for v in seed_slice):
        return out
    alpha = Decimal(2) / Decimal(span + 1)
    out[span - 1] = sum((v for v in seed_slice if v is not None), Decimal(0)) / Decimal(span)
    for i in range(span, len(closes)):
        curr, prev = closes[i], out[i - 1]
        if curr is None or prev is None:
            out[i] = None
        else:
            out[i] = alpha * curr + (Decimal(1) - alpha) * prev
    return out


def rsi(closes: list[Decimal | None], period: int = 14) -> list[Decimal | None]:
    """Wilder RSI over exact Decimals. Returns None when history or continuity is insufficient."""
    if period <= 0:
        raise ValueError("RSI period must be positive")
    out: list[Decimal | None] = [None] * len(closes)
    if len(closes) < period + 1:
        return out

    gains: list[Decimal] = []
    losses: list[Decimal] = []
    for i in range(1, period + 1):
        prev, curr = closes[i - 1], closes[i]
        if prev is None or curr is None:
            return out
        diff = curr - prev
        gains.append(diff if diff > 0 else Decimal(0))
        losses.append(-diff if diff < 0 else Decimal(0))

    avg_gain = sum(gains, Decimal(0)) / Decimal(period)
    avg_loss = sum(losses, Decimal(0)) / Decimal(period)
    out[period] = Decimal(100) if avg_loss == 0 else Decimal(100) - (Decimal(100) / (Decimal(1) + avg_gain / avg_loss))

    for i in range(period + 1, len(closes)):
        prev, curr = closes[i - 1], closes[i]
        if prev is None or curr is None:
            out[i] = None
            continue
        diff = curr - prev
        gain = diff if diff > 0 else Decimal(0)
        loss = -diff if diff < 0 else Decimal(0)
        avg_gain = (avg_gain * Decimal(period - 1) + gain) / Decimal(period)
        avg_loss = (avg_loss * Decimal(period - 1) + loss) / Decimal(period)
        out[i] = Decimal(100) if avg_loss == 0 else Decimal(100) - (Decimal(100) / (Decimal(1) + avg_gain / avg_loss))
    return out


def annualized_volatility(returns: list[Decimal | None], periods_per_year: int = 252) -> Decimal | None:
    valid = [float(r) for r in returns if r is not None]
    if len(valid) < 2:
        return None
    mean = sum(valid) / len(valid)
    var = sum((r - mean) ** 2 for r in valid) / (len(valid) - 1)
    return Decimal(str(round(math.sqrt(var * periods_per_year), 8)))


def max_drawdown(closes: list[Decimal | None]) -> Decimal | None:
    """Maximum peak-to-trough drawdown as a non-positive fraction (e.g. -0.20 = -20%)."""
    valid = [c for c in closes if c is not None and c > 0]
    if len(valid) < 2:
        return None
    peak = valid[0]
    worst = Decimal(0)
    for price in valid[1:]:
        peak = max(peak, price)
        dd = (price / peak) - Decimal(1)
        worst = min(worst, dd)
    return worst


def relative_strength(asset_return: Decimal | None, benchmark_return: Decimal | None) -> Decimal | None:
    if asset_return is None or benchmark_return is None:
        return None
    return asset_return - benchmark_return
