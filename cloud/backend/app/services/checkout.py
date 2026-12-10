"""Server-controlled checkout (spec part 2).

Flow: the authenticated client sends only ``plan_id`` + ``billing_cycle``. The
server resolves the approved Paddle price id, attaches trusted ``user_id``
metadata, and asks Paddle to create a hosted checkout. The client never sets the
amount. Checkout is idempotent: the caller passes an idempotency key so retries
do not create duplicate transactions.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.paddle_client import PaddleClient
from app.services.pricing import ResolvedPrice


@dataclass(frozen=True)
class CheckoutResult:
    transaction_id: str
    checkout_url: str | None
    price: ResolvedPrice


async def create_checkout(
    *,
    settings: Settings,
    paddle: PaddleClient,
    user_id: str,
    paddle_customer_id: str | None,
    price: ResolvedPrice,
    idempotency_key: str,
) -> CheckoutResult:
    """Create a Paddle transaction for the resolved price.

    ``custom_data`` carries trusted server-side identity that the webhook
    processor later uses to attach the payment/license to the right user. The
    amount is implied entirely by ``paddle_price_id`` chosen server-side.
    """
    payload: dict = {
        "items": [{"price_id": price.paddle_price_id, "quantity": 1}],
        "custom_data": {
            "user_id": user_id,
            "plan_id": price.plan_id,
            "billing_cycle": price.billing_cycle,
            "idempotency_key": idempotency_key,
        },
        # Hosted checkout; Paddle returns a URL in checkout.url.
        "collection_mode": "automatic",
    }
    if paddle_customer_id:
        payload["customer_id"] = paddle_customer_id

    data = await paddle.create_transaction(payload)
    checkout = data.get("checkout") or {}
    return CheckoutResult(
        transaction_id=data.get("id", ""),
        checkout_url=checkout.get("url"),
        price=price,
    )
