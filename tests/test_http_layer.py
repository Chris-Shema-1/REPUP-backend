"""Smoke tests for the HTTP layer — verify routing, response envelope, auth guards.

These tests exercise FastAPI without touching the database.
"""
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_returns_ok():
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200


def test_openapi_schema_generates():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    body = response.json()
    assert body["info"]["title"]
    assert "/api/v1/auth/register" in body["paths"]
    assert "/api/v1/workouts" in body["paths"]
    assert "/api/v1/leaderboards/global" in body["paths"]


def test_protected_route_rejects_without_token():
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "AUTHENTICATION_ERROR"


def test_protected_route_rejects_invalid_token():
    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False


def test_request_validation_returns_validation_error():
    # Missing required fields -> 422 with VALIDATION_ERROR code
    response = client.post("/api/v1/auth/register", json={"email": "not-an-email"})
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_route_returns_404_envelope():
    response = client.get("/api/v1/nonexistent")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "NOT_FOUND"
