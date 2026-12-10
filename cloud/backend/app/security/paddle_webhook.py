"""Paddle webhook signature verification (spec part 9).

Paddle signs each notification with an HMAC-SHA256 over ``{ts}:{raw_body}`` using
the destination's endpoint secret, and sends it in the ``Paddle-Signature``
header as ``ts=<unix>;h1=<hex>``. We MUST verify against the exact raw bytes of
the request body (not a re-serialized copy), within a timestamp tolerance, using
a constant-time comparison. An invalid signature means the request is rejected
and no state changes.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass


class WebhookVerificationError(Exception):
    """Raised when a Paddle webhook signature cannot be verified."""


@dataclass(frozen=True)
class ParsedSignature:
    ts: int
    h1: str


def parse_signature_header(header: str) -> ParsedSignature:
    """Parse ``ts=...;h1=...``. Unknown parts are ignored for forward-compat."""
    if not header:
        raise WebhookVerificationError("missing Paddle-Signature header")

    parts: dict[str, str] = {}
    for segment in header.split(";"):
        key, sep, value = segment.partition("=")
        if sep:
            parts[key.strip()] = value.strip()

    ts_raw = parts.get("ts")
    h1 = parts.get("h1")
    if not ts_raw or not h1:
        raise WebhookVerificationError("Paddle-Signature missing ts or h1")
    try:
        ts = int(ts_raw)
    except ValueError as exc:
        raise WebhookVerificationError("Paddle-Signature ts is not an integer") from exc
    return ParsedSignature(ts=ts, h1=h1)


def _expected_hmac(secret: str, ts: int, raw_body: bytes) -> str:
    signed_payload = f"{ts}:".encode() + raw_body
    return hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()


def verify_signature(
    *,
    raw_body: bytes,
    signature_header: str,
    secret: str,
    tolerance_seconds: int,
    now: int | None = None,
) -> ParsedSignature:
    """Verify a Paddle webhook. Returns the parsed signature on success.

    Raises WebhookVerificationError on any failure (bad header, stale timestamp,
    or signature mismatch). The caller must treat any exception as a hard reject.
    """
    if not secret:
        raise WebhookVerificationError("webhook secret is not configured")

    parsed = parse_signature_header(signature_header)
    current = int(time.time()) if now is None else now

    # Reject timestamps outside the tolerance window in either direction. This
    # blocks replay of an old captured request and clock-skew abuse.
    if abs(current - parsed.ts) > tolerance_seconds:
        raise WebhookVerificationError("webhook timestamp outside tolerance window")

    expected = _expected_hmac(secret, parsed.ts, raw_body)
    if not hmac.compare_digest(expected, parsed.h1):
        raise WebhookVerificationError("webhook signature mismatch")

    return parsed
