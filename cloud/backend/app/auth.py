"""Minimal JWT auth for the API (access tokens).

Full registration/login/refresh/session-revocation is a later milestone; this
provides signed short-lived access tokens and a FastAPI dependency that the
checkout and device endpoints use to identify the caller. The client never
receives any Paddle secret.
"""

from __future__ import annotations

import time

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt

from app.config import Settings, get_settings

ALGORITHM = "HS256"
ISSUER = "zipagent-cloud"


def create_access_token(settings: Settings, user_id: str, now: int | None = None) -> str:
    issued = int(time.time()) if now is None else now
    claims = {
        "sub": user_id,
        "iss": ISSUER,
        "iat": issued,
        "exp": issued + settings.access_token_ttl_seconds,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(settings: Settings, token: str) -> str:
    """Return the user id (sub). Raises JWTError on any problem."""
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[ALGORITHM],
        issuer=ISSUER,
        options={"require": ["exp", "iat", "sub", "iss"]},
    )
    return str(payload["sub"])


async def get_current_user_id(
    authorization: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> str:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        return decode_access_token(settings, token)
    except JWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from exc
