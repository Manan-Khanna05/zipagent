"""In-process fixed-window HTTP rate limiting (spec part 15).

Per-client-IP fixed window. The counter logic is pure (clock injected) so it is
unit-testable; the middleware is thin glue over it.

Scope notes (see cloud/docs/HARDENING.md):
- In-process, so correct for a single worker. With N workers the effective limit
  is N x the configured value; a global limit needs a shared store (Redis) or
  enforcement at the edge.
- The client IP is ``request.client.host``. Behind a reverse proxy this is the
  proxy's IP unless uvicorn runs with ``--proxy-headers --forwarded-allow-ips``
  set to the proxy, which makes it the real client IP. Do NOT trust a raw
  X-Forwarded-For here (spoofable).
- Signature-verified webhook paths are exempt so a provider burst is not 429'd.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.errors import SECURITY_HEADERS

WINDOW_SECONDS = 60

# Paths never rate limited: liveness probe and the signature-verified webhook.
_EXEMPT_PATHS = frozenset({"/healthz"})
_EXEMPT_PREFIXES = ("/v1/webhooks/",)

# Bound memory: once this many distinct keys are tracked, drop stale windows.
_MAX_KEYS = 50_000


@dataclass
class _Window:
    bucket: int
    count: int


class FixedWindowRateLimiter:
    """Fixed-window per-key counter. ``limit_per_minute <= 0`` disables it."""

    def __init__(self, limit_per_minute: int, *, window_seconds: int = WINDOW_SECONDS) -> None:
        self._limit = limit_per_minute
        self._window = window_seconds
        self._windows: dict[str, _Window] = {}

    def _evict_stale(self, bucket: int) -> None:
        """Drop windows from previous buckets so the dict cannot grow without
        bound under IP churn."""
        stale = [key for key, w in self._windows.items() if w.bucket != bucket]
        for key in stale:
            del self._windows[key]

    def allow(self, key: str, now: float) -> bool:
        """Record one request for ``key`` at ``now``; return whether it is within
        the limit for the current window."""
        if self._limit <= 0:
            return True
        bucket = int(now) // self._window
        if len(self._windows) > _MAX_KEYS:
            self._evict_stale(bucket)
        window = self._windows.get(key)
        if window is None or window.bucket != bucket:
            self._windows[key] = _Window(bucket=bucket, count=1)
            return True
        if window.count >= self._limit:
            return False
        window.count += 1
        return True

    def retry_after(self, now: float) -> int:
        """Seconds until the current window rolls over."""
        return self._window - (int(now) % self._window)


def _is_exempt(path: str) -> bool:
    return path in _EXEMPT_PATHS or path.startswith(_EXEMPT_PREFIXES)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, *, limit_per_minute: int) -> None:
        super().__init__(app)
        self._limiter = FixedWindowRateLimiter(limit_per_minute)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if _is_exempt(request.url.path):
            return await call_next(request)
        key = request.client.host if request.client else "unknown"
        now = time.time()
        if not self._limiter.allow(key, now):
            retry = self._limiter.retry_after(now)
            return JSONResponse(
                {"detail": "rate limit exceeded"},
                status_code=429,
                headers={"Retry-After": str(retry), **SECURITY_HEADERS},
            )
        return await call_next(request)
