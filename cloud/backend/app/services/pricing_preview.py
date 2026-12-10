"""Global pricing via Paddle PricePreview (spec part 3).

Paddle is authoritative for the amount shown and the Merchant-of-Record tax. We
send a set of server-side price ids plus a country (from geolocation or an
explicit override) and Paddle returns localized, tax-correct totals. We never
compute FX ourselves.

This module builds the request and parses the response. The actual HTTP call
goes through ``PaddleClient.price_preview`` (which raises PaddleNotConfigured
until the sandbox is wired), so this stays pure and testable.
"""

from __future__ import annotations

from dataclasses import dataclass

from app import catalog


class PreviewError(Exception):
    pass


@dataclass(frozen=True)
class PreviewLine:
    paddle_price_id: str
    plan_id: str
    billing_cycle: str
    currency: str  # ISO 4217, chosen by Paddle for the country
    total: str  # formatted, tax-inclusive per MoR
    subtotal: str
    tax: str


def wired_price_ids() -> dict[str, tuple[str, str]]:
    """Map each configured Paddle price id -> (plan_id, billing_cycle).

    Only prices that have been wired to Paddle (non-empty id) are included.
    """
    out: dict[str, tuple[str, str]] = {}
    for plan in catalog.PLANS.values():
        for by_cycle in plan.prices.values():
            for cycle, entry in by_cycle.items():
                if entry.paddle_price_id:
                    out[entry.paddle_price_id] = (plan.plan_id, cycle)
    return out


def build_preview_request(price_ids: list[str], country_code: str | None) -> dict:
    """Build the PricePreview request body. A country override localizes the
    result; without one, Paddle may use the caller IP (set by the API layer)."""
    body: dict = {"items": [{"price_id": pid, "quantity": 1} for pid in price_ids]}
    if country_code:
        body["address"] = {"country_code": country_code.upper()}
    return body


def parse_preview(data: dict) -> list[PreviewLine]:
    """Parse Paddle's PricePreview response into localized display lines.

    Tolerant of fields being absent so a partial response does not crash the
    pricing page; a line with no price id is skipped.
    """
    mapping = wired_price_ids()
    details = data.get("details", {})
    line_items = details.get("line_items", [])
    currency = data.get("currency_code", "")

    lines: list[PreviewLine] = []
    for item in line_items:
        price = item.get("price", {})
        price_id = price.get("id", "")
        if not price_id:
            continue
        plan_id, cycle = mapping.get(price_id, ("", ""))
        totals = item.get("formatted_totals", {})
        lines.append(
            PreviewLine(
                paddle_price_id=price_id,
                plan_id=plan_id,
                billing_cycle=cycle,
                currency=currency,
                total=totals.get("total", ""),
                subtotal=totals.get("subtotal", ""),
                tax=totals.get("tax", ""),
            )
        )
    return lines
