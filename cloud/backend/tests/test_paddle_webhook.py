"""Webhook signature verification tests (spec parts 9, 17)."""

from __future__ import annotations

import hashlib
import hmac

import pytest

from app.security.paddle_webhook import WebhookVerificationError, verify_signature

SECRET = "pdl_ntfset_test_secret"
BODY = b'{"event_id":"evt_1","event_type":"transaction.completed","data":{}}'


def _sign(ts: int, body: bytes, secret: str = SECRET) -> str:
    payload = f"{ts}:".encode() + body
    digest = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={digest}"


def test_valid_signature_passes():
    now = 1_765_000_000
    header = _sign(now, BODY)
    parsed = verify_signature(
        raw_body=BODY, signature_header=header, secret=SECRET, tolerance_seconds=300, now=now
    )
    assert parsed.ts == now


def test_tampered_body_rejected():
    now = 1_765_000_000
    header = _sign(now, BODY)
    with pytest.raises(WebhookVerificationError):
        verify_signature(
            raw_body=BODY + b"x",
            signature_header=header,
            secret=SECRET,
            tolerance_seconds=300,
            now=now,
        )


def test_wrong_secret_rejected():
    now = 1_765_000_000
    header = _sign(now, BODY, secret="wrong")
    with pytest.raises(WebhookVerificationError):
        verify_signature(
            raw_body=BODY, signature_header=header, secret=SECRET, tolerance_seconds=300, now=now
        )


def test_stale_timestamp_rejected_replay():
    signed_at = 1_765_000_000
    header = _sign(signed_at, BODY)
    # A replay 10 minutes later with a 5-minute tolerance must be rejected even
    # though the HMAC itself is valid.
    with pytest.raises(WebhookVerificationError):
        verify_signature(
            raw_body=BODY,
            signature_header=header,
            secret=SECRET,
            tolerance_seconds=300,
            now=signed_at + 600,
        )


def test_missing_header_rejected():
    with pytest.raises(WebhookVerificationError):
        verify_signature(
            raw_body=BODY, signature_header="", secret=SECRET, tolerance_seconds=300, now=1
        )


def test_unconfigured_secret_rejected():
    with pytest.raises(WebhookVerificationError):
        verify_signature(
            raw_body=BODY, signature_header=_sign(1, BODY), secret="", tolerance_seconds=300, now=1
        )


# --- reconcile sub-id resolution (spec parts 10, 11) ------------------------

from app.services.webhooks import subscription_id_of  # noqa: E402


def test_subscription_id_from_subscription_event():
    # Subscription events carry the subscription id as data.id.
    assert subscription_id_of({"id": "sub_123"}) == "sub_123"


def test_subscription_id_from_transaction_event():
    # Transaction events carry the subscription id as subscription_id; data.id is
    # the transaction id and must not be used to look up the subscription.
    data = {"id": "txn_999", "subscription_id": "sub_123"}
    assert subscription_id_of(data) == "sub_123"


def test_subscription_id_none_when_absent():
    assert subscription_id_of({}) is None
