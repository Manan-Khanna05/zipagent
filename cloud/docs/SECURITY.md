# Security controls

Maps to spec parts 2, 5, 9, 12, 15, 16. Items marked [scaffold] are implemented
in this milestone; [todo] are planned.

## Payment integrity (spec 2)
- [scaffold] Client never sends amount; server resolves the approved price id
  from an authenticated plan id. Price-manipulation inputs are rejected.
- [scaffold] Idempotent checkout via an idempotency key -> at most one open
  transaction per (user, plan, cycle).
- [scaffold] No card/CVV/bank data ever stored or logged (Paddle MoR holds it).

## Webhooks (spec 9)
- [scaffold] Raw request body preserved before parsing.
- [scaffold] `Paddle-Signature` parsed (`ts` + `h1`); HMAC-SHA256 over
  `ts:body` with the endpoint secret; constant-time compare; timestamp
  tolerance; invalid -> 400 and no state change.
- [scaffold] Dedupe by Paddle event id (unique constraint on `webhook_events`).
- [scaffold] Async processing via an outbox row; reconcile by `occurred_at` +
  authoritative Paddle state so out-of-order delivery is safe.
- [scaffold] Entitlement granted only here, never from a redirect.

## Licensing (spec 5, 12)
- [scaffold] Ed25519 signatures; private key in KMS (dev: local key); short TTL;
  device-bound; <=72h offline lease; `key_id` rotation; unknown key id rejected.
- [todo] App stores tokens in Windows Credential Manager/DPAPI, HTTPS+modern TLS.

## API hardening (spec 15)
- [scaffold] Pydantic validation at every boundary; request size limits.
- [scaffold] Strict CORS allowlist (exact origins, no wildcard in prod).
- [scaffold] Security headers middleware (HSTS, no-sniff, frame-deny, referrer).
- [scaffold] Per-IP rate limiting on sensitive endpoints.
- [scaffold] Production error redaction (no stack traces/secrets to clients).
- [todo] Least-privilege DB role, encryption at rest, secret rotation,
  dependency scanning in CI, secure/HttpOnly cookies for the dashboard.

## Audit (spec 15)
- [scaffold] `audit_logs` table; entitlement changes and manual corrections
  recorded with actor + before/after.

## Abuse / reliability (spec 6, 16)
- [todo] Device activation rate limits + anomaly detection; dead-letter queue;
  scheduled reconciliation; backups; monitoring/alerting.

## Secrets
- No secret in git or any frontend bundle. Server-side Paddle API key never
  reaches the client. See ENV_REFERENCE.md. `.env` is gitignored.
