"""Admin dashboard API (spec part 14).

RBAC + TOTP MFA, audit-logged. An admin authenticates with password + a TOTP
code to obtain a short-lived token that asserts both the admin role and the MFA
factor (see app.auth.require_admin); all data/mutation endpoints require it.
Credential errors are deliberately generic so they do not reveal whether an
email exists or is an admin.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import auth, catalog
from app.auth import require_admin
from app.config import Settings, get_settings
from app.db import get_session
from app.models import AuditLog, Payment, Subscription, User, WebhookEvent
from app.ratelimit import FixedWindowRateLimiter
from app.security import totp
from app.services import lifecycle, metrics

router = APIRouter(prefix="/v1/admin", tags=["admin"])

ISSUER_NAME = "ZipAgent"
_BAD_CREDENTIALS = "invalid admin credentials"
_DLQ_PAGE_MAX = 500

# Per-account throttle on credential endpoints (spec 15), independent of the
# per-IP middleware, to blunt password/TOTP brute force. Keyed by email.
_LOGIN_LIMITER = FixedWindowRateLimiter(10, window_seconds=600)


def _throttle_login(email: str) -> None:
    if not _LOGIN_LIMITER.allow(f"admin-login:{email.strip().lower()}", time.time()):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts; try again later"
        )


# --- request/response models ------------------------------------------------


class EnrollRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(min_length=1, max_length=256)


class EnrollResponse(BaseModel):
    secret: str
    provisioning_uri: str


class VerifyRequest(EnrollRequest):
    code: str = Field(min_length=6, max_length=8)


class LoginRequest(VerifyRequest):
    pass


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MetricsOut(BaseModel):
    mrr_by_currency: dict[str, int]
    arr_by_currency: dict[str, int]
    revenue_by_currency: dict[str, int]
    active_subscriptions: int


class WebhookHealthOut(BaseModel):
    total: int
    unprocessed: int
    failed: int


class DeadLetterOut(BaseModel):
    id: str
    paddle_event_id: str
    event_type: str
    attempts: int
    last_error: str | None


class AdminSubOut(BaseModel):
    id: str
    user_id: str
    plan_id: str
    status: str
    billing_currency: str | None
    payment_method: str | None


class CorrectRequest(BaseModel):
    status: str


# --- helpers ----------------------------------------------------------------


async def _admin_by_credentials(session: AsyncSession, email: str, password: str) -> User:
    _throttle_login(email)
    user = await session.scalar(
        select(User).where(User.email_normalized == email.strip().lower())
    )
    if user is None or user.role != "admin" or not auth.verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_CREDENTIALS)
    return user


def _sub_amount_minor(sub: Subscription) -> int:
    """Catalog amount for a subscription's frozen plan/cycle/currency (minor
    units); 0 when it is not priced in that currency."""
    plan = catalog.get_plan(sub.plan_id)
    if plan is None or not sub.billing_currency or not sub.billing_cycle:
        return 0
    by_currency = plan.prices.get(sub.billing_currency)
    entry = by_currency.get(sub.billing_cycle) if by_currency else None
    return entry.amount_minor if entry else 0


# --- admin auth (MFA enrollment + login) ------------------------------------


@router.post("/mfa/enroll", response_model=EnrollResponse)
async def mfa_enroll(
    body: EnrollRequest, session: AsyncSession = Depends(get_session)
) -> EnrollResponse:
    user = await _admin_by_credentials(session, body.email, body.password)
    secret = totp.generate_secret()
    user.mfa_secret = secret
    user.mfa_enabled = False  # not active until a code is verified
    return EnrollResponse(
        secret=secret,
        provisioning_uri=totp.provisioning_uri(
            secret, account_name=user.email, issuer=ISSUER_NAME
        ),
    )


@router.post("/mfa/verify")
async def mfa_verify(
    body: VerifyRequest, session: AsyncSession = Depends(get_session)
) -> dict[str, bool]:
    user = await _admin_by_credentials(session, body.email, body.password)
    if not user.mfa_secret:
        raise HTTPException(status.HTTP_409_CONFLICT, "enroll MFA first")
    if not totp.verify(user.mfa_secret, body.code, int(time.time())):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid code")
    user.mfa_enabled = True
    return {"mfa_enabled": True}


@router.post("/login", response_model=TokenResponse)
async def admin_login(
    body: LoginRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> TokenResponse:
    user = await _admin_by_credentials(session, body.email, body.password)
    if not (user.mfa_enabled and user.mfa_secret):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "MFA enrollment required")
    if not totp.verify(user.mfa_secret, body.code, int(time.time())):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid code")
    token = auth.create_access_token(settings, user.id, role="admin", amr=["pwd", "mfa"])
    return TokenResponse(access_token=token)


# --- admin data + actions (MFA token required) ------------------------------


@router.get("/metrics", response_model=MetricsOut)
async def admin_metrics(
    _admin: str = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> MetricsOut:
    subs = (await session.scalars(select(Subscription))).all()
    sub_snaps = [
        metrics.SubSnapshot(s.status, s.billing_cycle, _sub_amount_minor(s), s.billing_currency)
        for s in subs
    ]
    payments = (await session.scalars(select(Payment))).all()
    pay_snaps = [metrics.PaymentSnapshot(p.status, p.amount_minor, p.currency) for p in payments]
    active = sum(1 for s in subs if s.status in metrics._RECURRING_STATUSES)
    return MetricsOut(
        mrr_by_currency=metrics.mrr_by_currency(sub_snaps),
        arr_by_currency=metrics.arr_by_currency(sub_snaps),
        revenue_by_currency=metrics.revenue_by_currency(pay_snaps),
        active_subscriptions=active,
    )


@router.get("/webhooks/health", response_model=WebhookHealthOut)
async def webhook_health(
    _admin: str = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> WebhookHealthOut:
    total = await session.scalar(select(func.count()).select_from(WebhookEvent)) or 0
    unprocessed = (
        await session.scalar(
            select(func.count()).select_from(WebhookEvent).where(WebhookEvent.processed.is_(False))
        )
        or 0
    )
    failed = (
        await session.scalar(
            select(func.count()).select_from(WebhookEvent).where(WebhookEvent.last_error.isnot(None))
        )
        or 0
    )
    return WebhookHealthOut(total=total, unprocessed=unprocessed, failed=failed)


@router.get("/webhooks/dead-letter", response_model=list[DeadLetterOut])
async def dead_letter_queue(
    _admin: str = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(100, ge=1, le=_DLQ_PAGE_MAX),
    offset: int = Query(0, ge=0),
) -> list[DeadLetterOut]:
    """Events that exhausted their retry budget and need an operator (spec 16)."""
    rows = (
        await session.scalars(
            select(WebhookEvent)
            .where(
                WebhookEvent.processed.is_(False),
                WebhookEvent.attempts >= settings.webhook_max_attempts,
            )
            .order_by(WebhookEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [
        DeadLetterOut(
            id=r.id,
            paddle_event_id=r.paddle_event_id,
            event_type=r.event_type,
            attempts=r.attempts,
            last_error=r.last_error,
        )
        for r in rows
    ]


@router.post("/webhooks/{event_id}/reprocess")
async def reprocess_event(
    event_id: str,
    admin_id: str = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Reset a dead-lettered event's retry budget so the worker tries it again
    (audit-logged). Reconciliation is idempotent, so a replay is safe.

    Only a genuinely dead-lettered event may be reprocessed; the row is locked
    so two concurrent calls cannot both requeue it."""
    event = await session.get(WebhookEvent, event_id, with_for_update=True)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "event not found")
    if event.processed or event.attempts < settings.webhook_max_attempts:
        raise HTTPException(status.HTTP_409_CONFLICT, "event is not dead-lettered")
    before = {"attempts": event.attempts, "processed": event.processed}
    event.attempts = 0
    event.processed = False
    event.last_error = None
    event.next_attempt_at = None
    session.add(
        AuditLog(
            actor=admin_id,
            action="webhook.reprocess",
            target=event_id,
            before=before,
            after={"attempts": 0, "processed": False},
        )
    )
    return {"status": "requeued"}


