from collections import deque

from fastapi.testclient import TestClient

from backend.api.dependencies import optional_user
from backend.infrastructure.database import transaction
from backend.main import app
from backend.services import host_metrics, listings


def test_takedown_authorizes_platform_roles_and_notifies_owner(monkeypatch):
    user = {"user_id": 10, "role_code": "tenant"}
    monkeypatch.setitem(app.dependency_overrides, optional_user, lambda: user)
    monkeypatch.setitem(app.dependency_overrides, transaction, lambda: None)
    row = {"owner_user_id": 22, "status": "listed"}
    monkeypatch.setattr(listings, "listing_row", lambda db, listing_id, lock: row)
    updates, audits, notices = [], [], []
    monkeypatch.setattr(listings, "run", lambda db, sql, **params: updates.append((sql, params)))
    monkeypatch.setattr(listings, "audit", lambda *args: audits.append(args))
    monkeypatch.setattr(listings, "notice", lambda *args: notices.append(args))
    client = TestClient(app)
    url, body = "/api/ops/listings/7/takedown", {"reason": "需重新核对房源信息"}
    assert client.post(url, json=body).status_code == 403
    assert not updates
    for user_role in ("operator", "admin"):
        user["role_code"] = user_role
        assert client.post(url, json=body).json()["data"] == {"status": "offline"}
    assert len(updates) == 4 and len(audits) == len(notices) == 2
    assert notices[0][1] == 22 and body["reason"] in notices[0][-1]
    row["status"] = "rented"
    assert client.post(url, json=body).status_code == 409
    assert len(updates) == 4


def test_host_metrics_are_admin_only_and_derive_rates_between_samples(monkeypatch):
    user = {"user_id": 10, "role_code": "operator"}
    monkeypatch.setitem(app.dependency_overrides, optional_user, lambda: user)
    monkeypatch.setattr(host_metrics, "_previous", None)
    monkeypatch.setattr(host_metrics, "_history", deque(maxlen=61))
    clock = iter((100, 101, 101, 102))
    readings = iter(((100, 50, (100, 200), (400, 500)), (110, 53, (200, 500), (420, 560))))
    monkeypatch.setattr(host_metrics, "monotonic", lambda: next(clock))
    monkeypatch.setattr(host_metrics, "_read_counters", lambda: next(readings))
    client = TestClient(app)
    url = "/api/admin/host-metrics"
    assert client.get(url).status_code == 403
    user["role_code"] = "admin"
    host_metrics._sample()
    host_metrics._sample()
    first = client.get(url).json()["data"]
    second = client.get(url).json()["data"]
    assert first == second
    assert len(first["samples"]) == 2
    assert first["samples"][0]["cpu_percent"] is None
    assert 0 <= second["memory_percent"] <= 100
    assert second["cpu_percent"] == 70
    assert (second["disk_read_bps"], second["disk_write_bps"]) == (100, 300)
    assert (second["network_receive_bps"], second["network_send_bps"]) == (20, 60)
