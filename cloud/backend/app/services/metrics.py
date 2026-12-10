"""Admin business metrics (spec part 14): MRR, ARR, revenue and churn.

Pure functions over plain snapshots so the money math is unit-tested in isolation
from the DB. Amounts stay in the currency minor unit (paise/cents) and are kept
per-currency: ZipAgent bills in several currencies and they are never summed
across currencies (no implicit FX).
"""

from __future__ import annotations

from dataclasses import dataclass

MONTHS_PER_YEAR = 12
# Statuses that contribute recurring revenue.
_RECURRING_STATUSES = frozenset({"active", "trialing"})
# Payment statuses that count as realized revenue.
_REALIZED_PAYMENT_STATUSES = frozenset({"paid", "completed"})


@dataclass(frozen=True)
class SubSnapshot:
    status: str
    billing_cycle: str | None  # "monthly" | "annual" | None
    amount_minor: int
    currency: str | None


@dataclass(frozen=True)
class PaymentSnapshot:
    status: str
    amount_minor: int
    currency: str | None


def monthly_amount_minor(billing_cycle: str | None, amount_minor: int) -> int:
    """Normalize a subscription price to a monthly figure. Annual is divided by
    12; anything else is treated as already monthly."""
    if billing_cycle == "annual":
        return amount_minor // MONTHS_PER_YEAR
    return amount_minor


def mrr_by_currency(subs: list[SubSnapshot]) -> dict[str, int]:
    """Monthly recurring revenue per currency, from recurring-status subs."""
    out: dict[str, int] = {}
    for sub in subs:
        if sub.status in _RECURRING_STATUSES and sub.currency:
            out[sub.currency] = out.get(sub.currency, 0) + monthly_amount_minor(
                sub.billing_cycle, sub.amount_minor
            )
    return out


def arr_by_currency(subs: list[SubSnapshot]) -> dict[str, int]:
    """Annual recurring revenue per currency (MRR * 12)."""
    return {cur: mrr * MONTHS_PER_YEAR for cur, mrr in mrr_by_currency(subs).items()}


def revenue_by_currency(payments: list[PaymentSnapshot]) -> dict[str, int]:
    """Realized revenue per currency from paid/completed payments."""
    out: dict[str, int] = {}
    for payment in payments:
        if payment.status in _REALIZED_PAYMENT_STATUSES and payment.currency:
            out[payment.currency] = out.get(payment.currency, 0) + payment.amount_minor
    return out


def churn_rate(active_at_start: int, churned_during: int) -> float:
    """Fraction of subscriptions active at the period start that churned during
    it. Zero when there were none to churn."""
    if active_at_start <= 0:
        return 0.0
    return churned_during / active_at_start