@router.get("/subscriptions", response_model=list[AdminSubOut])
async def list_subscriptions(
    _admin: str = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[AdminSubOut]:
    rows = (
        await session.scalars(select(Subscription).order_by(Subscription.created_at.desc()).limit(100))
    ).all()
    return [
        AdminSubOut(
            id=s.id,
            user_id=s.user_id,
            plan_id=s.plan_id,
            status=s.status,
            billing_currency=s.billing_currency,
            payment_method=s.payment_method,
        )
        for s in rows
    ]


@router.patch("/subscriptions/{subscription_id}", response_model=AdminSubOut)
async def correct_entitlement(
    subscription_id: str,
    body: CorrectRequest,
    admin_id: str = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AdminSubOut:
    if body.status not in lifecycle.KNOWN_STATUSES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"unknown status: {body.status!r}")
    sub = await session.get(Subscription, subscription_id)
    if sub is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "subscription not found")

    before = {"status": sub.status}
    sub.status = body.status
    session.add(
        AuditLog(
            actor=admin_id,
            action="subscription.status.correct",
            target=subscription_id,
            before=before,
            after={"status": body.status},
        )
    )
    return AdminSubOut(
        id=sub.id,
        user_id=sub.user_id,
        plan_id=sub.plan_id,
        status=sub.status,
        billing_currency=sub.billing_currency,
        payment_method=sub.payment_method,
    )
