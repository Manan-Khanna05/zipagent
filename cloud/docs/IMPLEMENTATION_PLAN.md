# ZipAgent Cloud: Implementation Plan

This maps the 20-part specification to concrete, ordered milestones. Priorities
(in order): payment correctness -> security -> subscription/license sync ->
currency localization -> reliability -> Windows integration -> customer
experience -> maintainability/cost.

Legend: [done] shipped in this scaffold  [partial] skeleton present, needs
completion  [todo] not started  [blocked] needs a human credential/decision.

## Part 1 - Audit (spec part 1) [done]
- Repo is a Rust workspace (`crates/core|cli|shell|gui`) + maturin CLI wheel.
  Extraction engine in `crates/core`; GUI is Slint. NO auth/billing/licensing
  exists. Branding: dark, purple/violet, glossy "Z". See repo `AGENTS.md`.
- Backend is net-new and isolated under `cloud/`. Extraction untouched.

## Milestone 1 - Backend skeleton + Paddle sandbox checkout + webhook verify
Target of this scaffold.
- [done] FastAPI app, config via env, async SQLAlchemy engine.
- [done] DB models + first Alembic migration (users, plans, prices,
  subscriptions, payments, licenses, devices, webhook_events, audit_logs).
- [done] Plan catalog (configurable, no hardcoded limits in the exe).
- [done] Server-side checkout: authenticated plan id -> approved price id ->
  Paddle transaction create -> hosted URL. Idempotent. (spec parts 2, 4)
- [done] Paddle webhook signature verification: raw body, HMAC-SHA256,
  timestamp tolerance, constant-time compare, reject invalid. (spec part 9)
- [done] Ed25519 license token signing + verification library. (spec part 5)
- [done] Tests: webhook verify (valid/tampered/expired/replayed), signing,
  pricing resolution, checkout price-manipulation rejection. (spec part 17)
- [blocked] Real Paddle Sandbox vendor id, API key, client token, webhook
  secret, and price ids -> see PADDLE_SANDBOX_SETUP.md.
- [blocked] KMS-held signing key -> dev uses a locally generated dev key.

## Milestone 2 - Global pricing + lifecycle (spec parts 3, 10)
- [done] Subscription lifecycle state machine (app/services/lifecycle.py): pure,
  tested transitions for free/trialing/active/past_due/paused/canceled/expired;
  renewal extends period + clears grace; failed payment -> past_due with a
  disclosed ~3-day grace then restrict (account kept); cancel keeps access to
  period end then expires; pause/resume. `is_entitled` + `effective_status`.
- [done] Reconciliation wired (app/services/webhooks.py) to drive lifecycle from
  Paddle events, order-tolerant (occurred_at vs last_event_at), and to FREEZE
  billing currency + original price id on first learn (no silent change at
  renewal). grace_until persisted (migration 0002).
- [done] PricePreview service (app/services/pricing_preview.py) + GET
  /v1/pricing/preview: builds the request for wired price ids with an optional
  country override, parses localized tax-correct totals. No client-side FX.
- [blocked] Live PricePreview/reconcile require the sandbox keys + price ids.
- [todo] Server-side geolocation (GeoIP) to auto-pick country; today uses the
  explicit override and otherwise lets Paddle localize.
- [todo] Email notifications on renewal/failure/cancel.

## Milestone 3 - Licensing + device management (spec parts 5, 6, 12)
- [done] Device service (app/services/devices.py): per-plan limits (Free 1 /
  Pro 2 / Power 5) from the catalog, pure/tested activation decisions
  (limit, idempotent reactivation, rate-limit/abuse), random install ids, and
  DB orchestration for register/deactivate/list. Activation history table
  (device_activations, migration 0003).
- [done] Device endpoints (app/routers/devices.py): POST /v1/devices
  (activate + issue the device-bound license token), GET /v1/devices (self
  list), POST /v1/devices/{id}/deactivate. Token issued only for an entitled
  subscription; device limit enforced before issuance.
