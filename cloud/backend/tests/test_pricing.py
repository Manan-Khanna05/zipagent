"""Server-side price resolution tests (spec parts 2, 3, 17 price manipulation)."""

from __future__ import annotations

import pytest

from app import catalog
from app.services import pricing


def test_unknown_plan_rejected():
    with pytest.raises(pricing.PricingError):
        pricing.resolve_price("enterprise", "monthly", "USD")


def test_free_plan_not_purchasable():
    with pytest.raises(pricing.PricingError):
        pricing.resolve_price("free", "monthly", "USD")


def test_bad_billing_cycle_rejected():
    with pytest.raises(pricing.PricingError):
        pricing.resolve_price("pro", "weekly", "USD")


def test_unwired_price_id_fails_loudly():
    # The seeded catalog has no Paddle price id yet, so resolution must refuse
    # rather than create a zero-amount checkout.
    with pytest.raises(pricing.PricingError):
        pricing.resolve_price("pro", "monthly", "USD")


def test_resolution_uses_server_price_when_wired(monkeypatch):
    # Simulate a wired sandbox price id; the client never supplies the amount.
    # Plan is a frozen dataclass, so build a replacement and swap it into the
    # catalog's lookup table rather than mutating in place.
    entry = catalog.PriceEntry("USD", 599, "pri_sandbox_pro_monthly_usd")
    wired = catalog.Plan(
        plan_id=catalog.PRO.plan_id,
        name=catalog.PRO.name,
        device_limit=catalog.PRO.device_limit,
        features=catalog.PRO.features,
        future_features=catalog.PRO.future_features,
        prices={"USD": {"monthly": entry, "annual": catalog.PRO.prices["USD"]["annual"]}},
    )
    monkeypatch.setitem(catalog.PLANS, "pro", wired)

    resolved = pricing.resolve_price("pro", "monthly", "USD")
    assert resolved.paddle_price_id == "pri_sandbox_pro_monthly_usd"
    assert resolved.amount_minor == 599
    assert resolved.currency == "USD"


def test_country_to_currency_override():
    assert pricing.currency_for_country("IN") == "INR"
    assert pricing.currency_for_country("US") == "USD"
    assert pricing.currency_for_country(None) == "USD"
    assert pricing.currency_for_country("ZZ") == "USD"
