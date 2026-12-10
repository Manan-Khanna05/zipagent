"""Webhook intake + reconciliation (spec parts 9, 10, 16).

Intake: verify signature (done in the router), then persist the raw event once,
deduped by Paddle event id. Processing: reconcile subscription state from the
authoritative Paddle payload, tolerating out-of-order delivery by comparing
``occurred_at`` against the subscription's ``last_event_at``.

Entitlement (license issuance) happens here, never from a browser redirect.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Subscription, WebhookEvent
from app.services import lifecycle, upi


class DuplicateEvent(Exception):
    """The event id has already been stored."""


def subscription_id_of(data: dict) -> str | None:
    """The subscription id an event refers to.

    Transaction events carry it as ``subscription_id`` (``data.id`` there is the
    transaction id); subscription events carry it as ``id``.
    """
    return data.get("subscription_id") or data.get("id")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _epoch(dt: datetime | None) -> int | None:
    return int(dt.timestamp()) if dt is not None else None


def _from_epoch(ts: int | None) -> datetime | None:
    return datetime.fromtimestamp(ts, tz=timezone.utc) if ts is not None else None


async def store_event(session: AsyncSession, *, event_id: str, event_type: str, raw_body: bytes) -> WebhookEvent:
    """Persist the raw event, deduped by Paddle event id.

    Returns the stored row. Raises DuplicateEvent if the id already exists so the
    endpoint can return 200 without reprocessing (spec 9).
    """
    existing = await session.scalar(
        select(WebhookEvent).where(WebhookEvent.paddle_event_id == event_id)
    )
    if existing is not None:
        raise DuplicateEvent(event_id)

    body = json.loads(raw_body.decode())
    occurred_at = _parse_dt(body.get("occurred_at"))
    row = WebhookEvent(
        paddle_event_id=event_id,
        event_type=event_type,
        occurred_at=occurred_at,
        raw_body=raw_body.decode(),
        processed=False,
    )
    session.add(row)
    await session.flush()
    return row


async def reconcile_subscription(session: AsyncSession, event: WebhookEvent) -> None:
    """Apply one subscription event to our state, order-tolerant.

    This is the worker-side step. It is safe to call repeatedly (idempotent) and
    ignores an event older than the last one we applied.
    """
    body = json.loads(event.raw_body)
    data = body.get("data", {})
    paddle_sub_id = subscription_id_of(data)
    if not paddle_sub_id:
        return

    sub = await session.scalar(
        select(Subscription).where(Subscription.paddle_subscription_id == paddle_sub_id)
    )
    if sub is None:
        # The owning user is linked via transaction.custom_data in a fuller
        # implementation; here we only update known subscriptions.
        return

    occurred = event.occurred_at or datetime.now(timezone.utc)
    if sub.last_event_at and occurred < sub.last_event_at:
        return  # stale, out-of-order event: authoritative state already newer

    # Freeze billing currency + original price id the first time we learn them;
    # they must never silently change at renewal (spec 3).
    items = data.get("items") or []
    first_price = (items[0].get("price", {}) if items else {}) or {}
    if sub.paddle_price_id is None and first_price.get("id"):
        sub.paddle_price_id = first_price.get("id")
        sub.billing_cycle = (first_price.get("billing_cycle") or {}).get("interval")
        unit = first_price.get("unit_price") or {}
        sub.billing_currency = unit.get("currency_code")

    # Learn the payment method from transaction events (subscription events carry
    # no payments[]); it drives UPI-specific dunning/re-authorization (spec 11).
    payment_method = upi.extract_payment_method(data)
    if payment_method:
        sub.payment_method = payment_method

    period_end = _parse_dt((data.get("current_billing_period") or {}).get("ends_at"))

    state = lifecycle.LifecycleState(
        status=sub.status,
        current_period_end=_epoch(sub.current_period_end),
        grace_until=_epoch(sub.grace_until),
        cancel_at_period_end=sub.cancel_at_period_end,
    )
    new_state = lifecycle.apply_event(
        state,
        event_type=event.event_type,
        payload_status=data.get("status"),
        occurred_at=int(occurred.timestamp()),
        period_end=_epoch(period_end),
    )

    sub.status = new_state.status
    sub.current_period_end = _from_epoch(new_state.current_period_end)
    sub.grace_until = _from_epoch(new_state.grace_until)
    sub.cancel_at_period_end = new_state.cancel_at_period_end
    sub.last_event_at = occurred
