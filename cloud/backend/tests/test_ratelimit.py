"""Fixed-window rate limiter tests (spec part 15)."""

from __future__ import annotations

from app.ratelimit import FixedWindowRateLimiter


def test_allows_up_to_limit_then_blocks():
    rl = FixedWindowRateLimiter(3)
    assert [rl.allow("ip", 100.0) for _ in range(3)] == [True, True, True]
    assert rl.allow("ip", 100.0) is False


def test_window_resets_on_next_bucket():
    rl = FixedWindowRateLimiter(1, window_seconds=60)
    assert rl.allow("ip", 0.0) is True
    assert rl.allow("ip", 1.0) is False  # same window
    assert rl.allow("ip", 60.0) is True  # next window


def test_keys_are_isolated():
    rl = FixedWindowRateLimiter(1)
    assert rl.allow("a", 0.0) is True
    assert rl.allow("b", 0.0) is True
    assert rl.allow("a", 0.0) is False


def test_zero_limit_disables():
    rl = FixedWindowRateLimiter(0)
    assert all(rl.allow("ip", 0.0) for _ in range(100))


def test_retry_after_counts_down_within_window():
    rl = FixedWindowRateLimiter(1, window_seconds=60)
    assert rl.retry_after(0.0) == 60
    assert rl.retry_after(1.0) == 59
    assert rl.retry_after(59.0) == 1
