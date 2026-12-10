# ZipAgent Cloud

Net-new subscription, billing and cloud-licensing backend for ZipAgent. It is
isolated from the desktop app (`crates/*`) and the root maturin wheel. The
desktop app never uploads user data; this cloud holds only accounts,
subscriptions, entitlements, devices and billing metadata. Paddle is the
Merchant of Record and the only component that touches card data.

Status: first milestone (scaffold + Paddle Sandbox checkout + webhook
verification). NOT production-ready. See `docs/IMPLEMENTATION_PLAN.md`.

## Docs
- `docs/ARCHITECTURE.md` - stack, services, environments, trust model.
- `docs/IMPLEMENTATION_PLAN.md` - 20-part spec mapped to milestones + status.
- `docs/ENV_REFERENCE.md` - every environment variable.
- `docs/PADDLE_SANDBOX_SETUP.md` - exact remaining human setup steps.
- `docs/LICENSING.md` - Ed25519 token format and app-side verification.
- `docs/SECURITY.md` - security control list.

## Quickstart (dev)
```powershell
cd cloud/backend
copy .env.example .env   # fill in values; generate a dev signing key (see ENV_REFERENCE.md)
pip install -e ".[dev]"
python -m pytest         # 16 unit tests: webhook verify, signing, pricing
alembic upgrade head     # needs a running Postgres at ZA_DATABASE_URL
uvicorn app.main:app --reload
```

## What works today (verified)
- `python -m pytest` passes (16 tests): Paddle webhook signature verification
  (valid / tampered / wrong-secret / stale-replay / missing), Ed25519 license
  token sign+verify (roundtrip / tampered / expired / wrong-key), and
  server-side price resolution (unknown plan / free plan / bad cycle / unwired
  price / price-manipulation rejection).
- App imports cleanly; routes: `/healthz`, `/v1/catalog`, `/v1/checkout`,
  `/v1/webhooks/paddle`. First Alembic migration creates all nine tables.
- License issuance -> verification works end to end with a generated dev key.

## What is stubbed / blocked (honest)
- Live Paddle calls raise until `ZA_PADDLE_API_KEY` + sandbox price ids are set
  (the code never fabricates a checkout URL or a success).
- Production license signing requires KMS (dev uses a local PEM).
- Webhook reconciliation worker, auth (register/login), dashboards, device
  endpoints, UPI Autopay, and the Rust GUI licensing client are later
  milestones (see the plan). `alembic upgrade head` needs a real Postgres +
  `asyncpg` installed.
