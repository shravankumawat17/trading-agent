"""Q5: Point-in-time walk-forward split with purge/embargo and uncalibrated forecast suppression."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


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
