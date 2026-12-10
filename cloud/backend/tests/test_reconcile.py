"""Webhook dead-letter classification tests (spec part 16)."""

from __future__ import annotations

from app.services.reconcile import ProcessOutcome, backoff_seconds, is_dead_lettered, should_retry


def test_retries_while_under_budget():
    assert should_retry(processed=False, attempts=0, max_attempts=5) is True
    assert should_retry(processed=False, attempts=4, max_attempts=5) is True


def test_no_retry_once_processed():
    assert should_retry(processed=True, attempts=0, max_attempts=5) is False


def test_no_retry_at_or_past_max():
    assert should_retry(processed=False, attempts=5, max_attempts=5) is False


def test_dead_lettered_at_max_attempts():
    assert is_dead_lettered(processed=False, attempts=5, max_attempts=5) is True
    assert is_dead_lettered(processed=False, attempts=6, max_attempts=5) is True


def test_not_dead_lettered_under_budget_or_processed():
    assert is_dead_lettered(processed=False, attempts=4, max_attempts=5) is False
    assert is_dead_lettered(processed=True, attempts=9, max_attempts=5) is False


def test_backoff_grows_exponentially():
    assert backoff_seconds(0, base=30) == 30
    assert backoff_seconds(1, base=30) == 30
    assert backoff_seconds(2, base=30) == 60
    assert backoff_seconds(3, base=30) == 120


def test_backoff_capped():
    assert backoff_seconds(100, base=30, cap=3600) == 3600


def test_outcome_defaults_zero():
    assert ProcessOutcome() == ProcessOutcome(processed=0, failed=0, dead_lettered=0)
