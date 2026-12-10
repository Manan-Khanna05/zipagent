"""Subscription lifecycle state machine (spec part 10).

States: free | trialing | active | past_due | paused | canceled | expired.

This module is pure (no DB, no I/O) so every transition and the entitlement
decision are unit-testable. The reconciliation step in ``services.webhooks``
maps Paddle events onto these transitions and persists the result.

Rules implemented:
- A successful renewal (transaction completed/paid) extends the period and
  returns the subscription to active, clearing any grace.
- A failed payment moves active -> past_due and opens a disclosed grace window
  (~3 days). During grace the subscription stays entitled; after grace it is
  restricted (not entitled) but the account and history are kept.
- A cancellation takes effect at period end: access continues until then, after
  which the effective status is expired.
- Pause removes entitlement; resume restores active.
- Provider-managed retries drive the Paddle status; we never double-charge and
  never revoke a paid subscription over a single delayed webhook (the caller
  reconciles by occurred_at ordering).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

# Disclosed grace after a failed payment before access is restricted.
GRACE_SECONDS = 3 * 24 * 3600

ENTITLED = frozenset({"active", "trialing"})
KNOWN_STATUSES = frozenset(
    {"free", "trialing", "active", "past_due", "paused", "canceled", "expired"}
)

# Paddle event type -> internal status (None means "take status from payload").
EVENT_STATUS = {
    "subscription.created": None,
    "subscription.activated": "active",
    "subscription.updated": None,
    "subscription.canceled": "canceled",
    "subscription.paused": "paused",
    "subscription.resumed": "active",
    "transaction.completed": "active",
    "transaction.paid": "active",
    "transaction.payment_failed": "past_due",
}


@dataclass(frozen=True)
class LifecycleState:
    status: str
    current_period_end: int | None = None  # epoch seconds
    grace_until: int | None = None  # epoch seconds, set while past_due
    cancel_at_period_end: bool = False


def apply_event(
    state: LifecycleState,
    *,
    event_type: str,
    payload_status: str | None = None,
    occurred_at: int,
    period_end: int | None = None,
) -> LifecycleState:
    """Return the new state after applying one Paddle event.

    ``occurred_at`` and ``period_end`` are epoch seconds. ``payload_status`` is
    Paddle's own subscription status when the event carries one.
    """
    if event_type == "transaction.payment_failed":
        return replace(state, status="past_due", grace_until=occurred_at + GRACE_SECONDS)

    if event_type in ("transaction.completed", "transaction.paid"):
        # Successful (renewal) payment: back to active, grace cleared, period
        # extended if the event told us the new period end.
        return replace(
            state,
            status="active",
            grace_until=None,
            current_period_end=period_end or state.current_period_end,
        )

    if event_type == "subscription.canceled":
        # Access continues until the current period end.
        return replace(
            state,
            status="canceled",
            cancel_at_period_end=True,
            current_period_end=period_end or state.current_period_end,
        )

    if event_type == "subscription.paused":
        return replace(state, status="paused", grace_until=None)

    if event_type == "subscription.resumed":
        return replace(state, status="active", grace_until=None, cancel_at_period_end=False)

    # created / updated / activated: trust the mapped or payload status.
    mapped = EVENT_STATUS.get(event_type, None)
    new_status = mapped or payload_status or state.status
    if new_status not in KNOWN_STATUSES:
        new_status = state.status
    return replace(
        state,
        status=new_status,
        current_period_end=period_end or state.current_period_end,
    )


def is_entitled(state: LifecycleState, now: int) -> bool:
    """Whether the subscription currently grants paid features."""
    if state.status in ENTITLED:
        return True
    if state.status == "past_due":
        # Entitled only within the disclosed grace window.
        return state.grace_until is not None and now < state.grace_until
    if state.status == "canceled":
        # Keep access until the paid period actually ends.
        return (
            state.cancel_at_period_end
            and state.current_period_end is not None
            and now < state.current_period_end
        )
    return False


def effective_status(state: LifecycleState, now: int) -> str:
    """The display/enforcement status, resolving time-based transitions that no
    webhook announces (grace expiry, end of a canceled period)."""
    if state.status == "past_due" and state.grace_until is not None and now >= state.grace_until:
        return "past_due"  # restricted: still past_due, but is_entitled() is False
    if (
        state.status == "canceled"
        and state.current_period_end is not None
        and now >= state.current_period_end
    ):
        return "expired"
    return state.status
