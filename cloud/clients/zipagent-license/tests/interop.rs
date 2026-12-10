//! End-to-end interop: a token signed by the Python backend
//! (app/security/signing.py) verifies here with the embedded public key. The
//! vector below was produced from a fixed Ed25519 seed so it is reproducible;
//! regenerate it with the backend's signing helper if the format changes.

use zipagent_license::{parse_and_verify, KeyStore, LicenseError};

const PUBKEY_B64URL: &str = "A6EHv_POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg";

// plan=pro, device_id=dev_test, key_id=za-test-1,
// issued_at=1_765_000_000, expires_at=2_765_000_000, offline_lease_until=1_765_259_200.
const TOKEN: &str = "eyJkZXZpY2VfaWQiOiJkZXZfdGVzdCIsImV4cGlyZXNfYXQiOjI3NjUwMDAwMDAsImZlYXR1cmVzIjpbIm5vX3NpemVfY2FwIiwic21hcnRfc3RyZWFtaW5nIl0sImlzc3VlZF9hdCI6MTc2NTAwMDAwMCwia2V5X2lkIjoiemEtdGVzdC0xIiwibGljZW5zZV9pZCI6ImxpY190ZXN0IiwibGltaXRzIjp7ImRldmljZXMiOjJ9LCJvZmZsaW5lX2xlYXNlX3VudGlsIjoxNzY1MjU5MjAwLCJwbGFuIjoicHJvIiwicHJvZHVjdCI6InppcGFnZW50Iiwic3Vic2NyaXB0aW9uX2lkIjoic3ViX3Rlc3QiLCJ1c2VyX2lkIjoidXNyX3Rlc3QiLCJ2IjoxfQ.4jN3pkAHEfhkThmosaaE3Wq3od9o_57ssGx1NxDp3jRJzZqTA15ePePPYQIxMbZD30xuHPOH8luAkTxHaatXDA";

const DEVICE: &str = "dev_test";
const AFTER_ISSUE: i64 = 1_765_000_100;

fn store() -> KeyStore {
    let mut s = KeyStore::new();
    s.add_b64url("za-test-1", PUBKEY_B64URL).unwrap();
    s
}

#[test]
fn verifies_backend_signed_token() {
    let claims = parse_and_verify(TOKEN, &store()).expect("should verify");
    assert_eq!(claims.product, "zipagent");
    assert_eq!(claims.plan, "pro");
    assert_eq!(claims.device_id, DEVICE);
    assert_eq!(claims.limits.devices, 2);
    assert!(claims.has_feature("no_size_cap"));
    assert!(!claims.has_feature("scheduled_extraction"));
}

#[test]
fn entitled_online_only_for_bound_device() {
    let claims = parse_and_verify(TOKEN, &store()).unwrap();
    assert!(claims.entitled_online(AFTER_ISSUE, DEVICE));
    assert!(!claims.entitled_online(AFTER_ISSUE, "other_device"));
}

#[test]
fn offline_lease_capped_at_72h() {
    let claims = parse_and_verify(TOKEN, &store()).unwrap();
    // offline_lease_until == issued_at + 72h == 1_765_259_200
    assert!(claims.entitled_offline(1_765_259_199, DEVICE));
    assert!(!claims.entitled_offline(1_765_259_200, DEVICE));
    assert!(!claims.entitled_offline(AFTER_ISSUE, "other_device"));
}

#[test]
fn tampered_token_fails() {
    // Mutate a character inside the signature segment (not the last, which can
    // be non-canonical base64) so the payload still parses but the Ed25519
    // check fails.
    let dot = TOKEN.find('.').unwrap();
    let idx = dot + 10;
    let orig = &TOKEN[idx..idx + 1];
    let repl = if orig == "A" { "B" } else { "A" };
    let bad = format!("{}{}{}", &TOKEN[..idx], repl, &TOKEN[idx + 1..]);
    assert_eq!(
        parse_and_verify(&bad, &store()).unwrap_err(),
        LicenseError::BadSignature
    );
}

#[test]
fn unknown_key_id_rejected() {
    let empty = KeyStore::new();
    assert_eq!(
        parse_and_verify(TOKEN, &empty).unwrap_err(),
        LicenseError::UnknownKeyId
    );
}

#[test]
fn malformed_token_rejected() {
    assert_eq!(
        parse_and_verify("not-a-token", &store()).unwrap_err(),
        LicenseError::Malformed
    );
}
