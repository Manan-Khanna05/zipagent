"""Checkout endpoint (spec part 2).

The authenticated client sends only a plan id + billing cycle (+ optional country
override). The server resolves the approved price id and asks Paddle to create a
hosted checkout. The client cannot set an amount; a bad plan/cycle/currency is
rejected before Paddle is called.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth import get_current_user_id
from app.config import Settings, get_settings
from app.paddle_client import PaddleClient, PaddleError, PaddleNotConfigured
from app.services import pricing
from app.services.checkout import create_checkout

router = APIRouter(prefix="/v1/checkout", tags=["checkout"])


class CheckoutRequest(BaseModel):
    plan_id: str = Field(pattern="^(pro|power)$")
    billing_cycle: str = Field(pattern="^(monthly|annual)$")
    country_code: str | None = Field(default=None, max_length=2)
    idempotency_key: str = Field(min_length=8, max_length=128)


class CheckoutResponse(BaseModel):
    transaction_id: str
    checkout_url: str | None
    currency: str
    plan_id: str
    billing_cycle: str
    # Whether India UPI Autopay will be offered at this checkout (spec 11).
    upi_available: bool = False
    upi_reason: str | None = None


@router.post("", response_model=CheckoutResponse)
async def start_checkout(
    body: CheckoutRequest,
    user_id: str = Depends(get_current_user_id),
    settings: Settings = Depends(get_settings),
) -> CheckoutResponse:
    currency = pricing.currency_for_country(body.country_code)
    try:
        resolved = pricing.resolve_price(body.plan_id, body.billing_cycle, currency)
    except pricing.PricingError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    paddle = PaddleClient(settings)
    try:
        result = await create_checkout(
            settings=settings,
            paddle=paddle,
            user_id=user_id,
            paddle_customer_id=None,
            price=resolved,
            idempotency_key=body.idempotency_key,
            country=body.country_code,
        )
    except PaddleNotConfigured as exc:
        # Honest failure: no sandbox credentials yet. Never fabricate a URL.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except PaddleError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "checkout provider error") from exc

    return CheckoutResponse(
        transaction_id=result.transaction_id,
        checkout_url=result.checkout_url,
        currency=resolved.currency,
        plan_id=resolved.plan_id,
        billing_cycle=resolved.billing_cycle,
        upi_available=result.upi_available,
        upi_reason=result.upi_reason,
    )