- [done] Rust licensing client crate (cloud/clients/zipagent-license): verifies
  Ed25519 tokens offline against an embedded public key (key_id rotation),
  device-bound online/offline entitlement with a hard 72h offline-lease cap, and
  feature gating. Interop test verifies a token actually signed by the Python
  backend; `cargo test` (6) + `cargo clippy -D warnings` clean. Standalone cargo
  workspace, so it does not affect the main crates/* CI.
- [todo] Wire the client into the Slint GUI (crates/gui): path dependency,
  random install-id persistence, token storage in Windows Credential
  Manager/DPAPI (new per-OS platform code), embed prod public key(s), online
  refresh + offline lease, feature gates. Extraction stays functional offline.
  (The stateful/risky integration step; see the crate README.)
- [todo] Device transfer/replacement endpoint and admin revocation.
- [blocked] Live issuance needs the webhook-confirmed subscription + signing
  key (dev key works today; prod needs KMS).

## Milestone 4 - India UPI Autopay / RBI e-mandate (spec part 11)
Limits re-verified 2026-12-10 against current RBI + Paddle docs (Paddle UPI
Autopay GA). See cloud/docs/UPI_AUTOPAY.md for sources and the division of
responsibility. Paddle (MoR) performs the e-mandate mechanics: UPI-PIN mandate
authorization at checkout, the RBI pre-debit notification (>=24h before a
renewal), deferred capture (pending->capture), and NPCI ceiling enforcement.
- [done] UPI rules service (app/services/upi.py), pure + unit-tested: the
  recurring-item checkout ceiling (INR + India + under the per-renewal ceiling,
  else Paddle silently drops UPI), payment-method extraction from the Paddle
  transaction payload, the re-authorization decision (a fixed UPI mandate cannot
  be silently retried/raised), and the proration mode (UPI defers to the next
  billing period; immediate proration fails the mandate).
- [done] Ceilings overridable via Settings (upi_recurring_cap_minor /
  upi_per_txn_cap_minor) so they track RBI changes without a code change; NOT
  compiled into the exe. Defaults: 15,000 INR per renewal, 1,00,000 INR per txn.
- [done] Checkout surfaces upi_available + reason (POST /v1/checkout) so a
  mispriced INR plan fails loudly instead of silently losing UPI; card and other
  methods are unaffected.
- [done] Webhook reconcile learns subscriptions.payment_method (migration 0004)
  from transaction events, and now resolves the subscription id from a
  transaction event's subscription_id (previously only subscription events
  matched), so UPI dunning is driven correctly.
- [done] Re-authorization path: GET /v1/subscriptions/me (status +
  reauth_required) and POST /v1/subscriptions/{id}/reauthorize, which starts a
  fresh mandate checkout for a past_due UPI subscription.
- [blocked] Live mandate/renewal/pre-debit flows need the sandbox keys + INR
  price ids wired (PADDLE_SANDBOX_SETUP.md); not yet exercised end to end.
- [todo] Paddle Retain dunning prompts and customer email on a lapsed mandate
  (ties into the M2 email TODO and M5 dashboard).

## Milestone 5 - Dashboards (spec parts 13, 14)
Done 2026-12-10. React + Vite + TypeScript SPA under cloud/dashboard (ZipAgent
dark/violet theme), plus backend account/admin APIs, admin MFA (RFC 6238 TOTP),
RBAC, and per-currency metrics. Dashboard builds clean (`npm run build`); backend
69 tests pass. End-to-end setup consolidated in cloud/docs/SETUP.md.
- [done] Backend: TOTP (app/security/totp.py), per-currency MRR/ARR/revenue +
  churn (app/services/metrics.py), argon2 password hashing + role/amr JWT claims
  + require_admin dependency (app/auth.py), User.role/mfa_* columns (migration
  0005), customer APIs (/v1/account, /v1/billing/history), admin APIs
  (/v1/admin/login|mfa/enroll|mfa/verify|metrics|webhooks/health|subscriptions,
  PATCH correction with AuditLog). Tests: test_totp.py, test_metrics.py.
- [done] Customer dashboard: Overview, Subscription (with UPI re-authorization),
  Billing History, Devices, Account.
- [done] Admin dashboard: password + TOTP login, RBAC-gated, MRR/ARR/revenue per
  currency, active subscriptions, webhook health, audit-logged manual
  entitlement correction.
- [todo] Customer login/registration flow (interim: dashboard accepts a
  backend-minted bearer token in sessionStorage). Move sessions to httpOnly
  cookies for production.
- [todo] Admin bootstrap/seed script (create first admin user). Until then,
  insert the row directly (see SETUP.md section 5).
- [todo] Wire the Paddle checkout widget to the served client token; embed the
  Paddle Customer Portal link where it covers an operation.

## Milestone 6 - Reliability + security hardening (spec parts 15, 16)
Done 2026-12-10 for the in-code surface; infra/ops steps documented in
cloud/docs/HARDENING.md. Backend 84 tests pass.
- [done] Security headers incl. CSP + Permissions-Policy, 1 MB body-size limit,
  per-IP fixed-window rate limiting (ZA_RATE_LIMIT_PER_MINUTE, /healthz exempt),
  CORS exact-origin allowlist with a prod wildcard guard, and production error
  redaction via a global exception handler (app/main.py, app/ratelimit.py,
  app/errors.py). Tests: test_ratelimit.py, test_errors.py.
- [done] Webhook dead-letter + retry worker (app/services/reconcile.py):
  idempotent, order-tolerant, per-event SAVEPOINT isolation, FOR UPDATE SKIP
  LOCKED claiming, exponential backoff via next_attempt_at (migration 0006),
  dead-letter after ZA_WEBHOOK_MAX_ATTEMPTS, redacted last_error. Scheduled job:
  python -m app.jobs.reconcile_job (disposes engine, non-zero exit on dead-letter).
  Admin DLQ visibility + guarded replay: GET /v1/admin/webhooks/dead-letter
  (paginated), POST /v1/admin/webhooks/{id}/reprocess (409 unless dead-lettered,
  row-locked, audit-logged). Tests: test_reconcile.py.
- [done] Review hardening (python + security reviewers): fail-closed is_prod,
  prod startup guards (CORS wildcard + default JWT secret), docs disabled in
  prod, security headers on 429/413/500, webhook rate-limit exemption + stale
  bucket eviction + per-account admin-login throttle, capped webhook body read.
  Reverse-proxy requirement (--proxy-headers) documented in HARDENING.md.
  Tests: test_config.py. Full suite: 97 passed.
- [todo] Infra/ops (environment-specific, see HARDENING.md): backups + restore
  drills, monitoring/alerting (dead-letter > 0, unprocessed growth, 5xx, 429,
  cron dead-man switch), secret rotation runbook, dependency scanning in CI
  (pip-audit / npm audit / cargo audit), edge/shared-store rate limiting at scale.

## Milestone 7 - Testing + deployment + launch (spec parts 17, 20)
- [todo] Full 25-scenario Paddle Sandbox integration suite + security suite.
- [todo] Deployment config (IaC), backup/recovery docs, launch checklist.

## Known limitations (today)
- Not production-ready: no live Paddle calls validated, no KMS, no signing cert,
  no deployed infra. Live integration/e2e/security tests have NOT run.
- UPI Autopay limits were verified 2026-12-10; re-verify before launch and keep
  the Settings ceilings in step with any RBI change.
- Do not advertise unimplemented Pro/Power features; mark them "future".
