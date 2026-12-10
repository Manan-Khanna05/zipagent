"""Device-limit and abuse-decision tests (spec parts 6, 17)."""

from __future__ import annotations

from app.services import devices as dev


def test_device_limit_from_plan():
    assert dev.device_limit_for_plan("free") == 1
    assert dev.device_limit_for_plan("pro") == 2
    assert dev.device_limit_for_plan("power") == 5
    assert dev.device_limit_for_plan("nope") == 1


def test_can_activate_respects_limit():
    assert dev.can_activate(2, 0)
    assert dev.can_activate(2, 1)
    assert not dev.can_activate(2, 2)


def test_remaining_slots_never_negative():
    assert dev.remaining_slots(2, 0) == 2
    assert dev.remaining_slots(2, 3) == 0


def test_decide_activation_limit_reached():
    d = dev.decide_activation(limit=2, active_count=2, already_active=False, recent_activations=0)
    assert not d.allowed
    assert d.reason == "limit_reached"


def test_decide_activation_allows_within_limit():
    d = dev.decide_activation(limit=2, active_count=1, already_active=False, recent_activations=0)
    assert d.allowed
    assert d.reason == "activated"
    assert d.remaining == 0


def test_reactivation_is_idempotent_and_free():
    d = dev.decide_activation(limit=2, active_count=2, already_active=True, recent_activations=99)
    assert d.allowed
    assert d.reason == "already_active"


def test_rate_limit_blocks_new_activation():
    d = dev.decide_activation(
        limit=5, active_count=0, already_active=False, recent_activations=dev.ACTIVATION_MAX_PER_WINDOW
    )
    assert not d.allowed
    assert d.reason == "rate_limited"


def test_new_install_id_is_opaque_and_unique():
    a, b = dev.new_install_id(), dev.new_install_id()
    assert a.startswith("ins_") and len(a) > 20
    assert a != b
