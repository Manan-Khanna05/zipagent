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

# Statuses that grant entitlement.
ENTITLED = frozenset({"active", "trialing"})

# Paddle event type -> internal subscription status.
STATUS_MAP = {
    "subscription.created": "active",
    "subscription.updated": None,  # use payload's status
    "subscription.canceled": "canceled",
    "subscription.paused": "paused",
    "subscription.resumed": "active",
    "transaction.payment_failed": "past_due",
}


class DuplicateEvent(Exception):
    """The event id has already been stored."""


def _parse_occurred_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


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
    occurred_at = _parse_occurred_at(body.get("occurred_at"))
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
    paddle_sub_id = data.get("id")
    if not paddle_sub_id:
        return

    sub = await session.scalar(
        select(Subscription).where(Subscription.paddle_subscription_id == paddle_sub_id)
    )
    if sub is None:
        # The owning user is linked via transaction.custom_data in a fuller
        # implementation; here we only update known subscriptions.
        return

    occurred = event.occurred_at
    if sub.last_event_at and occurred and occurred < sub.last_event_at:
        return  # stale, out-of-order event

    mapped = STATUS_MAP.get(event.event_type, None)
    new_status = mapped or data.get("status") or sub.status
    sub.status = new_status
    if occurred:
        sub.last_event_at = occurred
    else:
        sub.last_event_at = datetime.now(timezone.utc)
