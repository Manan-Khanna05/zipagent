# ZipAgent Cloud: reliability + security hardening (milestone 6)

Covers spec parts 15–16. What is implemented in code, how to operate it, and the
remaining ops/infra steps that are environment-specific (not code).

## In code today

### Request hardening (app/main.py)
- **Security headers** on every response: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, HSTS, a
  `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (this is
  a JSON API that loads no resources), and a restrictive `Permissions-Policy`.
- **Body-size limit**: requests over `ZA_MAX_BODY_BYTES` (default 1 MB) are
  rejected with 413 by declared Content-Length; the unauthenticated webhook
  endpoint also caps the actual bytes it reads (chunked bodies have no length).
- **Rate limiting**: per-client-IP fixed window, `ZA_RATE_LIMIT_PER_MINUTE`
  (default 60), `/healthz` and `/v1/webhooks/*` (signature-verified) exempt. Over
  the limit → 429 + `Retry-After`. The limiter evicts stale windows so it cannot
  grow without bound. Admin credential endpoints have an additional per-account
  throttle (10 / 10 min) independent of the per-IP limit.
- **CORS**: exact-origin allowlist (`ZA_CORS_ALLOWLIST`), outermost so error
  responses stay readable cross-origin.
- **Error redaction**: unhandled exceptions are logged in full server-side and
  return a generic `{"detail": "internal server error"}` in prod; full detail is
  shown only in non-prod. 429/413/500 responses carry the security headers.
- **Fail-closed prod guards**: any `ZA_ENV` that is not an explicit non-prod
  value (`dev`/`test`/`local`/`ci`) is treated as production. In prod, startup
  refuses a wildcard CORS origin and a default/empty `ZA_JWT_SECRET`, and the
  interactive docs (`/docs`, `/redoc`, `/openapi.json`) are disabled.

> **Reverse-proxy requirement**: the rate limiter and client-IP logging use the
> socket peer, which behind a proxy is the proxy's IP (one shared bucket for
> everyone). Run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy CIDR>`
> so the real client IP is used. Never trust a raw `X-Forwarded-For` in app code.
> Also set a body-size cap at the proxy (e.g. nginx `client_max_body_size`).

### Webhook reliability (spec 16)
- Intake verifies the signature and stores the raw event once, deduped by Paddle
  event id (`routers/webhooks.py`, `services/webhooks.py`).
- Processing is a separate worker (`services/reconcile.py`): idempotent,
  order-tolerant reconciliation. Each event is handled in isolation — a failure
  records `attempts` + `last_error` and is retried later, so one bad event never
  stalls the queue.
- **Dead-letter**: after `ZA_WEBHOOK_MAX_ATTEMPTS` (default 5) failures an event
  is a dead-letter. Each failure schedules the next retry with exponential
  backoff via the `next_attempt_at` column (migration 0006); the worker only
  picks up events that are due.
- Each event is reconciled inside its own SAVEPOINT (a failure rolls back that
  event's writes and leaves the session usable), and rows are claimed with
  `FOR UPDATE SKIP LOCKED` so overlapping worker runs do not double-process.
  `last_error` stores only the exception class + a short message (no raw payload).

#### Operating the worker
Run the reconciliation job on a short timer (every minute is fine):

```bash
python -m app.jobs.reconcile_job
```

Cron example:

```cron
* * * * * cd /srv/zipagent/cloud/backend && /srv/zipagent/.venv/bin/python -m app.jobs.reconcile_job
```

Or a Kubernetes `CronJob` running the same command. It is safe to run
concurrently with the API and safe to re-run.

#### Inspecting + replaying dead-letters (admin, MFA required)
- `GET /v1/admin/webhooks/health` — totals (total / unprocessed / failed).
- `GET /v1/admin/webhooks/dead-letter` — events out of retry budget, with
  `last_error`.
- `POST /v1/admin/webhooks/{event_id}/reprocess` — reset an event's retry budget
  so the worker tries it again (audit-logged). Reconciliation is idempotent, so
  a replay is safe.

## Environment-specific (infra/ops, not code)

These are deployment steps; do them before launch (ties into milestone 7).

- **Rate limiting at scale**: the in-process limiter is per worker. For a
  multi-process/multi-node deployment, enforce a global limit at the edge (API
  gateway / load balancer) or with a shared store (Redis). Keep the in-process
  limiter as a backstop.
- **Secret rotation**: rotate `ZA_JWT_SECRET`, `ZA_PADDLE_API_KEY`,
  `ZA_PADDLE_WEBHOOK_SECRET` and the license signing key on a schedule and on any
  suspected exposure. Signing keys are versioned by `ZA_LICENSE_KEY_ID` — publish
  the new public key to clients before switching the active signing key. Never
  put the private signing key in an env var in prod; use KMS
  (`ZA_LICENSE_KMS_KEY_ID`).
- **Backups + recovery**: automated PostgreSQL backups (PITR where available),
  periodic restore drills, documented RPO/RTO.
- **Monitoring + alerting**: alert on dead-letter count > 0, webhook `unprocessed`
  growth, 5xx rate, 429 spikes, and reconciliation-job failures/absence (dead
  man's switch on the cron). Scrape metrics or ship structured logs.
- **Dependency scanning**: run `pip-audit` (Python) and `npm audit` (dashboard)
  in CI; fail on high-severity advisories. The license crate: `cargo audit`.
- **Transport**: terminate TLS at the edge; HSTS is already sent. Serve the
  dashboard over HTTPS from the allowlisted origin only.

## Not production-ready yet
Live Paddle integration and the full security/e2e suites (milestone 7) have not
run. This milestone hardens the surface and makes webhook processing operable; it
does not substitute for that validation.
