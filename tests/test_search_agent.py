from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agents import model, search
from backend.main import app
from backend.schemas.search import SearchRequest


def test_agent_search_requires_renter_login():
    response = TestClient(app).post("/api/agent/search", json={"message": "找能养猫的房子"})
    assert response.status_code == 401


@pytest.fixture
def candidate(monkeypatch):
    house = {"listing_id": 31, "district": "沙河口区", "layout": "一室一厅", "rent_monthly": "2300.00",
             "min_lease_months": 3, "allow_pet": True}
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(search.repository, "options", lambda **kwargs: {"district": ["沙河口区"], "layout": ["一室一厅"]})
    monkeypatch.setattr(search.repository, "find", lambda filters, page, size: (
        {"items": [house], "total": 1, "page": page, "page_size": size}, [(1, house)],
    ))
    return house


def test_combined_request_and_clarification(candidate, monkeypatch):
    def complete(prompt, data, **kwargs):
        if data["pending_field"] == "district":
            return {"filters": {"district": "沙河口区"}, "focus": ["allow_pet"]}
        return {"filters": {"budget": "2800.00", "lease_months": 6, "allow_pet": True}}

    monkeypatch.setattr(model, "complete_json", complete)
    first = search.graph.invoke({"request": SearchRequest(message="养猫，预算2800，租半年", filters={"budget": "2500"})})
    assert first["result"]["status"] == "needs_clarification"
    assert first["question"]["field"] == "district"
    second = search.graph.invoke({"request": SearchRequest(message="沙河口"), "filters": first["filters"],
                                  "rounds": first["rounds"], "question": first["question"]})
    assert second["result"]["status"] == "matched"
    assert second["filters"]["budget"] == Decimal("2500")
    assert second["result"]["recommendations"][0]["reasons"][:2] == [
        "月租 ¥2300.00，符合 ¥2500.00 的月租预算。", "允许养宠物。",
    ]


def test_only_one_model_call_and_reasons_use_current_public_listing(candidate, monkeypatch):
    new_house = candidate | {"rent_monthly": "2400.00"}
    calls = []

    def find(filters, page, size):
        return {"items": [new_house], "total": 1, "page": page, "page_size": size}, [(2, new_house)]

    def complete(prompt, data, **kwargs):
        calls.append(prompt)
        return {"filters": {"budget": 2500}, "focus": ["subway", "allow_pet"]}

    monkeypatch.setattr(search.repository, "find", find)
    monkeypatch.setattr(model, "complete_json", complete)
    state = search.graph.invoke({"request": SearchRequest(message="要能养猫", filters={"district": "沙河口区"})})
    assert calls == [model.PARSE_PROMPT]
    assert state["focus"] == ["allow_pet"]
    assert state["result"]["recommendations"][0]["evidence"]["rent_monthly"] == "2400.00"


def test_stops_asking_after_four_rounds_or_if_unlimited(candidate, monkeypatch):
    monkeypatch.setattr(model, "complete_json", lambda *args, **kwargs: {"filters": {}})
    previous = {"filters": {}, "rounds": 4, "question": {"field": "budget"}}
    state = search.graph.invoke(previous | {"request": SearchRequest(message="还没决定")})
    assert state["question"] is None
    assert state["result"]["recommendations"]
    state = search.graph.invoke({"request": SearchRequest(message="看看房", filters={"budget": None, "district": None})})
    assert state["question"] is None


def test_explicit_district_without_inventory_does_not_expand_search(candidate, monkeypatch):
    monkeypatch.setattr(model, "complete_json", lambda *args, **kwargs: {"filters": {"district": "西岗区"}})

    def find(filters, page, size):
        assert filters.district == "西岗区"
        return {"items": [], "total": 0, "page": page, "page_size": size}, []

    monkeypatch.setattr(search.repository, "find", find)
    state = search.graph.invoke({"request": SearchRequest(message="只找西岗区", filters={"budget": 2500})})
    assert state["result"]["status"] == "no_match"


def test_unconfigured_text_request_never_runs_unfiltered(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    state = search.graph.invoke({"request": SearchRequest(message="想租个能养猫的房子")})
    assert state["result"]["status"] == "degraded"
    assert state["result"]["candidates"] is None
    assert state["notices"]


@pytest.mark.parametrize(("message", "minimum", "maximum", "target"), [
    ("帮我找1400元左右的房源", "1260.00", "1540.00", "1400"),
    ("月租1300到1600元", "1300", "1600", None),
    ("最多1400元", None, "1400", None),
])
def test_price_intent_corrects_legacy_model_output(candidate, monkeypatch, message, minimum, maximum, target):
    monkeypatch.setattr(model, "complete_json", lambda *args, **kwargs: {"filters": {"budget": "1400"}})
    state = search.graph.invoke({"request": SearchRequest(message=message, filters={"district": "沙河口区"})})
    filters = state["filters"]
    expected = {name: Decimal(value) if value is not None else None for name, value in (
        ("budget_min", minimum), ("budget", maximum), ("budget_target", target),
    )}
    assert {key: filters.get(key) for key in expected} == expected
    assert state["result"]["reply"].startswith("我")


def test_rental_question_answers_with_candidate_facts(candidate, monkeypatch):
    house = candidate | {"deposit_amount": "2300.00", "service_fee": "50.00", "other_fee": "0.00"}
    monkeypatch.setattr(search.repository, "find", lambda filters, page, size: (
        {"items": [house], "total": 1, "page": page, "page_size": size}, [(1, house)],
    ))
    monkeypatch.setattr(model, "complete_json", lambda *args, **kwargs: pytest.fail("Answer should use listing data"))
    state = search.graph.invoke({"request": SearchRequest(message="这套押金是多少？"), "filters": {"district": "沙河口区"}})
    assert "公开押金为 ¥2300.00" in state["result"]["reply"]


def test_deepseek_json_transport_and_timeout(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "example-key")

    def reply(request):
        assert str(request.url) == "https://api.deepseek.com/chat/completions"
        assert request.headers["authorization"] == "Bearer example-key"
        assert b'"type":"json_object"' in request.content
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": '{"filters":{"budget":"2500.00"}}',
        }}]})

    with httpx.Client(base_url="https://api.deepseek.com", transport=httpx.MockTransport(reply)) as client:
        monkeypatch.setattr(model, "client", lambda: client)
        assert model.complete_json(model.PARSE_PROMPT, {"request": "预算2500"}) == {"filters": {"budget": "2500.00"}}

    def timeout(request):
        raise httpx.ReadTimeout("test timeout", request=request)

    with httpx.Client(base_url="https://api.deepseek.com", transport=httpx.MockTransport(timeout)) as client:
        monkeypatch.setattr(model, "client", lambda: client)
        assert model.complete_json(model.PARSE_PROMPT, {}) is None
