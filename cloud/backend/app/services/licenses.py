"""License token issuance (spec part 5).

A token is issued only for an entitled subscription (the webhook processor is
what moves a subscription into an entitled state after a confirmed payment).
Issuance signs an Ed25519 token bound to one device, with a short online TTL and
a hard offline lease (<=72h).

Key selection:
- dev: a local PEM from ``ZA_LICENSE_SIGNING_KEY``.
- prod: a KMS-held key (adapter not implemented in this scaffold; raises so we
  never silently fall back to an insecure local key in production).
"""

from __future__ import annotations

import time

from app.config import Settings
from app.security.signing import (
    Ed25519PrivateKey,
    LicenseClaims,
    LicenseTokenError,
    load_private_key,
    sign_token,
)

ENTITLED_STATUSES = frozenset({"active", "trialing"})


def _load_signing_key(settings: Settings) -> Ed25519PrivateKey:
    if settings.is_prod:
        # The KMS sign adapter is a later milestone. Refuse rather than use a
        # local key in production.
        raise LicenseTokenError("production signing must use KMS; not configured")
    if not settings.license_signing_key:
        raise LicenseTokenError("ZA_LICENSE_SIGNING_KEY is not set (dev signing)")
    return load_private_key(settings.license_signing_key)


def issue_token(
    *,
    settings: Settings,
    user_id: str,
    license_id: str,
    subscription_id: str,
    subscription_status: str,
    plan_id: str,
    features: tuple[str, ...],
    device_id: str,
    device_limit: int,
    now: int | None = None,
) -> str:
    """Produce a signed license token. Raises if the subscription is not
    entitled or signing is not configured."""
    if subscription_status not in ENTITLED_STATUSES:
        raise LicenseTokenError(f"subscription status {subscription_status!r} is not entitled")

    issued_at = int(time.time()) if now is None else now
    expires_at = issued_at + settings.license_ttl_seconds
    offline_lease_until = issued_at + settings.offline_lease_seconds_capped

    claims = LicenseClaims(
        key_id=settings.license_key_id,
        user_id=user_id,
        license_id=license_id,
        subscription_id=subscription_id,
        plan=plan_id,
        features=features,
        device_id=device_id,
        device_limit=device_limit,
        issued_at=issued_at,
        expires_at=expires_at,
        offline_lease_until=offline_lease_until,
    )
    return sign_token(_load_signing_key(settings), claims)
