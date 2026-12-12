from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agents import inventory, model, search, workflow
from backend.agents.prices import explicit_price, price_patch
from backend.services.search import search_history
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


def test_review_can_reject_and_retry_once(monkeypatch):
    calls = []

    def complete(prompt, data, **kwargs):
        calls.append(prompt)
        if prompt == workflow.PLAN_PROMPT:
            return {"intent": "chat"} if "review_feedback" not in data else {"intent": "recommend"}
        assert kwargs["model_name"] == "deepseek-v4-pro"
        return {"accepted": False, "feedback": "用户要求找房"} if len(calls) == 2 else {"accepted": True}

    monkeypatch.setattr(model, "complete_json", complete)
    assert workflow.classify("帮我找房", None, {}, {}).intent == "recommend"
    assert calls == [workflow.PLAN_PROMPT, workflow.REVIEW_PROMPT] * 2


def test_failed_review_never_reaches_inventory(monkeypatch):
    monkeypatch.setattr(model, "configured", lambda: False)
    monkeypatch.setattr(model, "complete_json", lambda prompt, *args, **kwargs:
                        {"intent": "recommend"} if prompt == workflow.PLAN_PROMPT else {"accepted": False})
    monkeypatch.setattr(workflow.repository, "find", lambda *args, **kwargs: pytest.fail("意图尚未通过复核"))
    state = workflow.graph.invoke({"request": SearchRequest(action="message", message="帮我找房")})
    assert state["result"]["status"] == "degraded"


def test_budget_draft_and_all_answers_lead_to_ranked_results(candidate, monkeypatch):
    from uuid import uuid4

    houses = [(1, candidate | {"listing_id": id, "area_sqm": Decimal("35.00"), "deposit_amount": "1400.00",
                              "rent_monthly": "1400.00"}) for id in (31, 32)]
    calls = []

    def complete(prompt, data, **kwargs):
        calls.append(prompt)
        if prompt == workflow.PLAN_PROMPT:
            return {"intent": "recommend", "filters": {"budget_target": 1400}}
        if prompt == workflow.REVIEW_PROMPT:
            return {"accepted": True}
        return {"scores": {"31": 55, "32": 90}}

    def find(filters, page, size, *, shortlist):
        assert shortlist == 8
        assert filters.budget_min == Decimal("1260")
        assert filters.budget == Decimal("1540")
        return {"items": [house for _, house in houses], "total": 2, "page": page, "page_size": size}, houses

    monkeypatch.setattr(model, "complete_json", complete)
    monkeypatch.setattr(workflow.repository, "find", find)
    monkeypatch.setattr(workflow.repository, "matching_options",
                        lambda field, filters: {"district": ["沙河口区"], "layout": ["一室一厅"]}[field])
    by_id = {house["listing_id"]: (revision, house) for revision, house in houses}
    monkeypatch.setattr(workflow.repository, "public_matches", lambda ids, filters: [by_id[id] for id in ids])
    session = uuid4()
    initial = {"filters": {}, "request": SearchRequest(action="message", message="帮我找1400元左右的房")}
    state = workflow.graph.invoke(initial)
    assert state["filters"] == {}
    assert state["draft"]["budget"] == "1540.00"
    assert state["result"]["status"] == "needs_confirmation"
    for field, choice in (("confirm", "confirm_search"), ("district", "any"), ("layout", "any"),
                          ("lease_months", "6"), ("allow_pet", "pet")):
        assert state["question"]["field"] == field
        request = SearchRequest(action="choose", session_id=session, question_id=state["question"]["id"], choice=choice)
        state = workflow.graph.invoke({key: value for key, value in (state | {"request": request}).items()
                                       if key != "result"})
    assert state["result"]["status"] == "matched"
    assert state["ranked_ids"] == [32, 31]
    assert state["filters"]["lease_months"] == 6
    assert state["filters"]["allow_pet"] is True
    assert calls == [workflow.PLAN_PROMPT, workflow.REVIEW_PROMPT, workflow.RANK_PROMPT]


@pytest.mark.parametrize("legacy", [False, True])
def test_asking_for_district_choices_preserves_pending_turn(monkeypatch, legacy):
    filters = {"budget_min": "1260.00", "budget": "1540.00", "budget_target": "1400"}
    pending = {"field": "district", "id": "current-question", "text": "你想住在哪个区域？"}

    def matching(field, conditions):
        assert field == "district"
        assert conditions.budget == Decimal("1540")
        assert conditions.budget_min == Decimal("1260")
        return ["沙河口区", "甘井子区"]

    monkeypatch.setattr(search.repository, "matching_options", matching)
    monkeypatch.setattr(search.repository, "options", lambda **_: {"district": ["沙河口区", "西岗区", "甘井子区"]})
    monkeypatch.setattr(search.repository, "find", lambda *args, **kwargs: pytest.fail("咨询选项不能触发推荐"))
    monkeypatch.setattr(model, "configured", lambda: True)
    def complete(prompt, *args, **kwargs):
        if prompt == workflow.PLAN_PROMPT:
            return {"intent": "update", "filters": {"district": "西岗区"}}
        if prompt == workflow.REVIEW_PROMPT:
            return {"accepted": True}
        return {"filters": {}}

    monkeypatch.setattr(model, "complete_json", complete)
    request = SearchRequest(action=None if legacy else "message", message="有什么区域可以选择")
    state = (search.graph if legacy else workflow.graph).invoke(
        {"request": request, "filters": filters, "question": pending, "rounds": 1, "resume_search": True})
    assert "沙河口区" in state["result"]["reply"]
    assert "甘井子区" in state["result"]["reply"]
    assert "西岗区" not in state["result"]["reply"]
    assert state["filters"] == filters
    assert state["question"] == pending
    assert state["rounds"] == 1


