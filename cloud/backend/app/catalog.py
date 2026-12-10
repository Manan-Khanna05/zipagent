"""Plan and price catalog.

The exe hardcodes NO limits: features/limits live here and are issued to the
client inside signed license tokens. Prices are the server-side source of truth
mapped to Paddle price ids. Amounts here are display/seed values; Paddle is
authoritative for what is actually charged (MoR tax, PricePreview).

Paddle price ids are filled in from the sandbox dashboard
(see cloud/docs/PADDLE_SANDBOX_SETUP.md). An empty id means "not wired yet".
"""

from __future__ import annotations

from dataclasses import dataclass, field

BillingCycle = str  # "monthly" | "annual"


@dataclass(frozen=True)
class PriceEntry:
    currency: str  # ISO 4217
    amount_minor: int  # smallest unit (paise/cents)
    paddle_price_id: str  # "" until wired to the sandbox/prod dashboard


@dataclass(frozen=True)
class Plan:
    plan_id: str
    name: str
    device_limit: int
    # Features actually implemented today. Do NOT advertise unimplemented ones.
    features: tuple[str, ...]
    future_features: tuple[str, ...]
    # currency -> cycle -> PriceEntry
    prices: dict[str, dict[BillingCycle, PriceEntry]] = field(default_factory=dict)


FREE = Plan(
    plan_id="free",
    name="Free",
    device_limit=1,
    features=("basic_extract", "size_cap_5gb"),
    future_features=(),
    prices={},
)

PRO = Plan(
    plan_id="pro",
    name="Pro",
    device_limit=2,
    features=(
        "no_size_cap",
        "smart_streaming",
        "space_reclaim",
        "batch_queue",
        "integrity_verify",
    ),
    future_features=(),
    prices={
        "INR": {
            "monthly": PriceEntry("INR", 24_900, ""),
            "annual": PriceEntry("INR", 199_900, ""),
        },
        "USD": {
            "monthly": PriceEntry("USD", 599, ""),
            "annual": PriceEntry("USD", 4_999, ""),
        },
    },
)

POWER = Plan(
    plan_id="power",
    name="Power",
    device_limit=5,
    features=(
        "no_size_cap",
        "smart_streaming",
        "space_reclaim",
        "batch_queue",
        "integrity_verify",
        "advanced_queue",
    ),
    # These are NOT implemented yet; surfaced as "future" only.
    future_features=("scheduled_extraction", "watch_folder", "priority_support"),
    prices={
        "INR": {
            "monthly": PriceEntry("INR", 39_900, ""),
            "annual": PriceEntry("INR", 329_900, ""),
        },
        "USD": {
            "monthly": PriceEntry("USD", 999, ""),
            "annual": PriceEntry("USD", 8_999, ""),
        },
    },
)

PLANS: dict[str, Plan] = {p.plan_id: p for p in (FREE, PRO, POWER)}


def get_plan(plan_id: str) -> Plan | None:
    return PLANS.get(plan_id)


def is_paid_plan(plan_id: str) -> bool:
    return plan_id in ("pro", "power")
