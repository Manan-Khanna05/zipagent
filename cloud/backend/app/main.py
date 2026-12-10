"""FastAPI application factory (spec part 15 hardening)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from app.config import get_settings
from app.errors import SECURITY_HEADERS, unhandled_exception_handler
from app.ratelimit import RateLimitMiddleware
from app.routers import (
    account,
    admin,
    checkout,
    devices,
    health,
    pricing,
    subscriptions,
    webhooks,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add the canonical security headers to every response that passes through."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Fast reject of over-large requests by declared Content-Length. Streaming
    bodies without a length are additionally capped where they are read (e.g. the
    webhook endpoint), and the reverse proxy should also enforce a cap."""

    def __init__(self, app, *, max_bytes: int) -> None:
        super().__init__(app)
        self._max = max_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        length = request.headers.get("content-length")
        if length is not None and length.isdigit() and int(length) > self._max:
            return JSONResponse(
                {"detail": "request too large"}, status_code=413, headers=SECURITY_HEADERS
            )
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()

    if settings.is_prod:
        # Fail fast on misconfiguration that would be unsafe in production.
        if "*" in settings.cors_origins:
            raise RuntimeError("ZA_CORS_ALLOWLIST must not be '*' in production")
        if settings.jwt_secret in {"", "change-me"}:
            raise RuntimeError("ZA_JWT_SECRET must be set to a strong value in production")

    # Interactive docs leak schema detail and are blocked by the strict CSP;
    # disable them in production.
    docs_kwargs: dict = {}
    if settings.is_prod:
        docs_kwargs = {"docs_url": None, "redoc_url": None, "openapi_url": None}

    app = FastAPI(title="ZipAgent Cloud", version="0.1.0", **docs_kwargs)

    app.add_exception_handler(Exception, unhandled_exception_handler)

    # Starlette makes the LAST-added middleware the outermost layer. Order so
    # security headers wrap everything (added first = innermost would miss the
    # 429/413 short-circuits, so those responses carry the headers themselves),
    # and CORS is outermost so cross-origin error responses stay readable.
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(health.router)
    app.include_router(checkout.router)
    app.include_router(pricing.router)
    app.include_router(devices.router)
    app.include_router(subscriptions.router)
    app.include_router(account.router)
    app.include_router(admin.router)
    app.include_router(webhooks.router)
    return app


app = create_app()
