"""Device endpoints (spec parts 5, 6).

Self-service registration/activation, listing and deactivation. Activating a
device issues the signed, device-bound license token for the user's active
license. All endpoints require the caller's bearer token.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import catalog
from app.auth import get_current_user_id
from app.config import Settings, get_settings
from app.db import get_session
from app.models import License, Subscription
from app.security.signing import LicenseTokenError
from app.services import devices as dev
from app.services import licenses as lic

router = APIRouter(prefix="/v1/devices", tags=["devices"])


class RegisterRequest(BaseModel):
    install_id: str = Field(min_length=8, max_length=64)
    name: str | None = Field(default=None, max_length=128)
    platform: str | None = Field(default=None, max_length=32)


class DeviceOut(BaseModel):
    id: str
    install_id: str
    name: str | None
    platform: str | None
    status: str


class RegisterResponse(BaseModel):
    device: DeviceOut
    license_token: str
    remaining_slots: int


async def _active_license(session: AsyncSession, user_id: str) -> License:
    license_row = await session.scalar(
        select(License).where(License.user_id == user_id, License.status == "active")
    )
    if license_row is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "no active license for this user")
    return license_row


@router.post("", response_model=RegisterResponse)
async def register(
    body: RegisterRequest,
    user_id: str = Depends(get_current_user_id),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> RegisterResponse:
    license_row = await _active_license(session, user_id)
    subscription = await session.get(Subscription, license_row.subscription_id)
    if subscription is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "license has no subscription")

    try:
        device = await dev.register_device(
            session,
            user_id=user_id,
            license_row=license_row,
            install_id=body.install_id,
            name=body.name,
            platform=body.platform,
        )
    except dev.DeviceLimitReached as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except dev.RateLimited as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from exc

    plan = catalog.get_plan(license_row.plan_id)
    features = plan.features if plan else ()
    try:
        token = lic.issue_token(
            settings=settings,
            user_id=user_id,
            license_id=license_row.id,
            subscription_id=subscription.id,
            subscription_status=subscription.status,
            plan_id=license_row.plan_id,
            features=features,
            device_id=device.id,
            device_limit=license_row.device_limit,
        )
    except LicenseTokenError as exc:
        # e.g. subscription not entitled, or signing not configured.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc

    active_count = await dev._active_count(session, license_row.id)
    return RegisterResponse(
        device=DeviceOut(
            id=device.id,
            install_id=device.install_id,
            name=device.name,
            platform=device.platform,
            status=device.status,
        ),
        license_token=token,
        remaining_slots=dev.remaining_slots(license_row.device_limit, active_count),
    )


@router.get("", response_model=list[DeviceOut])
async def list_own(
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> list[DeviceOut]:
    rows = await dev.list_devices(session, user_id=user_id)
    return [
        DeviceOut(id=d.id, install_id=d.install_id, name=d.name, platform=d.platform, status=d.status)
        for d in rows
    ]


@router.post("/{device_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate(
    device_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await dev.deactivate_device(session, device_id=device_id, user_id=user_id)
    except dev.DeviceError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
