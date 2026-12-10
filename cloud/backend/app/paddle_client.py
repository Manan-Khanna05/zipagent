"""Thin async Paddle Billing API client.

Only server-side calls live here (create transaction, price preview). The
server-side API key is used as a bearer token and never leaves the backend. When
no API key is configured (e.g. before the sandbox is wired up), calls raise
``PaddleNotConfigured`` so the caller can fail loudly rather than fabricate a
success.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings


class PaddleNotConfigured(Exception):
    pass


class PaddleError(Exception):
    pass


class PaddleClient:
    def __init__(self, settings: Settings) -> None:
        self._base = settings.paddle_api_base
        self._api_key = settings.paddle_api_key

    def _headers(self) -> dict[str, str]:
        if not self._api_key:
            raise PaddleNotConfigured("ZA_PADDLE_API_KEY is not set")
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    async def create_transaction(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a transaction (hosted checkout). Returns Paddle's data object."""
        async with httpx.AsyncClient(base_url=self._base, timeout=20) as client:
            resp = await client.post("/transactions", json=payload, headers=self._headers())
        if resp.status_code >= 400:
            raise PaddleError(f"paddle create_transaction failed: {resp.status_code} {resp.text}")
        return resp.json().get("data", {})

    async def price_preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        """PricePreview: Paddle localizes currency + computes MoR tax (spec 3)."""
        async with httpx.AsyncClient(base_url=self._base, timeout=20) as client:
            resp = await client.post("/pricing-preview", json=payload, headers=self._headers())
        if resp.status_code >= 400:
            raise PaddleError(f"paddle price_preview failed: {resp.status_code} {resp.text}")
        return resp.json().get("data", {})
