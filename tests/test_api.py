from fastapi.testclient import TestClient

from backend.main import app


def test_invalid_registration_does_not_echo_password():
    response = TestClient(app).post("/api/auth/register", json={
        "phone": "invalid", "password": "SecretPassword123", "role": "admin",
    })
    assert response.status_code == 422
    assert response.json()["code"] == 422
    assert "SecretPassword123" not in response.text


def test_profile_requires_authentication():
    response = TestClient(app).get("/api/me/tenant-profile")
    assert response.status_code == 401
    assert response.json()["data"] is None
