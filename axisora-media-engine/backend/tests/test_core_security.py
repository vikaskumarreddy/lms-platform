import pytest
from app.core.security import (
    compute_webhook_signature,
    create_access_token,
    decode_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    mask_secret,
    verify_password,
    verify_webhook_signature,
)


def test_password_hashing():
    pw = "AxisoraStrong!2026"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong", hashed) is False


def test_jwt_access_token_roundtrip():
    token = create_access_token("42", "admin", {"email": "admin@axisoraforge.in"})
    payload = decode_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_secret_encryption_roundtrip():
    raw = "ya29.super-secret-oauth-token"
    enc = encrypt_secret(raw)
    assert enc != raw
    assert decrypt_secret(enc) == raw
    assert mask_secret(raw) == "ya29...oken"


def test_webhook_hmac_verification():
    body = b'{"max_per_source": 10}'
    sig = compute_webhook_signature(body)
    assert verify_webhook_signature(body, f"sha256={sig}") is True
    assert verify_webhook_signature(body, "sha256=deadbeef") is False
    assert verify_webhook_signature(b'tampered', f"sha256={sig}") is False
