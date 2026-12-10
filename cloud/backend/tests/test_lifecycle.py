"""Subscription lifecycle state-machine tests (spec parts 10, 17)."""

from __future__ import annotations

from app.services import lifecycle as lc

NOW = 1_765_000_000
DAY = 86_400


def _active(period_end: int | None = NOW + 30 * DAY) -> lc.LifecycleState:
    return lc.LifecycleState(status="active", current_period_end=period_end)


def test_created_trialing_is_entitled():
    state = lc.apply_event(
        lc.LifecycleState(status="free"),
        event_type="subscription.created",
        payload_status="trialing",
        occurred_at=NOW,
        period_end=NOW + 7 * DAY,
    )
    assert state.status == "trialing"
    assert lc.is_entitled(state, NOW + DAY)


def test_renewal_extends_period_and_clears_grace():
    past_due = lc.LifecycleState(status="past_due", grace_until=NOW + DAY)
    renewed = lc.apply_event(
        past_due,
        event_type="transaction.completed",
        occurred_at=NOW,
        period_end=NOW + 30 * DAY,
    )
    assert renewed.status == "active"
    assert renewed.grace_until is None
    assert renewed.current_period_end == NOW + 30 * DAY
    assert lc.is_entitled(renewed, NOW + DAY)


def test_payment_failed_opens_grace_then_restricts():
    failed = lc.apply_event(_active(), event_type="transaction.payment_failed", occurred_at=NOW)
    assert failed.status == "past_due"
    assert failed.grace_until == NOW + lc.GRACE_SECONDS
    # Entitled during grace...
    assert lc.is_entitled(failed, NOW + DAY)
    # ...restricted once grace elapses (account kept, not entitled).
    assert not lc.is_entitled(failed, NOW + lc.GRACE_SECONDS + 1)
    assert lc.effective_status(failed, NOW + lc.GRACE_SECONDS + 1) == "past_due"


def test_cancel_keeps_access_until_period_end_then_expires():
    period_end = NOW + 10 * DAY
    canceled = lc.apply_event(
        _active(period_end),
        event_type="subscription.canceled",
        occurred_at=NOW,
        period_end=period_end,
    )
    assert canceled.status == "canceled"
    assert canceled.cancel_at_period_end
    assert lc.is_entitled(canceled, period_end - DAY)
    assert not lc.is_entitled(canceled, period_end + 1)
    assert lc.effective_status(canceled, period_end + 1) == "expired"


def test_pause_removes_entitlement_resume_restores():
    paused = lc.apply_event(_active(), event_type="subscription.paused", occurred_at=NOW)
    assert paused.status == "paused"
    assert not lc.is_entitled(paused, NOW + DAY)
    resumed = lc.apply_event(paused, event_type="subscription.resumed", occurred_at=NOW + 2 * DAY)
    assert resumed.status == "active"
    assert lc.is_entitled(resumed, NOW + 3 * DAY)


def test_unknown_payload_status_keeps_current():
    state = lc.apply_event(
        _active(),
        event_type="subscription.updated",
        payload_status="bogus",
        occurred_at=NOW,
    )
    assert state.status == "active"
