import base64
from concurrent.futures import ThreadPoolExecutor
import os
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.core.clock import today
from backend.core.security import hasher
from backend.infrastructure.database import engine, one, run
from backend.main import app


@pytest.mark.skipif(os.getenv("HOUSE_INTEGRATION") != "1", reason="需要隔离的 MySQL、Redis、MinIO")
def test_rental_lifecycle(monkeypatch):
    monkeypatch.setenv("HOUSE_DEMO_VERIFICATION", "1")
    assert os.getenv("MYSQL_DATABASE", "").startswith("house_rental_test")
    client = TestClient(app)
    password = secrets.token_urlsafe(20)

    def call(method, path, body=None, auth=None, code=200, **kwargs):
        response = client.request(method, "/api" + path, json=body, headers=auth, **kwargs)
        assert response.status_code == code, response.text
        return response.json()["data"]

    def account(role):
        phone = "19" + str(secrets.randbelow(10**9)).zfill(9)
        if role in {"operator", "admin"}:
            with engine().begin() as db:
                run(db, "INSERT INTO sys_user(phone,password_hash,role_code) VALUES (:phone,:hash,:role)",
                    phone=phone, hash=hasher.hash(password), role=role)
        else:
            otp = call("POST", "/auth/verification-code", {"phone": phone})["demo_code"]
            call("POST", "/auth/register", dict(phone=phone, password=password, role=role, code=otp))
        token = call("POST", "/auth/login", {"phone": phone, "password": password})["access_token"]
        return {"Authorization": f"Bearer {token}"}

    assert call("GET", "/health") == {"mysql": "up", "redis": "up"}
    renter, other, owner, ops, admin = (account(role) for role in ("tenant", "tenant", "landlord", "operator", "admin"))
    for tenant in (renter, other):
        call("PUT", "/me/tenant-profile", {"budget_max": "3000.00"}, tenant)
    assert call("PUT", "/me/search-context", {"district": "演示区"}, renter)["district"] == "演示区"
    assert call("GET", "/me/search-context", auth=other) is None
    call("GET", "/ops/landlord-certifications", auth=admin, code=403)
    sequence = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/aU8AAAAASUVORK5CYII="

    def image(purpose):
        return call("POST", f"/files/{purpose}", auth=owner,
                    files={"file": ("house.png", base64.b64decode(sequence), "image/png")})["key"]

    certification = call("POST", "/me/landlord-certification", {
        "real_name": "演示房东", "id_no_mask": "99******11", "materials": [image("certification")],
    }, owner)
    call("POST", f"/ops/landlord-certifications/{certification['landlord_id']}/decision", {"decision": "approve"}, ops)
    listing_body = dict(district="演示区", address_detail="虚构 123 号", layout="两室", area_sqm="80.00",
                        rent_monthly="1000.00", service_fee="10.00", deposit_months=1, other_fee="5.00",
                        min_lease_months=2, available_time_note="全天", images=[image("listing") for _ in range(3)])
    listing = call("POST", "/me/listings", listing_body, owner)
    lid = listing["listing_id"]
    call("GET", f"/listings/{lid}", code=404)
    call("POST", f"/ops/listings/{lid}/decision", {"decision": "approve", "revision_no": 1}, ops)
    assert "address_detail" not in call("GET", f"/listings/{lid}")
    listing_body["rent_monthly"] = "1200.00"
    call("PUT", f"/me/listings/{lid}", listing_body, owner)
    assert call("GET", f"/listings/{lid}")["rent_monthly"] == "1000.00"
    call("POST", f"/ops/listings/{lid}/decision", {"decision": "approve", "revision_no": 1}, ops, 409)
    call("POST", f"/ops/listings/{lid}/decision", {"decision": "approve", "revision_no": 2}, ops)
    assert call("GET", f"/listings/{lid}")["rent_monthly"] == "1200.00"

    start = datetime.now(UTC) + timedelta(days=1)
    request_body = {"start_time": start.isoformat(), "end_time": (start + timedelta(hours=1)).isoformat()}
    request1 = call("POST", f"/listings/{lid}/viewing-requests", request_body, renter)["message_id"]
    request2 = call("POST", f"/listings/{lid}/viewing-requests", request_body, other)["message_id"]
    assert call("GET", "/me/appointments", auth=renter)["total"] == 0
    approval = {"decision": "approve"}
    decision_path = f"/viewing-requests/{request1}/decision"
    appointment = call("POST", decision_path, approval, owner)
    assert call("POST", decision_path, approval, owner) == appointment
    call("POST", f"/viewing-requests/{request2}/decision", approval, owner, 409)
    call("POST", f"/appointments/{appointment['appt_id']}/cancel", {"reason": "改约"}, renter)
    assert call("POST", f"/viewing-requests/{request2}/decision", approval, owner)["appt_id"]
    intent = call("POST", f"/listings/{lid}/rental-intents",
                  {"move_in_date": (today() + timedelta(days=2)).isoformat(), "lease_months": 2}, renter)
    assert intent["viewing_warning"]
    cid = call("POST", f"/rental-intents/{intent['intent_id']}/decision", approval, owner)["contract_id"]
    call("GET", f"/contracts/{cid}", auth=other, code=403)
    confirmation = f"/contracts/{cid}/confirmation"
    assert call("POST", confirmation, auth=owner)["bill_id"] is None
    bill_id = call("POST", confirmation, auth=renter)["bill_id"]
    assert call("POST", confirmation, auth=renter)["bill_id"] == bill_id
    bill_data = call("GET", "/me/bills", auth=renter)["items"][0]
    assert bill_data["amount_due"] == "3615.00"
    payment = f"/bills/{bill_id}/mock-payment"
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(call, "POST", payment, auth=renter) for _ in range(2)]
        receipt, repeated = [attempt.result() for attempt in attempts]
    assert receipt["txn_id"] and repeated == receipt
    call("PUT", f"/contracts/{cid}/handover", {"checklist": "钥匙两把"}, owner)
    call("POST", f"/contracts/{cid}/handover/confirmation", auth=owner)
    assert call("POST", f"/contracts/{cid}/handover/confirmation", auth=renter)["status"] == "active"
    call("POST", f"/contracts/{cid}/review", {"rating": 5, "content": "演示评价"}, renter, 409)
    checkout = call("POST", f"/contracts/{cid}/checkout", {
        "requested_date": (today() + timedelta(days=3)).isoformat(), "reason": "测试退租",
    }, renter)["bill_id"]
    refund = f"/bills/{checkout}/mock-refund"
    call("POST", refund, auth=owner, code=409)
    call("POST", f"/bills/{checkout}/checkout-inspection", {
        "inspection_note": "已验收", "deduction_amount": "100.00", "deduction_reason": "清洁费",
    }, owner)
    call("POST", f"/bills/{checkout}/checkout-decision", {"decision": "confirm"}, renter)
    refund_result = call("POST", refund, auth=owner)
    assert refund_result["txn_id"] and call("POST", refund, auth=owner) == refund_result
    assert call("GET", f"/contracts/{cid}", auth=renter)["status"] == "ended"
    call("POST", f"/contracts/{cid}/review", {"rating": 5, "content": "演示评价"}, renter)
    call("POST", f"/contracts/{cid}/review", {"rating": 5, "content": "重复评价"}, renter, 409)
    call("POST", f"/bills/{checkout}/listing-action", {"action": "relist"}, owner)
    again = call("POST", f"/listings/{lid}/rental-intents",
                 {"move_in_date": (today() + timedelta(days=4)).isoformat(), "lease_months": 2}, renter)
    call("POST", f"/rental-intents/{again['intent_id']}/decision",
         {"decision": "reject", "reason": "演示拒绝"}, owner)
    assert call("GET", f"/listings/{lid}")["status"] == "listed"
    ticket = call("POST", "/me/support-tickets", {"subject": "测试工单", "content": "请协助"}, renter)["ticket_id"]
    call("POST", f"/ops/support-tickets/{ticket}/reply", {"content": "已处理"}, ops)
    assert call("GET", "/me/support-tickets", auth=renter)["items"][0]["reply"] == "已处理"
    assert "receipts" not in call("GET", "/admin/system-overview", auth=admin)
    assert len(call("GET", "/ops/business-summary/trend", auth=ops)) == 1
    renter_id = call("GET", "/me/tenant-profile", auth=renter)["user_id"]
    path = f"/admin/accounts/{renter_id}/status"
    call("PUT", path, {"enabled": False, "reason": "测试停用"}, admin)
    call("PUT", path, {"enabled": True, "reason": "测试启用"}, admin)
    call("GET", "/me/tenant-profile", auth=renter, code=401)
    with engine().connect() as db:
        assert one(db, "SELECT COUNT(*) AS n FROM payment_txn WHERE contract_id=:cid", cid=cid)["n"] == 2
