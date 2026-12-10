"""Customer self-service: account profile + billing history (spec part 13).

Read-only endpoints backing the customer dashboard's Account and Billing pages.
No Paddle secret is ever returned; payment rows carry only non-sensitive
metadata (never card/bank data). Both require the caller's bearer token.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user_id
from app.db import get_session
from app.models import Payment, User

router = APIRouter(tags=["account"])


class AccountOut(BaseModel):
    id: str
    email: str
    role: str
    mfa_enabled: bool
    has_paddle_customer: bool


class PaymentOut(BaseModel):
    id: str
    status: str
    currency: str
    amount_minor: int
    tax_minor: int
    occurred_at: datetime | None


@router.get("/v1/account", response_model=AccountOut)
async def account(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> AccountOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    return AccountOut(
        id=user.id,
        email=user.email,
        role=user.role,
        mfa_enabled=user.mfa_enabled,
        has_paddle_customer=user.paddle_customer_id is not None,
    )


@router.get("/v1/billing/history", response_model=list[PaymentOut])
async def billing_history(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[PaymentOut]:
    rows = (
        await session.scalars(
            select(Payment)
            .where(Payment.user_id == user_id)
            .order_by(Payment.occurred_at.desc().nullslast())
        )
    ).all()
    return [
        PaymentOut(
            id=p.id,
            status=p.status,
            currency=p.currency,
            amount_minor=p.amount_minor,
            tax_minor=p.tax_minor,
            occurred_at=p.occurred_at,
        )
        for p in rows
    ]
