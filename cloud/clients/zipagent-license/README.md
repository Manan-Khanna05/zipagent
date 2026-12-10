# zipagent-license

Offline verification of ZipAgent Ed25519 license tokens for the desktop app
(spec parts 5, 12). Pure logic, no I/O. It is its own cargo workspace so it
builds and tests independently of the main `crates/*` workspace and does not
affect that CI.

## What it does
- `parse_and_verify(token, &KeyStore)` splits `base64url(payload).base64url(sig)`,
  verifies the Ed25519 signature over the exact payload bytes against an embedded
  public key selected by `key_id`, and checks the product.
- `Claims::entitled_online(now, device_id)` / `entitled_offline(now, device_id)`
  decide access; the offline path is hard-capped at 72h from issue regardless of
  what the token claims.
- `Claims::has_feature(name)` gates Pro/Power features.

## Test
```powershell
cd cloud/clients/zipagent-license
cargo test
```
`tests/interop.rs` verifies a token actually signed by the Python backend
(`app/security/signing.py`), proving the cloud -> app chain.

## Remaining GUI integration (not done here; the risky, stateful part)
This crate is the verification core only. Wiring it into the Slint GUI
(`crates/gui`) is a later step and must NOT touch the extraction engine:
1. Add `zipagent-license` as a path dependency of `crates/gui`.
2. Generate a random install id on first run; persist it (not a MAC/fingerprint).
3. Store the fetched token in the Windows Credential Manager (DPAPI-backed),
   never in `settings.json`. Add platform code under `crates/gui/src/platform/`
   (one file per OS) per the repo's platform rule in AGENTS.md.
4. Embed the production public key(s) in a `KeyStore`, keyed by `key_id`.
5. On launch: try the cached token (offline path); refresh from the cloud before
   `expires_at` when online. Gate Pro/Power features on `has_feature`. Extraction
   stays fully functional within the offline lease and for Free-tier use.
6. Build/sign (Authenticode) and verify updates; keep `cargo fmt`/`clippy` clean.
