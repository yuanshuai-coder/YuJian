from fastapi.testclient import TestClient

from backend.infrastructure.database import transaction
from backend.main import app
from backend.services import listings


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


def test_public_listing_options_and_filters(monkeypatch):
    choices = {"district": ["沙河口区"], "layout": ["一室一厅"]}
    monkeypatch.setattr(listings.search_repository, "options", lambda: choices)
    monkeypatch.setitem(app.dependency_overrides, transaction, lambda: None)
    queries = []

    def page(db, query, **params):
        queries.append(params)
        assert "rent_monthly>=:budget_min" in query and "approved_revision IS NOT NULL" in query
        return {"items": [], "total": 0}

    monkeypatch.setattr(listings, "page", page)
    client = TestClient(app)
    assert client.get("/api/listings/options").json()["data"] == choices
    response = client.get("/api/listings", params={"budget_min": 1200, "budget": 1500, "lease_months": 6,
                                                   "allow_pet": "true"})
    assert response.status_code == 200
    assert {key: queries[0][key] for key in ("budget_min", "budget", "lease_months", "allow_pet")} == {
        "budget_min": 1200, "budget": 1500, "lease_months": 6, "allow_pet": True,
    }
    assert client.get("/api/listings?budget_min=1501&budget=1500").status_code == 422
    assert len(queries) == 1
