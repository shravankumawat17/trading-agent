"""Canonical Decimal/paise-safe arithmetic helpers for INR money and quantities.

All monetary rounding uses ROUND_HALF_UP at 2 decimal places (INR paise).
Fractional fund quantities use 8 decimal places.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

PAISE = Decimal("0.01")
QTY_QUANT = Decimal("0.00000001")


def round_paise(amount: Decimal) -> Decimal:
    """Round a Decimal to 2 decimal places (INR paise convention)."""
    return amount.quantize(PAISE, rounding=ROUND_HALF_UP)


def round_quantity(qty: Decimal) -> Decimal:
    """Round a fractional quantity to 8 decimal places."""
    return qty.quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def to_paise(amount: Decimal) -> int:
    """Convert an INR Decimal amount to exact integer paise."""
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def from_paise(paise: int) -> Decimal:
    """Convert integer paise back to an INR Decimal with 2 decimal places."""
    return (Decimal(paise) / Decimal(100)).quantize(PAISE, rounding=ROUND_HALF_UP)


def gross_cost(price_inr: Decimal, quantity: Decimal, fees_inr: Decimal = Decimal(0)) -> Decimal:
    """Return total purchase exposure plus fees, rounded to paise."""
    return round_paise(price_inr * quantity + fees_inr)


def format_inr(amount: Decimal) -> str:
    """Canonical string representation for INR money."""
    return f"INR {round_paise(amount):.2f}"
