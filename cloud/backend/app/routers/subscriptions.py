"""Subscription endpoints (spec parts 10, 11).

Read the caller's current subscription, and for a UPI subscription whose mandate
has lapsed (past_due) start a re-authorization checkout. A UPI mandate authorizes
a fixed amount and cannot be silently retried, so recovery requires the customer
to authorize a NEW mandate (see app.services.upi). All endpoints require the
caller's bearer token.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user_id
from app.config import Settings, get_settings
from app.db import get_session
from app.models import Subscription
from app.paddle_client import PaddleClient, PaddleError, PaddleNotConfigured
from app.services import pricing, upi
from app.services.checkout import create_checkout

router = APIRouter(prefix="/v1/subscriptions", tags=["subscriptions"])


class SubscriptionOut(BaseModel):
    id: str
    plan_id: str
    status: str
    billing_cycle: str | None
    billing_currency: str | None
    payment_method: str | None
    reauth_required: bool


class ReauthResponse(BaseModel):
    checkout_url: str | None
    transaction_id: str
    upi_available: bool


async def _current_subscription(session: AsyncSession, user_id: str) -> Subscription:
    sub = await session.scalar(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.created_at.desc())
    )
    if sub is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no subscription for this user")
    return sub


@router.get("/me", response_model=SubscriptionOut)
async def current(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> SubscriptionOut:
    sub = await _current_subscription(session, user_id)
    return SubscriptionOut(
        id=sub.id,
        plan_id=sub.plan_id,
        status=sub.status,
        billing_cycle=sub.billing_cycle,
        billing_currency=sub.billing_currency,
        payment_method=sub.payment_method,
        reauth_required=upi.requires_reauthorization(
            payment_method=sub.payment_method, status=sub.status
        ),
    )


@router.post("/{subscription_id}/reauthorize", response_model=ReauthResponse)
async def reauthorize(
    subscription_id: str,
    user_id: str = Depends(get_current_user_id),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> ReauthResponse:
    sub = await session.get(Subscription, subscription_id)
    if sub is None or sub.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "subscription not found")

    if not upi.requires_reauthorization(payment_method=sub.payment_method, status=sub.status):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "subscription does not require UPI re-authorization",
        )
    if not sub.billing_cycle or not sub.billing_currency:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "subscription has no frozen billing terms yet"
        )

    try:
        resolved = pricing.resolve_price(sub.plan_id, sub.billing_cycle, sub.billing_currency)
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
            idempotency_key=f"reauth-{sub.id}",
            country="IN",
        )
    except PaddleNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except PaddleError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "checkout provider error") from exc

    return ReauthResponse(
        checkout_url=result.checkout_url,
        transaction_id=result.transaction_id,
        upi_available=result.upi_available,
    )
