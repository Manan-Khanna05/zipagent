# Environment variable reference

All configuration is env-driven; NO secret is committed. Copy
`cloud/backend/.env.example` to `.env` for local dev. In sandbox/staging/prod,
inject these from a managed secret store (never a file in git).

| Variable | Required | Example (dev) | Notes |
|---|---|---|---|
| `ZA_ENV` | yes | `dev` | One of dev/sandbox/staging/prod. Gates live Paddle calls. |
| `ZA_DATABASE_URL` | yes | `postgresql+asyncpg://za:za@localhost:5432/za_dev` | Async driver. Use a least-privilege DB role. |
| `ZA_JWT_SECRET` | yes | (32+ random bytes, base64) | Signs access/refresh JWTs. Rotate periodically. |
| `ZA_ACCESS_TOKEN_TTL_SECONDS` | no | `900` | Short-lived access token. |
| `ZA_REFRESH_TOKEN_TTL_SECONDS` | no | `2592000` | Rotating refresh token. |
| `ZA_PADDLE_ENV` | yes | `sandbox` | `sandbox` or `production`. Chooses the Paddle API base URL. |
| `ZA_PADDLE_API_KEY` | yes (for live calls) | `sk_...` | Server-side only. NEVER shipped to the client. |
| `ZA_PADDLE_CLIENT_TOKEN` | no | `live_... / test_...` | Public client-side token (checkout), safe for the browser only. |
| `ZA_PADDLE_WEBHOOK_SECRET` | yes (for webhooks) | `pdl_ntfset_...` | Endpoint secret for `Paddle-Signature` HMAC. |
| `ZA_PADDLE_WEBHOOK_TOLERANCE_SECONDS` | no | `300` | Max clock skew for webhook timestamp. |
| `ZA_LICENSE_SIGNING_KEY` | yes | (Ed25519 PEM, dev only) | DEV ONLY. In prod the private key lives in KMS and is never in an env var. |
| `ZA_LICENSE_KEY_ID` | yes | `za-dev-1` | Key id embedded in tokens for rotation. |
| `ZA_LICENSE_TTL_SECONDS` | no | `86400` | Online token lifetime. |
| `ZA_OFFLINE_LEASE_SECONDS` | no | `259200` | Max 72h offline lease. |
| `ZA_GEOIP_DB_PATH` | no | `/data/GeoLite2-Country.mmdb` | For server-side country detection. Falls back to `Accept-Language`/manual override. |
| `ZA_CORS_ALLOWLIST` | yes | `https://app.zipagent.dev` | Comma-separated exact origins. No wildcard in prod. |
| `ZA_RATE_LIMIT_PER_MINUTE` | no | `60` | Per-IP fixed-window request limit (`/healthz` exempt). `0` disables. In-process per worker; a multi-node deploy needs a shared store (see HARDENING.md). |
| `ZA_WEBHOOK_MAX_ATTEMPTS` | no | `5` | Retry ceiling before a webhook event becomes a dead-letter (spec 16). |
| `ZA_MAX_BODY_BYTES` | no | `1000000` | Max request body size; larger is rejected with 413. |
| `ZA_UPI_RECURRING_CAP_MINOR` | no | `1500000` | India UPI Autopay per-renewal ceiling in paise (default 15,000 INR). Keep in step with current RBI rules. |
| `ZA_UPI_PER_TXN_CAP_MINOR` | no | `10000000` | India UPI hard per-transaction ceiling in paise (default 1,00,000 INR). |

## Generating a dev signing key

```powershell
python -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey; from cryptography.hazmat.primitives import serialization as s; k=Ed25519PrivateKey.generate(); import base64; print(k.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()).decode())"
```

The matching public key is embedded in the Rust app. Export it with
`python -m app.security.signing export-public` (dev helper) and paste the raw
32-byte base64 into the app's `license::PUBLIC_KEYS` map keyed by `ZA_LICENSE_KEY_ID`.

## Production signing key (KMS)

In prod, DO NOT set `ZA_LICENSE_SIGNING_KEY`. Instead configure
`ZA_LICENSE_KMS_KEY_ID` and grant the API service sign-only access to a cloud
KMS Ed25519 key. The signing adapter selects KMS when `ZA_ENV=prod`.
