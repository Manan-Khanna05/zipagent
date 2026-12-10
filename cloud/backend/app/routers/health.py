"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/v1/catalog")
async def catalog_public() -> dict:
    """Public plan catalog for the pricing page. No amounts are trusted from the
    client; this is display metadata only. Paddle PricePreview is authoritative
    for the charged amount."""
    from app import catalog

    s = get_settings()
    plans = []
    for plan in catalog.PLANS.values():
        plans.append(
            {
                "plan_id": plan.plan_id,
                "name": plan.name,
                "device_limit": plan.device_limit,
                "features": list(plan.features),
                "future_features": list(plan.future_features),
            }
        )
    return {"env": s.env, "paddle_client_token": s.paddle_client_token, "plans": plans}
