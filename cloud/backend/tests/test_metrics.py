"""Unit tests for the pure admin metrics math (spec part 14)."""

from __future__ import annotations

from app.services import metrics
from app.services.metrics import PaymentSnapshot, SubSnapshot


def test_monthly_amount_normalizes_annual():
    assert metrics.monthly_amount_minor("annual", 199_900) == 16_658
    assert metrics.monthly_amount_minor("monthly", 24_900) == 24_900
    assert metrics.monthly_amount_minor(None, 24_900) == 24_900


def test_mrr_by_currency_sums_recurring_only():
    subs = [
        SubSnapshot("active", "monthly", 24_900, "INR"),
        SubSnapshot("active", "annual", 199_900, "INR"),  # -> 16_658/mo
        SubSnapshot("active", "monthly", 599, "USD"),
        SubSnapshot("canceled", "monthly", 24_900, "INR"),  # excluded
        SubSnapshot("past_due", "monthly", 24_900, "INR"),  # excluded
    ]
    mrr = metrics.mrr_by_currency(subs)
    assert mrr == {"INR": 24_900 + 16_658, "USD": 599}


def test_trialing_counts_toward_mrr():
    subs = [SubSnapshot("trialing", "monthly", 24_900, "INR")]
    assert metrics.mrr_by_currency(subs) == {"INR": 24_900}


def test_arr_is_twelve_times_mrr():
    subs = [SubSnapshot("active", "monthly", 1000, "USD")]
    assert metrics.arr_by_currency(subs) == {"USD": 12_000}


def test_revenue_by_currency_counts_realized_only():
    payments = [
        PaymentSnapshot("completed", 24_900, "INR"),
        PaymentSnapshot("paid", 599, "USD"),
        PaymentSnapshot("failed", 24_900, "INR"),  # excluded
        PaymentSnapshot("refunded", 599, "USD"),  # excluded
    ]
    assert metrics.revenue_by_currency(payments) == {"INR": 24_900, "USD": 599}


def test_mrr_ignores_subs_without_currency():
    subs = [SubSnapshot("active", "monthly", 24_900, None)]
    assert metrics.mrr_by_currency(subs) == {}


def test_churn_rate():
    assert metrics.churn_rate(100, 5) == 0.05
    assert metrics.churn_rate(0, 0) == 0.0
    assert metrics.churn_rate(0, 3) == 0.0
