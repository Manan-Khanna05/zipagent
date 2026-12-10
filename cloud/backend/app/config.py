"""Application settings, loaded from environment variables.

No secret is hardcoded. See cloud/docs/ENV_REFERENCE.md for every variable.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PADDLE_API_BASE = {
    "sandbox": "https://sandbox-api.paddle.com",
    "production": "https://api.paddle.com",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ZA_", env_file=".env", extra="ignore")

    env: str = "dev"

    database_url: str = "postgresql+asyncpg://za:za@localhost:5432/za_dev"

    jwt_secret: str = "change-me"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 2_592_000

    paddle_env: str = "sandbox"
    paddle_api_key: str = ""
    paddle_client_token: str = ""
    paddle_webhook_secret: str = ""
    paddle_webhook_tolerance_seconds: int = 300

    # DEV ONLY. In prod the private key lives in KMS and this stays empty.
    license_signing_key: str = ""
    license_key_id: str = "za-dev-1"
    license_ttl_seconds: int = 86_400
    offline_lease_seconds: int = 259_200  # 72h hard cap

    cors_allowlist: str = "http://localhost:5173"
    rate_limit_per_minute: int = 60
    # Reject bodies larger than this (spec 15). Paddle webhooks are small; a
    # generous cap still blocks memory-exhaustion abuse.
    max_body_bytes: int = 1_000_000

    # Webhook worker: retry ceiling before an event becomes a dead-letter
    # (spec 16). See app.services.reconcile.
    webhook_max_attempts: int = 5

    geoip_db_path: str = ""

    # India UPI Autopay ceilings in minor units (paise). Defaults mirror the
    # current RBI/Paddle values (see app.services.upi); overridable so they can
    # track RBI changes without a code change. 15,000 INR per-renewal ceiling,
    # 1,00,000 INR hard per-transaction ceiling.
    upi_recurring_cap_minor: int = 15_000 * 100
    upi_per_txn_cap_minor: int = 100_000 * 100

    @property
    def paddle_api_base(self) -> str:
        return PADDLE_API_BASE.get(self.paddle_env, PADDLE_API_BASE["sandbox"])

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowlist.split(",") if o.strip()]

    @property
    def is_prod(self) -> bool:
        """Fail closed: anything that is not an explicit non-prod environment is
        treated as production, so a typo like ``ZA_ENV=production`` or ``prd``
        never silently disables the prod guards (CORS, error redaction, docs)."""
        return self.env.strip().lower() not in {"dev", "test", "local", "ci"}

    @property
    def offline_lease_seconds_capped(self) -> int:
        """Never allow an offline lease beyond 72 hours (spec part 5)."""
        return min(self.offline_lease_seconds, 259_200)


@lru_cache
def get_settings() -> Settings:
    return Settings()
