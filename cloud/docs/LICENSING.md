# Cloud licensing design

Entitlement is a short-lived, device-bound token signed with Ed25519. The
private key lives only in cloud KMS (dev uses a locally generated key). The
desktop app embeds the public key(s) by `key_id` and verifies offline.

## Token format

A compact JSON payload, canonicalized, signed; transported as
`base64url(payload) + "." + base64url(signature)`.

```json
{
  "v": 1,
  "key_id": "za-prod-1",
  "user_id": "usr_...",
  "license_id": "lic_...",
  "product": "zipagent",
  "subscription_id": "sub_...",
  "plan": "pro",
  "features": ["no_size_cap", "smart_streaming", "space_reclaim", "batch_queue", "integrity_verify"],
  "device_id": "dev_...",
  "limits": { "devices": 2 },
  "issued_at": 1765000000,
  "expires_at": 1765086400,
  "offline_lease_until": 1765259200
}
```

- `expires_at`: online lifetime (default 24h). The app re-syncs before this.
- `offline_lease_until`: hard offline cap, <=72h from issue. Past this the app
  must re-contact the server; it never permanently unlocks from a local file.
- `device_id`: binds the token to one registered device; a copied token on
  another device fails the device check.
- `key_id`: lets us rotate signing keys; the app keeps a small map of valid
  public keys. An unknown `key_id` is rejected.

## Issuance rules
- A token is issued ONLY after a Paddle webhook confirms payment and the
  subscription is in an entitled state (active/trialing). A browser success
  redirect is NEVER sufficient.
- Issuance enforces the device limit for the plan before binding a new device.
- Revocation: a revoked license/device causes the next sync to fail and no new
  token to be issued; the current token still expires on its own short TTL.

## App-side verification (Rust GUI, later milestone)
1. Verify the Ed25519 signature against the embedded public key for `key_id`.
2. Check `product == "zipagent"`, `expires_at`/`offline_lease_until` vs now,
   and `device_id` matches this install's random id.
3. Cache the token in Windows Credential Manager / DPAPI (never plaintext, never
   a JSON file an editor could flip).
4. Enforce feature gates from `features`/`limits`. Extraction stays functional
   within the offline lease; gating applies to Pro/Power-only features.

## Key handling
- Private key: KMS, sign-only, no export. Dev: local PEM in `ZA_LICENSE_SIGNING_KEY`.
- Public keys embedded in the app, keyed by `key_id`, to allow overlap during
  rotation.
