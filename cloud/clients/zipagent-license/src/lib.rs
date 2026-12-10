//! Offline verification of ZipAgent license tokens (spec parts 5, 12).
//!
//! A token is `base64url(payload_json) + "." + base64url(signature)`, signed by
//! the cloud with Ed25519. This crate verifies the signature against a public
//! key embedded in the app, parses the claims, and decides entitlement. It does
//! no network or disk I/O: the GUI owns caching (Windows Credential Manager /
//! DPAPI) and refresh. See README.md for the integration plan.
//!
//! No local file can permanently unlock the app: a token carries a short online
//! expiry and a hard offline lease (at most 72h), and it is bound to one device.

use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use base64::Engine;
use ed25519_dalek::{Signature, VerifyingKey};
use serde::Deserialize;

/// The only product value this app accepts.
pub const PRODUCT: &str = "zipagent";

/// The maximum offline lease the client will honor, regardless of what a token
/// claims (defense in depth against a server misconfiguration): 72 hours.
pub const MAX_OFFLINE_LEASE_SECS: i64 = 72 * 3600;

#[derive(Debug, PartialEq, Eq)]
pub enum LicenseError {
    Malformed,
    BadBase64,
    BadSignature,
    UnknownKeyId,
    WrongProduct,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Limits {
    pub devices: u32,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Claims {
    pub v: u32,
    pub key_id: String,
    pub user_id: String,
    pub license_id: String,
    pub product: String,
    pub subscription_id: String,
    pub plan: String,
    pub features: Vec<String>,
    pub device_id: String,
    pub limits: Limits,
    pub issued_at: i64,
    pub expires_at: i64,
    pub offline_lease_until: i64,
}

impl Claims {
    /// Whether a named paid feature is granted.
    pub fn has_feature(&self, feature: &str) -> bool {
        self.features.iter().any(|f| f == feature)
    }

    /// Entitled while online: the token has not passed its short expiry and is
    /// bound to this device.
    pub fn entitled_online(&self, now_unix: i64, device_id: &str) -> bool {
        self.device_id == device_id && now_unix < self.expires_at
    }

    /// Entitled while offline: the cached token is still within BOTH the token's
    /// own offline lease and the client's hard 72h cap from issue, and is bound
    /// to this device. Used when the server is unreachable.
    pub fn entitled_offline(&self, now_unix: i64, device_id: &str) -> bool {
        if self.device_id != device_id {
            return false;
        }
        let hard_cap = self.issued_at.saturating_add(MAX_OFFLINE_LEASE_SECS);
        let lease_end = self.offline_lease_until.min(hard_cap);
        now_unix < lease_end
    }
}

/// A set of trusted public keys the app embeds, keyed by `key_id` to allow
/// rotation (an overlap window where two keys are valid).
pub struct KeyStore {
    keys: Vec<(String, VerifyingKey)>,
}

impl KeyStore {
    pub fn new() -> Self {
        Self { keys: Vec::new() }
    }

    /// Add a trusted key from its raw 32-byte public key, base64url (no pad).
    pub fn add_b64url(&mut self, key_id: &str, raw_b64url: &str) -> Result<(), LicenseError> {
        let bytes = URL_SAFE_NO_PAD
            .decode(raw_b64url.as_bytes())
            .map_err(|_| LicenseError::BadBase64)?;
        let arr: [u8; 32] = bytes
            .as_slice()
            .try_into()
            .map_err(|_| LicenseError::BadBase64)?;
        let key = VerifyingKey::from_bytes(&arr).map_err(|_| LicenseError::BadBase64)?;
        self.keys.push((key_id.to_string(), key));
        Ok(())
    }

    fn get(&self, key_id: &str) -> Option<&VerifyingKey> {
        self.keys
            .iter()
            .find(|(id, _)| id == key_id)
            .map(|(_, k)| k)
    }
}

impl Default for KeyStore {
    fn default() -> Self {
        Self::new()
    }
}

fn split_token(token: &str) -> Result<(&str, &str), LicenseError> {
    let mut parts = token.splitn(2, '.');
    let payload = parts.next().ok_or(LicenseError::Malformed)?;
    let sig = parts.next().ok_or(LicenseError::Malformed)?;
    if payload.is_empty() || sig.is_empty() {
        return Err(LicenseError::Malformed);
    }
    Ok((payload, sig))
}

/// Parse and cryptographically verify a token against the embedded keys.
///
/// Verifies: structure, that `key_id` is a trusted key, the Ed25519 signature
/// over the exact payload bytes, and that the product matches. It does NOT check
/// expiry or device here; use the `Claims::entitled_*` methods for that, so the
/// caller can distinguish online vs offline entitlement.
pub fn parse_and_verify(token: &str, keys: &KeyStore) -> Result<Claims, LicenseError> {
    let (payload_b64, sig_b64) = split_token(token)?;
    let payload = URL_SAFE_NO_PAD
        .decode(payload_b64.as_bytes())
        .map_err(|_| LicenseError::BadBase64)?;
    let sig_bytes = URL_SAFE_NO_PAD
        .decode(sig_b64.as_bytes())
        .map_err(|_| LicenseError::BadBase64)?;

    // Peek the key_id before trusting anything else in the payload.
    let claims: Claims = serde_json::from_slice(&payload).map_err(|_| LicenseError::Malformed)?;
    let key = keys.get(&claims.key_id).ok_or(LicenseError::UnknownKeyId)?;

    let sig_arr: [u8; 64] = sig_bytes
        .as_slice()
        .try_into()
        .map_err(|_| LicenseError::BadSignature)?;
    let signature = Signature::from_bytes(&sig_arr);
    key.verify_strict(&payload, &signature)
        .map_err(|_| LicenseError::BadSignature)?;

    if claims.product != PRODUCT {
        return Err(LicenseError::WrongProduct);
    }
    Ok(claims)
}
