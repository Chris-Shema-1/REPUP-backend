"""HTTP-layer smoke tests for the password reset flow.

These exercise request validation only, matching tests/test_http_layer.py's
no-database style. The full forgot -> email -> reset -> login round trip is
verified manually against the real local Postgres instance (see
BACKEND_TODO.md item #2), since no DB-backed test fixtures exist yet.
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_forgot_password_validates_email_shape():
    response = client.post("/api/v1/auth/password/forgot", json={"email": "not-an-email"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_reset_password_validates_payload_shape():
    response = client.post("/api/v1/auth/password/reset", json={"token": "x"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
