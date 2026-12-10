"""SQLAlchemy ORM models (spec part 8).

Normalized schema with foreign keys, unique constraints and indexes. No raw card
data is ever stored: payment rows hold only Paddle ids and non-sensitive
metadata. Monetary amounts are stored in the currency's minor unit as integers.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    email_normalized: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Paddle customer id (ctm_...), set after the first checkout.
    paddle_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # RBAC for the admin dashboard (spec part 14): "user" | "admin".
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    # TOTP second factor for admin accounts. Secret is set at enrollment and MFA
    # is required before an admin token is issued once enabled.
    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")
    devices: Mapped[list["Device"]] = relationship(back_populates="user")

    __table_args__ = (
        UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
        UniqueConstraint("paddle_customer_id", name="uq_users_paddle_customer"),
    )


class Plan(TimestampMixin, Base):
    """Catalog mirror of app.catalog (DB copy for joins + admin edits)."""

    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # "free"|"pro"|"power"
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    device_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    features: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    prices: Mapped[list["Price"]] = relationship(back_populates="plan")


class Price(TimestampMixin, Base):
    __tablename__ = "prices"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), nullable=False)
    paddle_price_id: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)  # ISO 4217
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False)  # monthly|annual
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    plan: Mapped["Plan"] = relationship(back_populates="prices")

    __table_args__ = (
        UniqueConstraint("paddle_price_id", name="uq_prices_paddle_price_id"),
        Index("ix_prices_plan_cycle_currency", "plan_id", "billing_cycle", "currency"),
    )


class Subscription(TimestampMixin, Base):
    __tablename__ = "subscriptions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    paddle_subscription_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), nullable=False)
    # Lifecycle: free|trialing|active|past_due|paused|canceled|expired (spec 10)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="free")
    # Billing currency + original price id are frozen per subscription (spec 3):
    # no silent currency change at renewal.
    billing_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    paddle_price_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    billing_cycle: Mapped[str | None] = mapped_column(String(16), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Disclosed grace deadline after a failed payment (spec 10); null otherwise.
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Payment method learned from Paddle (e.g. "upi", "card"); drives UPI-specific
    # dunning/re-authorization (spec 11). Null until the first paid transaction.
    payment_method: Mapped[str | None] = mapped_column(String(16), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Authoritative-state ordering for out-of-order webhook reconciliation.
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="subscriptions")

    __table_args__ = (
        UniqueConstraint("paddle_subscription_id", name="uq_subs_paddle_sub_id"),
        Index("ix_subs_user_status", "user_id", "status"),
    )


class Payment(TimestampMixin, Base):
    """Non-sensitive payment metadata only. NEVER card/CVV/bank data."""

    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    subscription_id: Mapped[str | None] = mapped_column(ForeignKey("subscriptions.id"))
    paddle_transaction_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)  # paid|completed|failed|refunded
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    tax_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("paddle_transaction_id", "status", name="uq_payments_txn_status"),
        Index("ix_payments_user", "user_id"),
    )


class License(TimestampMixin, Base):
    __tablename__ = "licenses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")  # active|revoked
    device_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        # One active license per subscription prevents duplicate-license bugs.
        Index("ix_licenses_subscription", "subscription_id"),
    )


class Device(TimestampMixin, Base):
    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    license_id: Mapped[str | None] = mapped_column(ForeignKey("licenses.id"))
    # Random install id generated by the client; never a bare MAC/fingerprint.
    install_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str | None] = mapped_column(String(128))
    platform: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")  # active|deactivated
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="devices")

    __table_args__ = (
        UniqueConstraint("license_id", "install_id", name="uq_devices_license_install"),
        Index("ix_devices_user", "user_id"),
    )


class DeviceActivation(TimestampMixin, Base):
    """Append-only activation history for self-service display + abuse detection
    (spec part 6)."""

    __tablename__ = "device_activations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    license_id: Mapped[str] = mapped_column(ForeignKey("licenses.id"), nullable=False)
    device_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id"))
    install_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # activated | deactivated | revoked | transferred
    action: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (Index("ix_device_activations_license", "license_id", "created_at"),)


class WebhookEvent(TimestampMixin, Base):
    """Outbox for async, idempotent, order-tolerant processing (spec 9, 16)."""

    __tablename__ = "webhook_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    paddle_event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_body: Mapped[str] = mapped_column(Text, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    # Earliest time the worker should retry this event (exponential backoff);
    # null means "eligible now" (spec 16).
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # Dedupe: a repeated Paddle event id is ignored (spec 9).
        UniqueConstraint("paddle_event_id", name="uq_webhook_events_event_id"),
        Index("ix_webhook_events_unprocessed", "processed"),
    )


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)  # user id | "system" | admin id
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target: Mapped[str | None] = mapped_column(String(128))
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)

    __table_args__ = (Index("ix_audit_actor_action", "actor", "action"),)
