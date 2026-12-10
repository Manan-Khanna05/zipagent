"""Minimal JWT auth for the API (access tokens).

Full registration/login/refresh/session-revocation is a later milestone; this
provides signed short-lived access tokens and a FastAPI dependency that the
checkout and device endpoints use to identify the caller. The client never
receives any Paddle secret.
"""

from __future__ import annotations

import time
from functools import lru_cache

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt

from app.config import Settings, get_settings

ALGORITHM = "HS256"
ISSUER = "zipagent-cloud"


@lru_cache
def _pwd_context():
    # Built lazily so importing this module never requires the argon2 backend.
    from passlib.context import CryptContext

    return CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(plain: str) -> str:
    return _pwd_context().hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _pwd_context().verify(plain, hashed)
    except Exception:
        return False


def create_access_token(
    settings: Settings,
    user_id: str,
    now: int | None = None,
    *,
    role: str = "user",
    amr: list[str] | None = None,
) -> str:
    """Mint an access token. ``role`` and ``amr`` (authentication methods, e.g.
    ``["pwd", "mfa"]``) are embedded so the admin dependency can enforce RBAC +
    MFA without a DB round-trip on every request."""
    issued = int(time.time()) if now is None else now
    claims: dict = {
        "sub": user_id,
        "iss": ISSUER,
        "iat": issued,
        "exp": issued + settings.access_token_ttl_seconds,
        "role": role,
    }
    if amr:
        claims["amr"] = amr
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(settings: Settings, token: str) -> dict:
    """Return the full verified claim set. Raises JWTError on any problem."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        options={"require": ["exp", "iat", "sub", "iss"]},
    )


def decode_access_token(settings: Settings, token: str) -> str:
    """Return the user id (sub). Raises JWTError on any problem."""
    return str(decode_token(settings, token)["sub"])


def _bearer(authorization: str) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    return token


async def get_current_user_id(
    authorization: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> str:
    token = _bearer(authorization)
    try:
        return decode_access_token(settings, token)
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc


async def require_admin(
    authorization: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> str:
    """Admin-only dependency: the token must assert the ``admin`` role AND an MFA
    factor (``amr`` contains ``"mfa"``). Returns the admin user id."""
    token = _bearer(authorization)
    try:
        claims = decode_token(settings, token)
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc
    if claims.get("role") != "admin" or "mfa" not in (claims.get("amr") or []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin MFA session required")
    return str(claims["sub"])
