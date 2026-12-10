"""Production-safe error responses + the canonical security headers (spec 15).

An unhandled exception must never leak a stack trace, exception type, or message
to the client in production. The server logs the full detail; the client gets a
generic body. In dev the body includes the detail to aid debugging.

SECURITY_HEADERS lives here (not in main) so both the response middleware and
this exception handler apply the same set — a 500 produced by Starlette's outer
error middleware still carries them.
"""

from __future__ import annotations

import logging

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config import get_settings

logger = logging.getLogger("zipagent.errors")

GENERIC_MESSAGE = "internal server error"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    # This is a JSON API that loads no resources; lock the browser down fully so
    # a response can never be coerced into executing anything.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
}


def error_body(exc: Exception, *, is_prod: bool) -> dict[str, str]:
    """The response body for an unhandled exception."""
    if is_prod:
        return {"detail": GENERIC_MESSAGE}
    return {"detail": f"{type(exc).__name__}: {exc}"}


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full detail server-side only; never in the response in prod.
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        error_body(exc, is_prod=get_settings().is_prod),
        status_code=500,
        headers=SECURITY_HEADERS,
    )
