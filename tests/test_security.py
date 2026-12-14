"""Unit tests for the security utilities."""
from uuid import uuid4

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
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
