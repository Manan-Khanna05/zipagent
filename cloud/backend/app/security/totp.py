"""RFC 6238 TOTP, standard-library only (spec part 14: admin MFA).

Used to enroll and verify an authenticator-app second factor for admin accounts.
Kept dependency-free and pure (no DB, no clock of its own: the caller passes the
time) so verification is deterministically unit-testable against the RFC 6238
test vectors.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote, urlencode

DEFAULT_STEP = 30
DEFAULT_DIGITS = 6
DEFAULT_ALGORITHM = "sha1"  # what authenticator apps use


def generate_secret(num_bytes: int = 20) -> str:
    """A fresh base32 secret (no padding), suitable for an authenticator app."""
    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def _b32_decode(secret: str) -> bytes:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def _hotp(secret: str, counter: int, digits: int, algorithm: str) -> str:
    key = _b32_decode(secret)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, getattr(hashlib, algorithm)).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def totp(
    secret: str,
    for_time: int,
    *,
    step: int = DEFAULT_STEP,
    digits: int = DEFAULT_DIGITS,
    algorithm: str = DEFAULT_ALGORITHM,
) -> str:
    """The TOTP code for ``secret`` at epoch-second ``for_time``."""
    return _hotp(secret, for_time // step, digits, algorithm)


def verify(
    secret: str,
    code: str,
    for_time: int,
    *,
    step: int = DEFAULT_STEP,
    digits: int = DEFAULT_DIGITS,
    algorithm: str = DEFAULT_ALGORITHM,
    window: int = 1,
) -> bool:
    """Whether ``code`` is valid at ``for_time``, allowing +/-``window`` steps of
    clock skew. Comparison is constant-time."""
    candidate = (code or "").strip()
    if not candidate:
        return False
    counter = for_time // step
    for drift in range(-window, window + 1):
        expected = _hotp(secret, counter + drift, digits, algorithm)
        if hmac.compare_digest(expected, candidate):
            return True
    return False


def provisioning_uri(secret: str, *, account_name: str, issuer: str) -> str:
    """An ``otpauth://`` URI for an authenticator-app QR code."""
    label = quote(f"{issuer}:{account_name}")
    params = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": DEFAULT_ALGORITHM.upper(),
            "digits": DEFAULT_DIGITS,
            "period": DEFAULT_STEP,
        }
    )
    return f"otpauth://totp/{label}?{params}"
