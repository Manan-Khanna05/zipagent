"""Paddle webhook endpoint (spec part 9).

Verifies the signature against the RAW request body before doing anything else,
then stores the event (deduped). Reconciliation runs asynchronously; a verified
but not-yet-processed event still returns 200 so Paddle does not retry forever.
An invalid signature returns 400 and changes no state.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.security.paddle_webhook import WebhookVerificationError, verify_signature
from app.services.webhooks import DuplicateEvent, store_event

logger = logging.getLogger("zipagent.webhooks")
router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/paddle")
async def paddle_webhook(
    request: Request,
    response: Response,
    paddle_signature: str = Header(default="", alias="Paddle-Signature"),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    # Read the raw body with a hard cap. This endpoint is unauthenticated until
    # the signature check below, so bound the read to avoid a memory-exhaustion
    # DoS from a large or chunked body (spec 15).
    raw_body = b""
    async for chunk in request.stream():
        raw_body += chunk
        if len(raw_body) > settings.max_body_bytes:
            response.status_code = 413
            return {"status": "too large"}

    try:
        verify_signature(
            raw_body=raw_body,
            signature_header=paddle_signature,
            secret=settings.paddle_webhook_secret,
            tolerance_seconds=settings.paddle_webhook_tolerance_seconds,
        )
    except WebhookVerificationError as exc:
        # Do not leak detail to the sender; log server-side only.
        logger.warning("rejected paddle webhook: %s", exc)
        response.status_code = 400
        return {"status": "rejected"}

    body = json.loads(raw_body.decode())
    event_id = body.get("event_id") or body.get("notification_id") or ""
    event_type = body.get("event_type", "")
    if not event_id:
        response.status_code = 400
        return {"status": "missing event id"}

    try:
        await store_event(session, event_id=event_id, event_type=event_type, raw_body=raw_body)
    except DuplicateEvent:
        return {"status": "duplicate"}

    # Reconciliation is handled by the worker reading unprocessed rows.
    return {"status": "accepted"}
