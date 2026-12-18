"""HTTP-layer smoke tests for the password reset flow.

These exercise request validation only, matching tests/test_http_layer.py's
no-database style. The full forgot -> email -> reset -> login round trip is
verified manually against the real local Postgres instance (see
BACKEND_TODO.md item #2), since no DB-backed test fixtures exist yet.
"""
import logging

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import password_reset_service

client = TestClient(app)


def test_forgot_password_validates_email_shape():
    response = client.post("/api/v1/auth/password/forgot", json={"email": "not-an-email"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_reset_password_validates_payload_shape():
    response = client.post("/api/v1/auth/password/reset", json={"token": "x"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_deliver_reset_email_swallows_sender_errors(monkeypatch, caplog):
    class FailingSender:
        async def send(self, to, subject, body_text):
            raise RuntimeError("smtp exploded")

    monkeypatch.setattr(password_reset_service, "get_email_sender", lambda: FailingSender())

    with caplog.at_level(logging.ERROR, logger="app.password_reset"):
        await password_reset_service._deliver_reset_email("user@example.com", "Subject", "Body")

    assert any("Failed to send password reset email" in r.getMessage() for r in caplog.records)
