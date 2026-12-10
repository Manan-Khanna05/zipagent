"""Ed25519 license token tests (spec parts 5, 17)."""

from __future__ import annotations

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.security.signing import (
    LicenseClaims,
    LicenseTokenError,
    load_public_key_b64,
    public_key_b64,
    sign_token,
    verify_token,
)


def _claims(issued: int) -> LicenseClaims:
    return LicenseClaims(
        key_id="za-dev-1",
        user_id="usr_1",
        license_id="lic_1",
        subscription_id="sub_1",
        plan="pro",
        features=("no_size_cap", "smart_streaming"),
        device_id="dev_1",
        device_limit=2,
        issued_at=issued,
        expires_at=issued + 86_400,
        offline_lease_until=issued + 259_200,
    )


def test_sign_and_verify_roundtrip():
    key = Ed25519PrivateKey.generate()
    pub = load_public_key_b64(public_key_b64(key))
    now = 1_765_000_000
    token = sign_token(key, _claims(now))
    payload = verify_token(pub, token, now=now + 10)
    assert payload["plan"] == "pro"
    assert payload["device_id"] == "dev_1"
    assert payload["limits"]["devices"] == 2


def test_tampered_token_rejected():
    key = Ed25519PrivateKey.generate()
    pub = load_public_key_b64(public_key_b64(key))
    now = 1_765_000_000
    token = sign_token(key, _claims(now))
    payload_b64, sig_b64 = token.split(".")
    # Flip a character in the payload; signature must no longer verify.
    bad = payload_b64[:-1] + ("A" if payload_b64[-1] != "A" else "B") + "." + sig_b64
    with pytest.raises(LicenseTokenError):
        verify_token(pub, bad, now=now + 10)


def test_expired_token_rejected():
    key = Ed25519PrivateKey.generate()
    pub = load_public_key_b64(public_key_b64(key))
    now = 1_765_000_000
    token = sign_token(key, _claims(now))
    with pytest.raises(LicenseTokenError):
        verify_token(pub, token, now=now + 86_400 + 1)


def test_wrong_key_rejected():
    signer = Ed25519PrivateKey.generate()
    other = Ed25519PrivateKey.generate()
    wrong_pub = load_public_key_b64(public_key_b64(other))
    now = 1_765_000_000
    token = sign_token(signer, _claims(now))
    with pytest.raises(LicenseTokenError):
        verify_token(wrong_pub, token, now=now + 10)