def test_option_lookup_for_another_field_keeps_draft_and_question(monkeypatch):
    filters = {"budget": "1500.00"}
    draft = {"budget": "2000.00"}
    question = {"field": "confirm", "id": "confirm-draft", "text": "请确认月租上限 2000 元。"}

    def complete(prompt, data, **kwargs):
        assert data["known_filters"] == filters
        assert data["draft"] == draft
        assert data["pending_question"] == question["text"]
        if prompt == workflow.PLAN_PROMPT:
            return {"intent": "options", "option_field": "layout"}
        assert prompt == workflow.REVIEW_PROMPT
        return {"accepted": True}

    def matching(field, conditions):
        assert field == "layout"
        assert conditions.budget == Decimal("1500")
        return []

    monkeypatch.setattr(model, "configured", lambda: True)
    monkeypatch.setattr(model, "complete_json", complete)
    monkeypatch.setattr(search.repository, "options", lambda **_: {"layout": ["一室一厅"]})
    monkeypatch.setattr(search.repository, "matching_options", matching)
    state = workflow.graph.invoke({
        "request": SearchRequest(action="message", message="先等等，能给我看看目前供应的房型吗"),
        "filters": filters, "draft": draft, "question": question, "resume_search": True,
    })
    assert "当前条件下没有匹配" in state["result"]["reply"]
    assert "全站在架房源的户型包括一室一厅" in state["result"]["reply"]
    assert (state["filters"], state["draft"], state["question"], state["resume_search"]) == (
        filters, draft, question, True)


def test_explicit_district_count_uses_current_filters_without_changing_draft(monkeypatch):
    active = {"budget_min": "1200.00", "budget": "1500.00"}
    draft = {"budget": "2000.00"}
    pending = {"field": "confirm", "id": "pending", "text": "请确认"}
    monkeypatch.setattr(workflow.repository, "options", lambda **_: {"district": ["中山区", "西岗区"]})
    monkeypatch.setattr(model, "complete_json", lambda *a, **kw: pytest.fail("明确的库存计数无需模型猜测"))
    monkeypatch.setattr(workflow.repository, "find", lambda *a, **kw: pytest.fail("计数不进入推荐"))

    def count(conditions):
        assert conditions.district == "中山区"
        assert conditions.budget_min == Decimal("1200") and conditions.budget == Decimal("1500")
        return {"total": 4, "listing_id": None}

    monkeypatch.setattr(workflow.repository, "count_matches", count)
    state = workflow.graph.invoke({"request": SearchRequest(action="message", message="那我想要中山区的房子，你能告诉我有多少可以选择吗"),
                                   "filters": active, "draft": draft, "question": pending, "resume_search": True})
    assert state["result"]["status"] == "count"
    assert state["result"]["availability_count"]["total"] == 4
    assert "中山区" in state["result"]["reply"] and "1200–1500" in state["result"]["reply"]
    assert (state["filters"], state["draft"], state["question"], state["resume_search"]) == (active, draft, pending, True)


def test_complex_count_uses_both_model_checks_and_can_return_zero(monkeypatch):
    calls = []
    monkeypatch.setattr(model, "configured", lambda: False)

    def complete(prompt, data, **kwargs):
        calls.append(prompt)
        return {"intent": "count", "filters": {"district": "中山区", "allow_pet": True}} if prompt == workflow.PLAN_PROMPT else {"accepted": True}

    def count(conditions):
        assert conditions.district == "中山区" and conditions.allow_pet is True
        return {"total": 0, "listing_id": None}

    monkeypatch.setattr(model, "complete_json", complete)
    monkeypatch.setattr(workflow.repository, "count_matches", count)
    state = workflow.graph.invoke({"request": SearchRequest(action="message", message="我带猫去中山区住，能查一下还有几套可以租吗？")})
    assert state["result"]["availability_count"]["total"] == 0
    assert "可养宠物" in state["result"]["reply"]
    assert calls == [workflow.PLAN_PROMPT, workflow.REVIEW_PROMPT]


