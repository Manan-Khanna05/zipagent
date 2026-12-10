"""India UPI Autopay / RBI e-mandate rules (spec part 11).

Paddle is Merchant of Record and performs the e-mandate mechanics for us: the
customer authorizes a fixed-amount mandate with their UPI PIN at checkout, Paddle
sends the RBI-required pre-debit notification (at least 24h before a renewal),
capture is deferred, and Paddle enforces the NPCI per-transaction ceiling. This
module holds the rules our own backend must still enforce or react to, kept pure
(no DB, no I/O) so each is unit-testable:

- The recurring-item checkout ceiling. Paddle presents UPI only for INR checkouts
  to customers in India, and only when a checkout containing a recurring item
  totals UNDER the per-renewal ceiling; at or above it the customer silently
  loses UPI. We surface that case so a mispriced plan fails loudly.
- Payment-method awareness, so a UPI subscription is dunned correctly.
- Re-authorization. A UPI mandate authorizes a FIXED amount and cannot be
  silently retried or raised, so a failed/over-ceiling renewal needs the customer
  to authorize a NEW mandate rather than waiting on provider retries.
- Proration. An immediate proration charges outside the fixed mandate and fails,
  so a UPI plan change must defer to the next billing period.

Limits are the CURRENT RBI/Paddle values (verified 2026-12-10, Paddle UPI Autopay
GA). They are stored in the currency minor unit (paise), are NOT compiled into
the desktop app, and are overridable via Settings so they can track RBI changes
without a code change.
"""

from __future__ import annotations

from dataclasses import dataclass

# Paddle reports this at transaction.payments[].method_details.type for a UPI
# Autopay payment.
PAYMENT_METHOD_UPI = "upi"

# Hard UPI per-transaction ceiling and the (lower) per-renewal ceiling that gates
# whether Paddle presents UPI for a recurring checkout. Minor units (paise).
UPI_PER_TXN_CAP_MINOR = 100_000 * 100  # Rs 1,00,000
UPI_RECURRING_CHECKOUT_CAP_MINOR = 15_000 * 100  # Rs 15,000

_PAST_DUE = "past_due"
# Immediate proration modes attempt a charge outside the mandate and fail, so UPI
# changes defer to the next billing period.
_PRORATION_NEXT_PERIOD = "prorated_next_billing_period"


@dataclass(frozen=True)
class UpiEligibility:
    available: bool
    reason: str | None = None


def extract_payment_method(transaction_data: dict) -> str | None:
    """Return the payment method type from a Paddle transaction payload.

    Paddle exposes it at ``payments[].method_details.type`` (e.g. ``"upi"`` or
    ``"card"``). Returns the first present type, lowercased, or ``None`` when the
    payload carries no payment (e.g. a subscription event rather than a
    transaction event).
    """
    for payment in transaction_data.get("payments") or []:
        method = (payment.get("method_details") or {}).get("type")
        if method:
            return str(method).lower()
    return None


def upi_eligibility(
    *,
    currency: str,
    amount_minor: int,
    has_recurring_item: bool,
    country: str | None = None,
    recurring_cap_minor: int = UPI_RECURRING_CHECKOUT_CAP_MINOR,
) -> UpiEligibility:
    """Whether Paddle will present UPI for this checkout, and if not, why.

    UPI is INR-only and India-only; a recurring checkout must also stay under the
    per-renewal ceiling. ``country`` is optional: when unknown we let Paddle make
    the final address-based decision and only reject on currency/ceiling here.
    """
    if currency.upper() != "INR":
        return UpiEligibility(False, "upi is offered only for INR prices")
    if country is not None and country.upper() != "IN":
        return UpiEligibility(False, "upi is offered only to customers in India")
    if has_recurring_item and amount_minor >= recurring_cap_minor:
        return UpiEligibility(
            False,
            f"recurring total {amount_minor} (minor units) is at or above the UPI "
            f"autopay ceiling {recurring_cap_minor}; lower the price or use "
            "another payment method",
        )
    return UpiEligibility(True, None)


def requires_reauthorization(*, payment_method: str | None, status: str) -> bool:
    """Whether a subscription needs the customer to authorize a new UPI mandate.

    A UPI mandate authorizes a fixed amount and cannot be silently retried or
    raised, so a past_due UPI subscription (over-ceiling renewal or a lapsed
    mandate) is only recoverable by the customer re-authorizing. Non-UPI methods
    rely on provider retries instead, so they never need this.
    """
    return payment_method == PAYMENT_METHOD_UPI and status == _PAST_DUE


def proration_mode_for(
    payment_method: str | None, *, default: str = "prorated_immediately"
) -> str:
    """Proration mode for a mid-cycle change. UPI must defer to the next billing
    period; everything else uses ``default`` (immediate by convention)."""
    if payment_method == PAYMENT_METHOD_UPI:
        return _PRORATION_NEXT_PERIOD
    return default
