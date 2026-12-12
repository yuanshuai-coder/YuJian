from datetime import date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient

from backend.api.dependencies import optional_user
from backend.infrastructure.database import transaction
from backend.main import app
from backend.services import operations


def test_daily_overview_validates_period_and_zero_fills_business_dates(monkeypatch):
    user = {"user_id": 1, "role_code": "admin"}
    monkeypatch.setitem(app.dependency_overrides, optional_user, lambda: user)
    monkeypatch.setitem(app.dependency_overrides, transaction, lambda: None)
    monkeypatch.setattr(operations, "today", lambda: date(2026, 12, 11))

    def rows(db, query, first, stop):
        assert first == datetime(2026, 12, 4, 16)
        assert stop == datetime(2026, 12, 11, 16)
        return [{"day": date(2026, 12, 11), "listings": 3, "appointments": 2, "contracts": 1, "amount": Decimal("123.4")}]

    monkeypatch.setattr(operations, "all_rows", rows)
    client = TestClient(app)
    endpoint = "/api/ops/business-summary/daily"
    assert client.get(endpoint).status_code == 403
    user["role_code"] = "operator"
    assert client.get(endpoint, params={"days": 14}).status_code == 422
    dates = client.get(endpoint, params={"days": 7}).json()["data"]
    assert len(dates) == 7
    assert dates[0] == {"day": "2026-12-05", "listings": 0, "appointments": 0, "contracts": 0, "amount": "0.00"}
    assert dates[-1] == {"day": "2026-12-11", "listings": 3, "appointments": 2, "contracts": 1, "amount": "123.40"}
