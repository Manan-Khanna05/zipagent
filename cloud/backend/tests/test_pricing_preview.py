"""PricePreview request/response tests (spec parts 3, 17)."""

from __future__ import annotations

from app import catalog
from app.services import pricing_preview as pp


def test_build_request_includes_country_override():
    body = pp.build_preview_request(["pri_1", "pri_2"], "in")
    assert body["items"] == [
        {"price_id": "pri_1", "quantity": 1},
        {"price_id": "pri_2", "quantity": 1},
    ]
    assert body["address"] == {"country_code": "IN"}


def test_build_request_omits_address_without_country():
    body = pp.build_preview_request(["pri_1"], None)
    assert "address" not in body


def test_wired_price_ids_empty_on_unwired_catalog():
    # Seeded catalog has no Paddle price ids yet.
    assert pp.wired_price_ids() == {}


def test_parse_preview_maps_prices(monkeypatch):
    # Wire one Pro monthly price id so the parser can map it to the plan.
    wired = catalog.Plan(
        plan_id=catalog.PRO.plan_id,
        name=catalog.PRO.name,
        device_limit=catalog.PRO.device_limit,
        features=catalog.PRO.features,
        future_features=catalog.PRO.future_features,
        prices={
            "INR": {
                "monthly": catalog.PriceEntry("INR", 24_900, "pri_pro_m_inr"),
                "annual": catalog.PRO.prices["INR"]["annual"],
            }
        },
    )
    monkeypatch.setitem(catalog.PLANS, "pro", wired)

    data = {
        "currency_code": "INR",
        "details": {
            "line_items": [
                {
                    "price": {"id": "pri_pro_m_inr"},
                    "formatted_totals": {"subtotal": "₹249.00", "tax": "₹44.82", "total": "₹293.82"},
                }
            ]
        },
    }
    lines = pp.parse_preview(data)
    assert len(lines) == 1
    line = lines[0]
    assert line.plan_id == "pro"
    assert line.billing_cycle == "monthly"
    assert line.currency == "INR"
    assert line.total == "₹293.82"


def test_parse_preview_skips_lines_without_price_id():
    data = {"currency_code": "USD", "details": {"line_items": [{"formatted_totals": {}}]}}
    assert pp.parse_preview(data) == []
