from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.main import app
from backend.services import messages


def test_chat_endpoints_require_login():
    client = TestClient(app)
    for path in ("/api/me/conversations", "/api/listings/1/conversation", "/api/conversations/1:2:3/messages",
                 "/api/conversations/1:2:3/cover", "/api/conversations/1:2:3/avatar", "/api/listings/1/contact-avatar"):
        assert client.get(path).status_code == 401
    assert client.post("/api/conversations/1:2:3/read?through=8").status_code == 401
    assert client.post("/api/listings/1/listing-card").status_code == 401
    assert client.post("/api/conversations/1:2:3/listing-card").status_code == 401


def test_conversation_bounds_and_read_scope(monkeypatch):
    user = {"user_id": 2, "role_code": "tenant"}
    operations = []

    def one(db, query, **params):
        assert "(m.sender_id=:uid OR m.receiver_id=:uid)" in query
        if params["uid"] != 2:
            return None
        return {"conversation_id": "1:2:3", "listing_id": 1, "sender_id": 3, "receiver_id": 2,
                "district": "沙河口区", "layout": "一室一厅", "listing_status": "listed"}

    def rows(db, query, **params):
        assert "conversation_id=:id" in query and params["before"] == 9 and params["limit"] == 3
        return [{"message_id": id} for id in (8, 7, 6)]

    monkeypatch.setattr(messages, "one", one)
    monkeypatch.setattr(messages, "all_rows", rows)
    monkeypatch.setattr(messages, "run", lambda db, query, **params: operations.append((query, params)))
    data = messages.conversation_messages("1:2:3", user, None, before=9, after=None, size=2)["data"]
    assert data["has_older"] and [row["message_id"] for row in data["items"]] == [7, 8]
    assert data["conversation"]["other_id"] == 3
    messages.read_conversation("1:2:3", user, None, 8)
    query, params = operations[0]
    assert "receiver_id=:uid" in query and "message_id<=:through" in query
    assert params == {"id": "1:2:3", "uid": 2, "through": 8}
    with pytest.raises(HTTPException) as error:
        messages.read_conversation("1:2:3", user | {"user_id": 4}, None, 8)
    assert error.value.status_code == 404 and len(operations) == 1


def test_listing_card_uses_public_snapshot_from_the_server(monkeypatch):
    listing = {"listing_id": 1, "owner_user_id": 3, "approved_revision": 1, "status": "listed",
               "district": "沙河口区", "layout": "一室一厅", "rent_monthly": Decimal("1400"),
               "area_sqm": Decimal("35"), "min_lease_months": 3, "allow_pet": 1,
               "address_detail": "仅业务详情展示"}
    writes = {}

    def message(db, listing_id, renter, owner, sender, kind, content, **related):
        writes.update(content=content, related=related)
        return 8

    monkeypatch.setattr(messages, "listing_row", lambda *_: listing)
    monkeypatch.setattr(messages, "limited", lambda *_: None)
    monkeypatch.setattr(messages, "message", message)
    assert messages.contact(1, None, {"user_id": 2, "role_code": "tenant"}, None)["data"] == {
        "message_id": 8, "conversation_id": "1:2:3",
    }
    assert writes["related"] == {"related_type": "listing_card", "related_id": 1}
    assert listing["address_detail"] not in writes["content"]
    monkeypatch.setattr(messages, "thread_info", lambda *_: {
        "conversation_id": "1:2:3", "listing_id": 1, "district": "沙河口区",
        "layout": "一室一厅", "listing_status": "rented", "other_id": 2,
        "has_cover": True, "other_name": "小寓", "has_avatar": True,
    })
    monkeypatch.setattr(messages, "all_rows", lambda *_, **__: [
        {"message_id": 8, "content": writes["content"], "related_type": "listing_card"},
    ])
    data = messages.conversation_messages("1:2:3", {"user_id": 3, "role_code": "landlord"}, None,
                                          before=None, after=None, size=40)["data"]
    rows = data["items"]
    assert rows[0]["content"] == "分享了房源"
    assert rows[0]["listing_card"]["rent_monthly"] == "1400.00"
    assert rows[0]["listing_card"]["cover"] == "/api/conversations/1:2:3/cover"
    assert data["conversation"]["listing"]["cover"] == rows[0]["listing_card"]["cover"]
    assert data["conversation"]["other_name"] == "小寓"
    assert data["conversation"]["other_avatar"] == "/api/conversations/1:2:3/avatar"


def test_rental_cards_only_offer_relevant_actions(monkeypatch):
    from backend.services import chat_cards

    contract = {"status": "pending", "start_date": "2027-01-01", "end_date": "2027-04-01",
                "rent_monthly": Decimal("1400"), "clause_text": "固定租期",
                "tenant_confirmed_at": "2026-12-11", "landlord_confirmed_at": None}
    monkeypatch.setattr(chat_cards, "one", lambda db, query, **params: None if "tenant_certification" in query else contract)
    items = [{"type": "notice", "related_type": "contract", "related_id": 50}]
    chat_cards.attach(None, items, {}, {"role_code": "tenant", "user_id": 2})
    assert items[0]["business_card"]["actions"] == []
    assert items[0]["business_card"]["needs_identity"]
    chat_cards.attach(None, items, {}, {"role_code": "landlord"})
    assert items[0]["business_card"]["actions"] == [
        {"action": "confirm", "id": 50}, {"action": "reject-contract", "id": 50},
    ]
