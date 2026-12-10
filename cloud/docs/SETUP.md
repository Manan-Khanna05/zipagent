# ZipAgent Cloud: end-to-end setup

One walkthrough for the whole stack: backend API, the Paddle payment gateway
(Merchant of Record, incl. India UPI Autopay), the customer + admin dashboards,
admin MFA, and the Rust licensing client. Deep dives live in
[PADDLE_SANDBOX_SETUP.md](PADDLE_SANDBOX_SETUP.md), [ENV_REFERENCE.md](ENV_REFERENCE.md),
[LICENSING.md](LICENSING.md) and [UPI_AUTOPAY.md](UPI_AUTOPAY.md); this file is
the ordered path that ties them together.

> Payment architecture: **Paddle is the single payment gateway and Merchant of
> Record.** Paddle owns card/UPI/wallet rails, tax and compliance. The client
> never sees a Paddle secret and never sets an amount; the server resolves the
> approved price id. Do not add a second gateway without revisiting this model.

## 0. Prerequisites

- Python 3.12+
- Node 20+ (for the dashboard)
- PostgreSQL 14+ (local or managed)
- Rust 1.95+ (only to build/test the licensing client)
- A Paddle **sandbox** account (free): https://sandbox-vendors.paddle.com

## 1. Backend: install + configure

```bash
cd cloud/backend
python -m venv .venv && . .venv/Scripts/activate   # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cp .env.example .env
```

Generate the two local dev secrets and put them in `.env`:

```powershell
# JWT secret (any 32+ random bytes)
python -c "import secrets; print('ZA_JWT_SECRET=' + secrets.token_urlsafe(32))"
# Dev Ed25519 license signing key (PEM) -- see ENV_REFERENCE.md for the one-liner
```

Set `ZA_DATABASE_URL` to your Postgres instance. Every variable is documented in
[ENV_REFERENCE.md](ENV_REFERENCE.md). No secret is committed; inject prod secrets
from a managed store.

## 2. Database: create + migrate

```bash
createdb za_dev            # or use your managed instance
alembic upgrade head       # applies migrations 0001..0005
```

## 3. Paddle payment gateway (sandbox)

Full detail in [PADDLE_SANDBOX_SETUP.md](PADDLE_SANDBOX_SETUP.md). The ordered
steps:

1. **Create the products + prices** in the Paddle sandbox dashboard: Pro and
   Power, each with monthly + annual, in **INR and USD** (amounts mirror
   `app/catalog.py`). Copy each `pri_...` id.
2. **Wire the price ids**: paste them into `app/catalog.py` (the empty `""`
   `paddle_price_id` fields). Checkout refuses any plan/cycle/currency whose id
   is still blank, so this fails loudly until done.
3. **Enable UPI Autopay** (for India): Paddle dashboard > Checkout > Checkout
   configuration > Payment methods > enable UPI. UPI is presented only for INR
   prices to customers in India, and only when a recurring checkout totals under
   the per-renewal ceiling (see [UPI_AUTOPAY.md](UPI_AUTOPAY.md)). All current
   INR prices are well under it.
4. **API key** (server-side): create one and set `ZA_PADDLE_API_KEY`. Never ship
   it to the client.
5. **Client token** (browser-safe): set `ZA_PADDLE_CLIENT_TOKEN`. It is served by
   `/v1/catalog` for the checkout widget.
6. **Webhook**: add a notification destination pointing at
   `POST /v1/webhooks/paddle`, subscribe to subscription + transaction events,
   and set `ZA_PADDLE_WEBHOOK_SECRET` to the signing secret. Signature, timestamp
   tolerance and replay protection are enforced server-side.

Keep `ZA_PADDLE_ENV=sandbox` until you go live.

## 4. Run the backend

```bash
uvicorn app.main:app --reload --port 8000
curl http://localhost:8000/healthz        # {"status":"ok"}
curl http://localhost:8000/v1/catalog     # plans + client token
```

## 5. Admin account + MFA

The admin dashboard requires an `admin`-role user with TOTP MFA.

1. Create a user row with `role = 'admin'` and a password hash
   (`app.auth.hash_password`). A seed/bootstrap script is a later milestone;
   until then insert one directly or via a REPL.
2. **Enroll MFA**: `POST /v1/admin/mfa/enroll` with the admin email + password
   returns a `secret` + `otpauth://` URI. Add it to an authenticator app.
3. **Verify**: `POST /v1/admin/mfa/verify` with email + password + the current
   6-digit code enables MFA.
4. **Login**: `POST /v1/admin/login` with email + password + code returns a
   short-lived token that asserts the admin role and the MFA factor.

## 6. Dashboards

```bash
cd cloud/dashboard
npm install
VITE_API_PROXY=http://localhost:8000 npm run dev   # http://localhost:5173
```

- Customer pages read `/v1/account`, `/v1/subscriptions/me`, `/v1/billing/history`,
  `/v1/devices`, and start UPI re-authorization.
- Admin (`/admin/login` then `/admin`) reads `/v1/admin/metrics`,
  `/v1/admin/webhooks/health`, `/v1/admin/subscriptions`, and performs
  audit-logged status corrections.

Build for production with `npm run build` (output in `dist/`). See the dashboard
[README](../dashboard/README.md).

## 7. Rust licensing client

```bash
cd cloud/clients/zipagent-license
cargo test            # includes the Python<->Rust interop vector
```

Embed the backend's **public** signing key in the app keyed by
`ZA_LICENSE_KEY_ID`; see [LICENSING.md](LICENSING.md).

## 8. Verify everything

```bash
cd cloud/backend && pytest -q                      # backend unit tests
cd cloud/clients/zipagent-license && cargo test    # licensing interop
cd cloud/dashboard && npm run build                # dashboard type-check + build
```

## 9. Going live (checklist)

- `ZA_ENV=prod`, `ZA_PADDLE_ENV=production`, real Paddle production keys + price
  ids, production webhook secret.
- **Signing key in KMS** (`ZA_LICENSE_KMS_KEY_ID`); never set
  `ZA_LICENSE_SIGNING_KEY` in prod.
- `ZA_CORS_ALLOWLIST` set to the real dashboard origin (no wildcard); serve over
  HTTPS with the security headers the app already sends; add a CSP.
- Move dashboard session tokens to httpOnly secure cookies (interim build uses
  `sessionStorage`).
- Re-verify the UPI ceilings against current RBI rules and set `ZA_UPI_*` if they
  changed.
- Work through the reliability + security runbook in
  [HARDENING.md](HARDENING.md): run the reconciliation job on a timer
  (`python -m app.jobs.reconcile_job`), set up backups, monitoring/alerting,
  secret rotation, and dependency scanning.
- Live Paddle sandbox integration + security e2e suites must pass before launch
  (milestone 7). This stack is **not** production-ready until then.
