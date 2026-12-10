"""Ed25519 license token signing and verification (spec part 5).

A token is ``base64url(payload_json) + "." + base64url(signature)``. The payload
is canonical JSON (sorted keys, no spaces) so the signed bytes are reproducible.

The private key lives only in cloud KMS in production. For dev, a local PEM may
be supplied via ``ZA_LICENSE_SIGNING_KEY``. The verifying side (this module's
``verify_token`` and the Rust app) only needs the public key.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

TOKEN_VERSION = 1


class LicenseTokenError(Exception):
    """Raised when a license token cannot be produced or verified."""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def load_private_key(pem: str) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise LicenseTokenError("signing key is not Ed25519")
    return key


def load_public_key_b64(raw_b64: str) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(_b64url_decode(raw_b64))


def public_key_b64(private_key: Ed25519PrivateKey) -> str:
    raw = private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return _b64url_encode(raw)


@dataclass(frozen=True)
class LicenseClaims:
    key_id: str
    user_id: str
    license_id: str
    subscription_id: str
    plan: str
    features: tuple[str, ...]
    device_id: str
    device_limit: int
    issued_at: int
    expires_at: int
    offline_lease_until: int
    product: str = "zipagent"
    version: int = TOKEN_VERSION

    def to_payload(self) -> dict:
        return {
            "v": self.version,
            "key_id": self.key_id,
            "user_id": self.user_id,
            "license_id": self.license_id,
            "product": self.product,
            "subscription_id": self.subscription_id,
            "plan": self.plan,
            "features": list(self.features),
            "device_id": self.device_id,
            "limits": {"devices": self.device_limit},
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "offline_lease_until": self.offline_lease_until,
        }


def sign_token(private_key: Ed25519PrivateKey, claims: LicenseClaims) -> str:
    payload = _canonical(claims.to_payload())
    signature = private_key.sign(payload)
    return f"{_b64url_encode(payload)}.{_b64url_encode(signature)}"


def verify_token(public_key: Ed25519PublicKey, token: str, *, now: int | None = None) -> dict:
    """Verify signature + expiry. Returns the payload dict on success.

    Raises LicenseTokenError on a malformed token, bad signature, or expiry.
    Device-id and plan checks are the caller's responsibility (they need state).
    """
    try:
        payload_b64, sig_b64 = token.split(".", 1)
    except ValueError as exc:
        raise LicenseTokenError("malformed token") from exc

    payload_bytes = _b64url_decode(payload_b64)
    signature = _b64url_decode(sig_b64)
    try:
        public_key.verify(signature, payload_bytes)
    except InvalidSignature as exc:
        raise LicenseTokenError("invalid signature") from exc

    payload = json.loads(payload_bytes)
    current = int(time.time()) if now is None else now
    if current >= int(payload.get("expires_at", 0)):
        raise LicenseTokenError("token expired")
    return payload
