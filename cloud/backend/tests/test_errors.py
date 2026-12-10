"""Production error-redaction tests (spec part 15)."""

from __future__ import annotations

from app.errors import GENERIC_MESSAGE, error_body


def test_prod_hides_internal_detail():
    body = error_body(ValueError("secret db dsn in message"), is_prod=True)
    assert body == {"detail": GENERIC_MESSAGE}
    assert "secret" not in body["detail"]
    assert "ValueError" not in body["detail"]


def test_dev_includes_detail():
    body = error_body(ValueError("boom"), is_prod=False)
    assert "boom" in body["detail"]
    assert "ValueError" in body["detail"]
