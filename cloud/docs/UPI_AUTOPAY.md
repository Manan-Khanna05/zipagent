# India UPI Autopay / RBI e-mandate (spec part 11)

ZipAgent sells to India in INR, so recurring billing must support **UPI Autopay**
(the NPCI e-mandate on UPI) under the RBI e-mandate framework. Paddle is our
Merchant of Record; this doc records who does what, the limits in force, and the
backend surface we added in milestone 4.

> Limits verified **2026-12-10** against Paddle's UPI docs (UPI Autopay is GA /
> early-access) and reporting on the RBI e-mandate framework. **Re-verify before
> launch** and keep the Settings ceilings in step with any RBI change. Sources at
> the end.

## Who does what

**Paddle (Merchant of Record) handles the regulated mechanics:**
- Mandate authorization at checkout. The customer approves a fixed-amount
  e-mandate with their **UPI PIN** in their UPI app.
- The RBI **pre-debit notification** (the bank waits at least **24h** from it
  before collecting a renewal). Renewals are therefore deferred by >=24h.
- **Deferred capture.** The first charge is "pending capture" briefly (usually
  immediate, up to ~10 minutes) before completing.
- Enforcement of the NPCI **per-transaction ceiling** and presentation rules
  (UPI is shown only for INR prices to a customer with an India address, when the
  recurring-item checkout total is under the per-renewal ceiling).

**Our backend (`cloud/backend`) handles what Paddle leaves to the integrator:**
- A **recurring-item checkout ceiling** guard, so a mispriced INR plan fails
  loudly instead of silently losing UPI at Paddle's checkout.
- **Payment-method awareness** on the subscription, so UPI subscriptions are
  dunned correctly.
- **Re-authorization.** A UPI mandate authorizes a *fixed* amount and cannot be
  silently retried or raised. A `past_due` UPI subscription (an over-ceiling
  renewal or a lapsed mandate) needs the customer to authorize a **new** mandate.
- **Proration.** A UPI plan change must defer to the next billing period; an
  immediate proration charges outside the mandate and fails.

## Limits (current, overridable)

| Ceiling | Value | Minor units (paise) | Setting |
|---|---|---|---|
| Per-renewal recurring checkout | 15,000 INR | `1500000` | `ZA_UPI_RECURRING_CAP_MINOR` |
| Hard per-transaction | 1,00,000 INR | `10000000` | `ZA_UPI_PER_TXN_CAP_MINOR` |

Above the per-renewal ceiling Paddle does not present UPI. Every current ZipAgent
INR price is far below it (Pro 249/1,999, Power 399/3,299), so UPI is available
for all India plans; the guard protects against future price changes. The
ceilings are **not** compiled into the desktop app and are read from Settings so
they can track RBI changes without a code change.

## Backend surface (milestone 4)

- `app/services/upi.py` - pure, unit-tested rules: `upi_eligibility`,
  `extract_payment_method`, `requires_reauthorization`, `proration_mode_for`.
- `POST /v1/checkout` - now returns `upi_available` + `upi_reason`.
- `GET /v1/subscriptions/me` - status, `payment_method`, `reauth_required`.
- `POST /v1/subscriptions/{id}/reauthorize` - starts a fresh mandate checkout for
  a `past_due` UPI subscription.
- Webhook reconcile (`app/services/webhooks.py`) learns
  `subscriptions.payment_method` (migration `0004`) from transaction events and
  resolves the subscription id from a transaction's `subscription_id`.

## Constraints to respect elsewhere

- **No one-time charge against a UPI subscription** - Paddle returns a
  `payment_declined` error. Bill a one-off as a separate transaction instead.
- **Mid-cycle plan changes** must use a next-billing-period proration mode
  (`prorated_next_billing_period` / `full_next_billing_period`); use
  `upi.proration_mode_for(...)` when the change-plan endpoint is built.

## Not yet done

- Live mandate/renewal/pre-debit flows are **not exercised end to end** (needs
  the sandbox keys + INR price ids wired; see `PADDLE_SANDBOX_SETUP.md`).
- Paddle Retain dunning prompts and the customer email on a lapsed mandate (ties
  into the M2 email TODO and the M5 dashboard).

## Sources

- Paddle - UPI payment method concept and UPI Autopay changelog
  (developer.paddle.com), verified 2026-12-10.
- RBI e-mandate framework for recurring transactions and the 2026 digital
  payments / additional-factor-of-authentication reporting. Secondary coverage;
  confirm against the RBI circular before launch.
