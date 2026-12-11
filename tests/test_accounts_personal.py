import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.main import app
from backend.schemas.accounts import PasswordChange
from backend.services import accounts, certifications


def test_personal_data_and_certification_require_login():
    client = TestClient(app)
    assert client.get("/api/me/personal-info").status_code == 401
    assert client.get("/api/me/identity-verification").status_code == 401
    assert client.get("/api/me/notifications/unread").status_code == 401
    assert client.post("/api/me/password", json={
        "current_password": "current-password", "new_password": "a-new-password",
    }).status_code == 401


def test_password_change_verifies_current_password_and_revokes_sessions(monkeypatch):
    user = {"user_id": 4, "role_code": "tenant", "session_epoch": 3}
    original = accounts.hasher.hash("current-password")
    writes = []
    monkeypatch.setattr(accounts, "one", lambda *_, **__: {"password_hash": original, "status": 1, "session_epoch": 3})
    monkeypatch.setattr(accounts, "limited", lambda *_: None)
    monkeypatch.setattr(accounts, "audit", lambda *_: None)
    monkeypatch.setattr(accounts, "run", lambda db, query, **params: writes.append((query, params)))
    with pytest.raises(HTTPException) as error:
        accounts.change_password(PasswordChange(current_password="wrong-pass", new_password="a-new-password"), user, None)
    assert error.value.status_code == 422 and writes == []
    accounts.change_password(PasswordChange(current_password="current-password", new_password="a-new-password"), user, None)
    assert "session_epoch=session_epoch+1" in writes[0][0]
    assert accounts.hasher.verify(writes[0][1]["digest"], "a-new-password")


def test_tenant_cannot_review_identity_application():
    with pytest.raises(HTTPException) as error:
        certifications.decide_tenant_certification(9, None, {"user_id": 9, "role_code": "tenant"}, None)
    assert error.value.status_code == 403
