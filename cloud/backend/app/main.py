"""FastAPI application factory (spec part 15 hardening)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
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

# Reject oversized bodies early (spec 15: request-size limits). Paddle webhooks
# are small; a generous cap still blocks abuse.
MAX_BODY_BYTES = 1_000_000

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        length = request.headers.get("content-length")
        if length is not None and length.isdigit() and int(length) > MAX_BODY_BYTES:
            from starlette.responses import JSONResponse

            return JSONResponse({"detail": "request too large"}, status_code=413)
        return await call_next(request)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="ZipAgent Cloud", version="0.1.0")

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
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
