"""Device management (spec part 6).

Pure decision helpers (device-limit enforcement, rate-limit / abuse detection,
random install-id generation) are separated from the DB orchestration so the
enforcement rules are unit-testable without a database.

Per-plan device limits come from the catalog (Free 1 / Pro 2 / Power 5); the exe
hardcodes nothing. Install ids are random values the client generates, never a
bare MAC address or hardware fingerprint.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import catalog
from app.models import Device, DeviceActivation, License

# Abuse guard: at most this many (re)activations of one license in the window.
ACTIVATION_WINDOW_SECONDS = 3600
ACTIVATION_MAX_PER_WINDOW = 10


class DeviceError(Exception):
    pass


class DeviceLimitReached(DeviceError):
    pass


class RateLimited(DeviceError):
    pass


def device_limit_for_plan(plan_id: str) -> int:
    plan = catalog.get_plan(plan_id)
    return plan.device_limit if plan else 1


def remaining_slots(limit: int, active_count: int) -> int:
    return max(0, limit - active_count)


def can_activate(limit: int, active_count: int) -> bool:
    """A new device may activate only when a slot is free."""
    return active_count < limit


def is_rate_limited(recent_activations: int, maximum: int = ACTIVATION_MAX_PER_WINDOW) -> bool:
    return recent_activations >= maximum


def new_install_id() -> str:
    """A random, opaque install id. The client normally generates its own and
    persists it; this exists for seeding/tests and admin tooling."""
    return "ins_" + secrets.token_hex(16)


@dataclass(frozen=True)
class ActivationDecision:
    allowed: bool
    reason: str
    remaining: int


def decide_activation(
    *, limit: int, active_count: int, already_active: bool, recent_activations: int
) -> ActivationDecision:
    """Pure decision for whether an install may (re)activate. Reactivating an
    already-active device is always allowed (idempotent) and consumes no slot."""
    if already_active:
        return ActivationDecision(True, "already_active", remaining_slots(limit, active_count))
    if is_rate_limited(recent_activations):
        return ActivationDecision(False, "rate_limited", remaining_slots(limit, active_count))
    if not can_activate(limit, active_count):
        return ActivationDecision(False, "limit_reached", 0)
    return ActivationDecision(True, "activated", remaining_slots(limit, active_count) - 1)


# --- DB orchestration (needs Postgres to integration-test) ---------------------


async def _active_count(session: AsyncSession, license_id: str) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Device)
            .where(Device.license_id == license_id, Device.status == "active")
        )
        or 0
    )


async def _recent_activation_count(session: AsyncSession, license_id: str) -> int:
    since = datetime.now(timezone.utc) - timedelta(seconds=ACTIVATION_WINDOW_SECONDS)
    return int(
        await session.scalar(
            select(func.count())
            .select_from(DeviceActivation)
            .where(
                DeviceActivation.license_id == license_id,
                DeviceActivation.action == "activated",
                DeviceActivation.created_at >= since,
            )
        )
        or 0
    )


def _record(session: AsyncSession, *, license_id: str, device_id: str | None, install_id: str, action: str) -> None:
    session.add(
        DeviceActivation(
            license_id=license_id, device_id=device_id, install_id=install_id, action=action
        )
    )


async def register_device(
    session: AsyncSession,
    *,
    user_id: str,
    license_row: License,
    install_id: str,
    name: str | None,
    platform: str | None,
) -> Device:
    """Register (or idempotently reactivate) a device under a license, enforcing
    the plan's device limit. Raises DeviceLimitReached when no slot is free."""
    existing = await session.scalar(
        select(Device).where(
            Device.license_id == license_row.id, Device.install_id == install_id
        )
    )
    if existing is not None and existing.status == "active":
        return existing  # idempotent

    active_count = await _active_count(session, license_row.id)
    recent = await _recent_activation_count(session, license_row.id)
    decision = decide_activation(
        limit=license_row.device_limit,
        active_count=active_count,
        already_active=False,
        recent_activations=recent,
    )
    if not decision.allowed:
        if decision.reason == "rate_limited":
            raise RateLimited("too many activations; try again later")
        raise DeviceLimitReached(f"device limit {license_row.device_limit} reached")

    if existing is not None:
        existing.status = "active"
        existing.name = name or existing.name
        existing.platform = platform or existing.platform
        _record(session, license_id=license_row.id, device_id=existing.id, install_id=install_id, action="activated")
        return existing

    device = Device(
        user_id=user_id,
        license_id=license_row.id,
        install_id=install_id,
        name=name,
        platform=platform,
        status="active",
    )
    session.add(device)
    await session.flush()
    _record(session, license_id=license_row.id, device_id=device.id, install_id=install_id, action="activated")
    return device


async def deactivate_device(session: AsyncSession, *, device_id: str, user_id: str) -> None:
    """Deactivate a device the user owns, freeing its slot."""
    device = await session.scalar(
        select(Device).where(Device.id == device_id, Device.user_id == user_id)
    )
    if device is None:
        raise DeviceError("device not found")
    device.status = "deactivated"
    if device.license_id:
        _record(
            session,
            license_id=device.license_id,
            device_id=device.id,
            install_id=device.install_id,
            action="deactivated",
        )


async def list_devices(session: AsyncSession, *, user_id: str) -> list[Device]:
    result = await session.scalars(select(Device).where(Device.user_id == user_id))
    return list(result)
