# Paddle Sandbox setup guide (human steps)

These are the exact remaining human steps to make the first milestone live
against the Paddle Sandbox. Nothing here is automated because it needs a real
Paddle account. Do NOT create production (live) keys for testing.

## 1. Create a Paddle Sandbox account
- Sign up at the Paddle Sandbox (separate from the live dashboard).
- Verify the business details Paddle requires for Merchant of Record.

## 2. Create the product + prices (server-side source of truth)
Create one product "ZipAgent" and these recurring prices. Record each generated
`pri_...` id and paste it into `cloud/backend/app/catalog.py` (or the DB `prices`
table) under the matching plan + cycle + currency. The client never sees amounts.

| Plan | Cycle | India (INR) | US (USD) |
|---|---|---|---|
| Pro | monthly | 249 | 5.99 |
| Pro | annual | 1999 | 49.99 |
| Power | monthly | 399 | 9.99 |
| Power | annual | 3299 | 89.99 |

Let Paddle handle other currencies (GBP/EUR/CAD/AUD/local) via PricePreview and
MoR tax. Store each subscription's billing currency + original price id.

## 3. Get the credentials
From the Sandbox dashboard:
- Developer Tools -> Authentication -> create a server-side API key -> set
  `ZA_PADDLE_API_KEY`.
- Developer Tools -> Authentication -> client-side token -> `ZA_PADDLE_CLIENT_TOKEN`
  (used only by the hosted checkout / dashboard, safe for the browser).

## 4. Configure the webhook (notification) destination
- Developer Tools -> Notifications -> create a destination pointing at
  `https://<your-sandbox-host>/v1/webhooks/paddle`.
- Copy the endpoint secret -> `ZA_PADDLE_WEBHOOK_SECRET`.
- Subscribe to: `transaction.paid`, `transaction.completed`,
  `transaction.payment_failed`, `subscription.created`, `subscription.updated`,
  `subscription.canceled`, `subscription.paused`, `subscription.resumed`.

## 5. Run locally against the sandbox
```powershell
cd cloud/backend
copy .env.example .env   # then fill in the sandbox values above
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```
Expose the local port to Paddle with a tunnel (e.g. `cloudflared tunnel` or the
Paddle CLI's forwarding) so sandbox webhooks reach `/v1/webhooks/paddle`.

## 6. Test the flow (no real money; sandbox uses test cards)
- `POST /v1/checkout` with a bearer token and `{ "plan_id": "pro", "billing_cycle": "monthly" }`.
- Complete the hosted checkout with a Paddle test card.
- Confirm a `transaction.completed` webhook arrives, verifies, and a license row
  is issued (NOT on the redirect).

## Still blocked until a human provides these
- Sandbox API key, client token, webhook secret, and the five `pri_...` ids.
- A publicly reachable URL (tunnel or deployed sandbox host) for webhooks.
- Later, for prod: a live Paddle account, KMS signing key, and an Authenticode
  code-signing certificate for the Windows app.
