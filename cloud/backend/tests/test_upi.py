"""Unit tests for the pure India UPI Autopay rules (spec part 11)."""

from __future__ import annotations

from app.services import upi


# --- extract_payment_method -------------------------------------------------


def test_extract_payment_method_reads_upi():
    data = {"payments": [{"method_details": {"type": "upi"}}]}
    assert upi.extract_payment_method(data) == "upi"


def test_extract_payment_method_lowercases():
    data = {"payments": [{"method_details": {"type": "Card"}}]}
    assert upi.extract_payment_method(data) == "card"


def test_extract_payment_method_none_when_no_payment():
    # A subscription event carries no payments[] array.
    assert upi.extract_payment_method({"id": "sub_1"}) is None


def test_extract_payment_method_skips_payment_without_method():
    data = {"payments": [{"method_details": {}}, {"method_details": {"type": "upi"}}]}
    assert upi.extract_payment_method(data) == "upi"


# --- upi_eligibility --------------------------------------------------------


def test_upi_available_for_inr_recurring_under_cap():
    # Pro annual INR (Rs 1,999 -> 199_900 paise) is well under the ceiling.
    result = upi.upi_eligibility(
        currency="INR", amount_minor=199_900, has_recurring_item=True, country="IN"
    )
    assert result.available is True
    assert result.reason is None


def test_upi_unavailable_for_recurring_at_or_above_cap():
    result = upi.upi_eligibility(
        currency="INR",
        amount_minor=upi.UPI_RECURRING_CHECKOUT_CAP_MINOR,
        has_recurring_item=True,
    )
    assert result.available is False
    assert "ceiling" in (result.reason or "")


def test_upi_cap_does_not_apply_to_one_time_item():
    # The per-renewal ceiling only gates checkouts that include a recurring item.
    result = upi.upi_eligibility(
        currency="INR",
        amount_minor=upi.UPI_RECURRING_CHECKOUT_CAP_MINOR + 1,
        has_recurring_item=False,
    )
    assert result.available is True


def test_upi_unavailable_for_non_inr():
    result = upi.upi_eligibility(
        currency="USD", amount_minor=599, has_recurring_item=True
    )
    assert result.available is False
    assert "INR" in (result.reason or "")


def test_upi_unavailable_outside_india_when_country_known():
    result = upi.upi_eligibility(
        currency="INR", amount_minor=199_900, has_recurring_item=True, country="GB"
    )
    assert result.available is False
    assert "India" in (result.reason or "")


def test_upi_eligibility_respects_overridden_cap():
    # Operators can tighten/loosen the ceiling without a code change.
    result = upi.upi_eligibility(
        currency="INR",
        amount_minor=50_000,
        has_recurring_item=True,
        recurring_cap_minor=50_000,
    )
    assert result.available is False


# --- requires_reauthorization ----------------------------------------------


def test_upi_past_due_requires_reauthorization():
    assert upi.requires_reauthorization(payment_method="upi", status="past_due") is True


def test_card_past_due_does_not_require_reauthorization():
    # Card relies on provider retries, not a new mandate.
    assert upi.requires_reauthorization(payment_method="card", status="past_due") is False


def test_active_upi_does_not_require_reauthorization():
    assert upi.requires_reauthorization(payment_method="upi", status="active") is False


def test_unknown_method_does_not_require_reauthorization():
    assert upi.requires_reauthorization(payment_method=None, status="past_due") is False


# --- proration_mode_for -----------------------------------------------------


def test_proration_mode_for_upi_is_next_billing_period():
    assert upi.proration_mode_for("upi") == "prorated_next_billing_period"


def test_proration_mode_for_card_uses_default():
    assert upi.proration_mode_for("card") == "prorated_immediately"
    assert upi.proration_mode_for(None, default="full_next_billing_period") == (
        "full_next_billing_period"
    )
