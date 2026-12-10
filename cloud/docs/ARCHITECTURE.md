# ZipAgent Cloud: Billing and Licensing Architecture

Status: scaffold / first milestone. No production credentials exist yet. Nothing
in this document should be read as "live" until the human setup steps in
[PADDLE_SANDBOX_SETUP.md](PADDLE_SANDBOX_SETUP.md) and
[ENV_REFERENCE.md](ENV_REFERENCE.md) are completed and the test suite passes
against the Paddle Sandbox.

## Scope boundary

The desktop app (`crates/*`) extracts archives locally and never uploads user
data. This cloud system holds only accounts, subscriptions, entitlements,
devices and billing metadata. It never sees a customer's archives or extracted
contents, card numbers, or bank data. Paddle is the Merchant of Record (MoR) and
is the only component that touches card data.

## Recommended stack (and why)

| Layer | Choice | Rationale |
|---|---|---|
| Language | Python 3.12 | Project's primary language already (`pyproject.toml`, ECC Python/FastAPI rule packs). One language for the whole backend. |
| API framework | FastAPI | Async fits the webhook/IO-heavy workload; first-class request validation (Pydantic); ECC has a FastAPI reviewer + patterns. |
| DB | PostgreSQL 16 (managed) | Relational integrity for money: FKs, unique constraints, transactions. Managed = automated encrypted backups. |
| ORM / migrations | SQLAlchemy 2.0 async + Alembic | Typed models, explicit transactions, versioned migrations. |
| HTTP client | httpx | Async calls to Paddle API (PricePreview, create transaction). |
| License crypto | `cryptography` (Ed25519) | Sign short-lived entitlement tokens. Private key in cloud KMS only; public key embedded in the app. |
| Config | pydantic-settings | Env-var driven, no secrets in code. |
| Queue | Postgres-backed outbox table + worker (upgrade path: SQS/Redis) | Keeps the first milestone dependency-light; webhook processing is still async + retryable + idempotent. |

The backend is isolated in `cloud/backend/` with its own `pyproject.toml`. It is
NOT part of the root maturin wheel and does not touch the Rust workspace.

## Services (logical; one deployable to start, split later)

```
                    +-------------------+
   Desktop app ---> |  API service      |  (FastAPI)
   (za GUI)         |  - auth           |
                    |  - checkout       |---> Paddle Billing API (create txn, PricePreview)
                    |  - licenses       |
                    |  - devices        |
                    +----+----------+---+
                         |          |
          Paddle  ------>|  webhook |  verify sig -> store raw event -> enqueue
          (signed)       |  endpoint|
                         |          v
                         |   webhook_events (outbox)
                         |          |
                         |   +------v-------+
                         |   | worker       | reconcile sub state, issue/revoke licenses
                         |   +------+-------+
                         |          |
                    +----v----------v---+        +------------------+
                    |  PostgreSQL        |<------>|  Cloud KMS       | Ed25519 private key
                    |  (managed)         |        |  (sign only)     |
                    +--------------------+        +------------------+
```

- **auth service**: user registration/login, JWT access + rotating refresh,
  session revocation. The desktop app authenticates and gets a short-lived
  access token; it never sees Paddle secrets.
- **billing/checkout service**: server authenticates the user, validates the
  requested plan id against the configured catalog, looks up the approved
  server-side Paddle price id, calls Paddle to create a checkout/transaction,
  attaches trusted `user_id`/`license_id` metadata, and returns the hosted URL.
  The client never sends an amount.
- **webhook processor**: verifies `Paddle-Signature`, persists the raw event,
  dedupes by Paddle event id, and enqueues reconciliation. Entitlement is
  granted ONLY here, never from a browser success redirect.
- **license service**: generates Ed25519-signed, short-lived, device-bound
  entitlement tokens after a webhook-confirmed payment; validates/renews/revokes.
- **device service**: register/activate/deactivate/transfer, enforce per-plan
  device limits, rate limit, abuse detection.

## Environments

Four isolated environments, each with its own DB, secrets, and Paddle keys:
`dev` (local), `sandbox` (Paddle Sandbox, shared team testing), `staging`
(pre-prod, Paddle Sandbox or a locked prod), `prod` (Paddle live). No secret is
shared across environments. See [ENV_REFERENCE.md](ENV_REFERENCE.md).

## Trust model (critical invariants)

1. The client NEVER sets price or amount. It sends an authenticated `plan_id`
   + `billing_cycle`; the server resolves the Paddle price id.
2. Entitlement is created ONLY from a verified Paddle webhook, never from a
   redirect or client claim.
3. The license private key lives only in KMS; the app embeds the public key and
   verifies signatures offline.
4. No local file permanently unlocks the app: tokens are short-lived,
   device-bound, and signed; the offline lease is <=72h.
5. Webhook processing is idempotent and order-tolerant (dedupe by event id,
   reconcile by `occurred_at` + authoritative Paddle state).

See [LICENSING.md](LICENSING.md) for the token format and
[SECURITY.md](SECURITY.md) for the full control list.