@pytest.mark.parametrize("message", ["给我这一套的信息", "给我这一条套的房源信息"])
def test_unique_count_followup_uses_exact_public_listing_and_handles_takedown(monkeypatch, message):
    filters = {"district": "开发区", "layout": "1室1厅", "allow_pet": True}
    monkeypatch.setattr(model, "configured", lambda: False)
    monkeypatch.setattr(model, "complete_json", lambda prompt, *a, **kw:
                        {"intent": "count", "filters": filters} if prompt == workflow.PLAN_PROMPT else {"accepted": True})
    monkeypatch.setattr(workflow.repository, "count_matches", lambda _: {"total": 1, "listing_id": 32})
    counted = workflow.graph.invoke({"request": SearchRequest(action="message", message="请问有多少套开发区一室一厅能养宠物的房子")})
    assert counted["inventory_reference"]["listing_id"] == 32
    monkeypatch.setattr(model, "complete_json", lambda *a, **kw: pytest.fail("明确指代无需再次分类"))
    home = {"listing_id": 32, "district": "开发区", "layout": "1室1厅", "deposit_amount": "1500.00", "service_fee": "0.00"}
    visible = [True]

    def matches(ids, conditions):
        assert ids == [32] and conditions.model_dump(exclude_none=True) == filters
        return [(1, home) if visible[0] else None]

    monkeypatch.setattr(workflow.repository, "public_matches", matches)
    followup = {"request": SearchRequest(action="message", message=message), "inventory_reference": counted["inventory_reference"],
                "ranked_ids": [111], "filters": {"budget": "2100"}}
    answer = workflow.graph.invoke(followup)
    assert answer["result"]["listing_info"] == home
    assert answer["filters"] == followup["filters"]
    visible[0] = False
    removed = workflow.graph.invoke(followup)
    assert "已下架或条件有变化" in removed["result"]["reply"]
    assert "listing_info" not in removed["result"]


def test_legacy_count_can_recover_scope_after_unrecognized_followups(monkeypatch):
    history = [{"blocks": [{"type": "text", "text": "按开发区、1室1厅、可养宠物查询，目前有 1 套符合条件的在架房源。"}]},
               {"blocks": [{"type": "text", "text": "这次没能确认你的意思。"}]}]
    scope = inventory.prior_count(history)
    monkeypatch.setattr(workflow.repository, "options", lambda **_: {"district": ["开发区"], "layout": ["1室1厅"]})
    assert inventory.recover_filters(scope).model_dump(exclude_none=True) == {
        "district": "开发区", "layout": "1室1厅", "allow_pet": True,
    }


@pytest.mark.parametrize(("message", "expected"), [
    ("1500以下", {"budget": Decimal("1500"), "budget_target": None}),
    ("1200以上，1500以下", {"budget_min": Decimal("1200"), "budget": Decimal("1500"), "budget_target": None}),
    ("取消预算上限", {"budget": None, "budget_target": None}),
    ("预算不限", {"budget_min": None, "budget": None, "budget_target": None}),
])
def test_budget_updates_distinguish_single_bounds_from_reset(message, expected):
    assert price_patch(explicit_price(message, None)) == expected


def test_add_upper_bound_preserves_lower_bound_in_pending_draft(monkeypatch):
    monkeypatch.setattr(model, "configured", lambda: False)
    monkeypatch.setattr(model, "complete_json", lambda prompt, *_args, **_kwargs:
                        {"intent": "update", "filters": {"budget": 1500}} if prompt == workflow.PLAN_PROMPT
                        else {"accepted": True})
    state = workflow.graph.invoke({
        "request": SearchRequest(action="message", message="1500以下"),
        "filters": {"district": "沙河口区"},
        "draft": {"district": "沙河口区", "budget_min": "1200"},
        "question": {"field": "confirm"},
    })
    assert state["filters"] == {"district": "沙河口区"}
    assert state["draft"]["budget_min"] == "1200"
    assert state["draft"]["budget"] == "1500"
    assert "1200–1500" in state["result"]["reply"]


def test_crossed_budget_bounds_preserve_the_current_condition(monkeypatch):
    monkeypatch.setattr(model, "configured", lambda: False)
    monkeypatch.setattr(model, "complete_json", lambda prompt, *_args, **_kwargs:
                        {"intent": "update", "filters": {"budget": 1000}} if prompt == workflow.PLAN_PROMPT
                        else {"accepted": True})
    state = workflow.graph.invoke({
        "request": SearchRequest(action="message", message="1000以下"),
        "filters": {"budget_min": "1200", "budget": "1500"},
    })
    assert state["filters"] == {"budget_min": "1200", "budget": "1500"}
    assert state.get("draft") is None
    assert "冲突" in state["result"]["reply"]


def test_history_keeps_recommendation_snapshot_after_follow_up():
    house = {"listing_id": 41, "rent_monthly": "1400.00", "area_sqm": Decimal("35.20")}
    cards = [{"listing": house, "reasons": ["月租符合预算。"], "evidence": {"rent_monthly": "1400.00"}}]
    first = search_history({}, SearchRequest(action="search"),
                           {"reply": "推荐一套。", "recommendations": cards})
    second = search_history({"history": first}, SearchRequest(action="message", message="押金是多少？"),
                            {"reply": "公开押金为 ¥1400.00。"})
    assert second[0]["blocks"][1] == {"type": "recommendations", "items": [
        cards[0] | {"listing": house | {"area_sqm": 35.2}},
    ]}
    assert search_history({"history": second}, SearchRequest(action="page"), {}) == second
