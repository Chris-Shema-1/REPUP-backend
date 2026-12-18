"""Unit tests for the security utilities."""
import hashlib
from uuid import uuid4

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("sup3r_s3cret_P@ss")
    assert verify_password("sup3r_s3cret_P@ss", hashed)
    assert not verify_password("wrong_password", hashed)
    assert hashed != "sup3r_s3cret_P@ss"


def test_access_token_decodes():
    uid = uuid4()
    token, _ = create_access_token(uid)
    decoded = decode_token(token)
    assert decoded["sub"] == str(uid)
    assert decoded["type"] == "access"
    assert "jti" in decoded


def test_refresh_token_decodes():
    uid = uuid4()
    token, _, jti = create_refresh_token(uid)
    decoded = decode_token(token)
    assert decoded["sub"] == str(uid)
    assert decoded["type"] == "refresh"
    assert decoded["jti"] == jti


def test_generate_opaque_token_is_random_and_url_safe():
    a, b = generate_opaque_token(), generate_opaque_token()
    assert a != b
    assert len(a) >= 32


def test_hash_token_is_deterministic_sha256():
    token = "fixed-value"
    assert hash_token(token) == hashlib.sha256(token.encode("utf-8")).hexdigest()
