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
- [partial] Token issuance tied to webhook-confirmed payment; offline lease
  <=72h; revocation/renewal/expiry. Issuance service skeleton present.
- [todo] Device register/activate/deactivate/transfer; per-plan limits (Pro 2 /
  Power 5); random install ids; rate limits + abuse detection.
- [todo] Rust GUI licensing client: fetch/cache token in Windows Credential
  Manager/DPAPI, verify Ed25519 locally, enforce feature gates, offline lease.
  New GUI module; extraction stays functional offline within the lease.

## Milestone 4 - India UPI Autopay / RBI e-mandate (spec part 11) [blocked]
- Verify CURRENT RBI + Paddle limits at implementation time (do not hardcode).
  Mandate auth, pre-debit notifications, pending->capture, renewal/failure.

## Milestone 5 - Dashboards (spec parts 13, 14)
- [todo] Customer web dashboard (ZipAgent dark/violet theme): Overview,
  Subscription, Billing History, Devices, Account. Use Paddle Customer Portal
  where it already covers an operation.
- [todo] Admin dashboard: MFA + RBAC, audit-logged, MRR/ARR/churn, country/
  currency sales, device + webhook health, manual entitlement correction.

## Milestone 6 - Reliability + security hardening (spec parts 15, 16)
- [todo] Dead-letter queue, scheduled reconciliation job, backups, monitoring/
  alerting, secret rotation, dependency scanning, security headers, CORS
  allowlist, rate limiting, production error redaction.

## Milestone 7 - Testing + deployment + launch (spec parts 17, 20)
- [todo] Full 25-scenario Paddle Sandbox integration suite + security suite.
- [todo] Deployment config (IaC), backup/recovery docs, launch checklist.

## Known limitations (today)
- Not production-ready: no live Paddle calls validated, no KMS, no signing cert,
  no deployed infra. Live integration/e2e/security tests have NOT run.
- UPI Autopay limits must be re-verified against current RBI/Paddle docs.
- Do not advertise unimplemented Pro/Power features; mark them "future".
