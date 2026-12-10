"""Localized pricing endpoint (spec part 3).

Returns Paddle-localized, tax-correct prices for the wired plans, chosen by the
caller's country (explicit override or, absent that, left to Paddle). The server
never computes FX; Paddle PricePreview is authoritative.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.config import Settings, get_settings
from app.paddle_client import PaddleClient, PaddleError, PaddleNotConfigured
from app.services import pricing_preview

router = APIRouter(prefix="/v1/pricing", tags=["pricing"])


class PreviewLineOut(BaseModel):
    plan_id: str
    billing_cycle: str
    currency: str
    total: str
    subtotal: str
    tax: str


class PreviewOut(BaseModel):
    country_code: str | None
    lines: list[PreviewLineOut]


@router.get("/preview", response_model=PreviewOut)
async def preview(
    country_code: str | None = Query(default=None, max_length=2),
    settings: Settings = Depends(get_settings),
) -> PreviewOut:
    price_ids = list(pricing_preview.wired_price_ids().keys())
    if not price_ids:
        # No Paddle prices wired yet: be honest rather than invent amounts.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "no Paddle prices configured; complete cloud/docs/PADDLE_SANDBOX_SETUP.md",
        )

    paddle = PaddleClient(settings)
    body = pricing_preview.build_preview_request(price_ids, country_code)
    try:
        data = await paddle.price_preview(body)
    except PaddleNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    except PaddleError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "pricing provider error") from exc

    lines = [
        PreviewLineOut(
            plan_id=line.plan_id,
            billing_cycle=line.billing_cycle,
            currency=line.currency,
            total=line.total,
            subtotal=line.subtotal,
            tax=line.tax,
        )
        for line in pricing_preview.parse_preview(data)
    ]
    return PreviewOut(country_code=country_code, lines=lines)
