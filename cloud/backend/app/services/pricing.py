"""Server-side price resolution and global pricing (spec parts 2, 3).

The client sends only a plan id + billing cycle. The server resolves the approved
Paddle price id from the catalog. It never accepts an amount from the client.
Currency is chosen server-side (geolocation or explicit override), and Paddle's
PricePreview is authoritative for the displayed/charged amount and tax.
"""

from __future__ import annotations

from dataclasses import dataclass

from app import catalog

# Countries we have explicit regional overrides for; everything else falls back
# to USD display and lets Paddle localize via PricePreview.
COUNTRY_CURRENCY = {
    "IN": "INR",
    "US": "USD",
    "GB": "GBP",
    "CA": "CAD",
    "AU": "AUD",
}
DEFAULT_CURRENCY = "USD"


class PricingError(Exception):
    pass


@dataclass(frozen=True)
class ResolvedPrice:
    plan_id: str
    billing_cycle: str
    currency: str
    amount_minor: int
    paddle_price_id: str


def currency_for_country(country_code: str | None) -> str:
    if not country_code:
        return DEFAULT_CURRENCY
    return COUNTRY_CURRENCY.get(country_code.upper(), DEFAULT_CURRENCY)


def resolve_price(plan_id: str, billing_cycle: str, currency: str) -> ResolvedPrice:
    """Resolve the server-approved price. Raises on any invalid input so a
    manipulated plan/cycle/currency can never slip through to checkout."""
    if billing_cycle not in ("monthly", "annual"):
        raise PricingError(f"unknown billing cycle: {billing_cycle!r}")

    plan = catalog.get_plan(plan_id)
    if plan is None:
        raise PricingError(f"unknown plan: {plan_id!r}")
    if not catalog.is_paid_plan(plan_id):
        raise PricingError(f"plan {plan_id!r} is not purchasable")

    by_currency = plan.prices.get(currency) or plan.prices.get(DEFAULT_CURRENCY)
    if by_currency is None:
        raise PricingError(f"no price for plan {plan_id!r} currency {currency!r}")

    entry = by_currency.get(billing_cycle)
    if entry is None:
        raise PricingError(f"no {billing_cycle} price for plan {plan_id!r}")
    if not entry.paddle_price_id:
        # Not wired to Paddle yet: fail loudly instead of charging nothing.
        raise PricingError(
            f"plan {plan_id!r}/{billing_cycle}/{entry.currency} has no Paddle price id; "
            "complete cloud/docs/PADDLE_SANDBOX_SETUP.md"
        )

    return ResolvedPrice(
        plan_id=plan_id,
        billing_cycle=billing_cycle,
        currency=entry.currency,
        amount_minor=entry.amount_minor,
        paddle_price_id=entry.paddle_price_id,
    )
