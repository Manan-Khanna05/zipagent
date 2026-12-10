"""Webhook event processing worker + dead-letter classification (spec part 16).

Intake (routers/webhooks.py) only stores the verified event. This module is the
worker side: it reads unprocessed ``WebhookEvent`` rows and reconciles each one,
tolerating failures. A row that keeps failing is retried with exponential
backoff up to ``max_attempts``, after which it is a dead-letter the operator can
inspect and replay (routers/admin.py). One bad event never stalls the queue.

The classification helpers are pure and unit-tested; ``process_pending_events``
is the thin async glue over them and the already-tested ``reconcile_subscription``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WebhookEvent
from app.services.webhooks import reconcile_subscription

# Default retry ceiling before an event is treated as a dead-letter. Overridable
# via Settings.webhook_max_attempts so ops can tune it without a code change.
DEFAULT_MAX_ATTEMPTS = 5

# Cap on how many pending rows one worker pass handles, so a backlog drains in
# bounded, observable batches rather than one unbounded transaction.
DEFAULT_BATCH_LIMIT = 100


@dataclass(frozen=True)
class ProcessOutcome:
    """What one worker pass did."""

    processed: int = 0
    failed: int = 0
    dead_lettered: int = 0


def should_retry(*, processed: bool, attempts: int, max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> bool:
    """True if an unprocessed event still has retry budget left."""
    return not processed and attempts < max_attempts


def is_dead_lettered(*, processed: bool, attempts: int, max_attempts: int = DEFAULT_MAX_ATTEMPTS) -> bool:
    """True if an event has exhausted its retries without succeeding."""
    return not processed and attempts >= max_attempts


def backoff_seconds(attempts: int, *, base: int = 30, cap: int = 3600) -> int:
    """Exponential backoff (seconds) before the next retry, given the number of
    attempts already made. ``attempts`` of 0 or 1 yields ``base``; it doubles
    thereafter and is capped so a wedged event never schedules absurdly far out.
    """
    exponent = max(0, attempts - 1)
    return min(cap, base * (2**exponent))


def _redact_error(exc: Exception) -> str:
    """A compact, admin-safe description of a failure. We keep the exception
    class and a short message, never the full repr, so raw payload fragments or
    DSNs are not persisted into the admin-visible ``last_error``."""
    return f"{type(exc).__name__}: {str(exc)[:160]}"


async def process_pending_events(
    session: AsyncSession,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    limit: int = DEFAULT_BATCH_LIMIT,
    now: datetime | None = None,
) -> ProcessOutcome:
    """Reconcile a batch of due, unprocessed, not-yet-dead-lettered events.

    Each event is handled inside its own SAVEPOINT so a failing event's partial
    writes are rolled back and the session stays usable for the failure
    bookkeeping and the next event — one bad event never stalls the queue. Rows
    are claimed with ``FOR UPDATE SKIP LOCKED`` so concurrent workers do not
    double-process. A failure schedules the next retry with exponential backoff
    (``next_attempt_at``). The caller owns the outer transaction/commit.
    """
    now = now or datetime.now(timezone.utc)
    rows = (
        await session.scalars(
            select(WebhookEvent)
            .where(
                WebhookEvent.processed.is_(False),
                WebhookEvent.attempts < max_attempts,
                or_(
                    WebhookEvent.next_attempt_at.is_(None),
                    WebhookEvent.next_attempt_at <= now,
                ),
            )
            .order_by(WebhookEvent.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()

    processed = failed = dead_lettered = 0
    for event in rows:
        try:
            async with session.begin_nested():
                await reconcile_subscription(session, event)
        except Exception as exc:  # noqa: BLE001 - record and continue; the queue must not stall
            event.attempts += 1
            event.last_error = _redact_error(exc)
            event.next_attempt_at = now + timedelta(seconds=backoff_seconds(event.attempts))
            failed += 1
            if is_dead_lettered(processed=False, attempts=event.attempts, max_attempts=max_attempts):
                dead_lettered += 1
        else:
            event.processed = True
            event.last_error = None
            event.next_attempt_at = None
            processed += 1
        await session.flush()

    return ProcessOutcome(processed=processed, failed=failed, dead_lettered=dead_lettered)
