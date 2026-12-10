"""TOTP tests, including RFC 6238 Appendix B vectors (spec part 14)."""

from __future__ import annotations

from app.security import totp

# RFC 6238 Appendix B seed: ASCII "12345678901234567890", base32-encoded.
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


def test_rfc6238_vector_t59():
    # RFC 6238: SHA1, 8 digits, T=59s -> counter 1 -> 94287082.
    assert totp.totp(RFC_SECRET, 59, digits=8) == "94287082"


def test_rfc6238_vector_later():
    assert totp.totp(RFC_SECRET, 1_111_111_109, digits=8) == "07081804"
    assert totp.totp(RFC_SECRET, 1_111_111_111, digits=8) == "14050471"


def test_verify_accepts_current_code():
    now = 1_765_000_000
    code = totp.totp(RFC_SECRET, now)
    assert totp.verify(RFC_SECRET, code, now) is True


def test_verify_allows_one_step_skew():
    now = 1_765_000_000
    prev = totp.totp(RFC_SECRET, now - 30)
    assert totp.verify(RFC_SECRET, prev, now, window=1) is True


def test_verify_rejects_out_of_window_code():
    now = 1_765_000_000
    old = totp.totp(RFC_SECRET, now - 300)
    assert totp.verify(RFC_SECRET, old, now, window=1) is False


def test_verify_rejects_empty_and_wrong():
    now = 1_765_000_000
    assert totp.verify(RFC_SECRET, "", now) is False
    assert totp.verify(RFC_SECRET, "000000", now) is False


def test_generate_secret_is_base32_and_unique():
    a = totp.generate_secret()
    b = totp.generate_secret()
    assert a != b
    assert set(a) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


def test_provisioning_uri_shape():
    uri = totp.provisioning_uri("ABC234", account_name="admin@example.com", issuer="ZipAgent")
    assert uri.startswith("otpauth://totp/")
    assert "secret=ABC234" in uri
    assert "issuer=ZipAgent" in uri
