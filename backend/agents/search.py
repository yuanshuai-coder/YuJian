from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from backend.agents import model, options
from backend.agents.prices import PRICE_FIELDS, amount_text, explicit_price, price_patch, price_text
from backend.repositories import search as repository
from backend.schemas.listings import SearchContext
from backend.schemas.search import SearchRequest


CLARIFICATIONS = {"budget": "你的月租预算大概在哪个范围？例如「1400 左右」，也可以回答「预算不限」。",
                  "district": "你想住在哪个区域？也可以回答「区域不限」。"}
MAX_CLARIFICATIONS = 4
REASON_FIELDS = {"rent_monthly", "district", "layout", "allow_pet", "min_lease_months"}


class SearchState(TypedDict, total=False):
    request: SearchRequest
    filters: dict
    question: dict | None
    rounds: int
    notices: list[str]
    result: dict
    fact: tuple[str, int] | None
    focus: list[str]


FACTS = {"押金": "deposit_amount", "服务费": "service_fee", "其他费用": "other_fee",
         "养宠物": "allow_pet", "养猫": "allow_pet", "养狗": "allow_pet", "起租": "min_lease_months",
         "最短租期": "min_lease_months", "月租": "rent_monthly", "租金": "rent_monthly"}


def fact_question(message):
    if not any(word in message for word in ("多少", "多久", "可不可以", "能不能", "是否", "吗", "？", "?")):
        return None
    if any(word in message for word in ("想找", "帮我找", "推荐", "筛选", "预算", "左右", "要能")):
        return None
    field = next((field for word, field in FACTS.items() if word in message), None)
    index = next((index for index, digits in enumerate(("一1", "二2", "三3"))
                  if any(f"第{digit}套" in message for digit in digits)), 0)
    return (field, index) if field else None


def parse(message, pending, known_filters):
    certain_price = explicit_price(message, pending)
    options = repository.options(cached=True) if model.configured() else {}
    known = SearchContext.model_validate(known_filters).model_dump(mode="json", exclude_unset=True)
    payload = model.complete_json(model.PARSE_PROMPT, {"request": message, "options": options,
                                  "pending_field": pending, "known_filters": known}, timeout_seconds=5)
    if payload is None or not isinstance(payload.get("filters"), dict):
        notice = "我先识别了价格条件，其他文字暂时无法解析。" if certain_price else "本轮文字暂时无法解析，可以重试或在表单里选择条件。"
        return price_patch(certain_price), [notice], bool(certain_price), []

    changes = {}
    unsupported = payload.get("has_unsupported") is True
    for field, value in payload["filters"].items():
        try:
            validated = SearchContext.model_validate({field: value}).model_dump(exclude_unset=True)
        except ValidationError:
            unsupported = True
            continue
        unknown_option = (value is not None and field in options and validated[field] not in options[field]
                          and validated[field] not in message)
        negative_pet = field == "allow_pet" and validated[field] is False
        if unknown_option or negative_pet:
            unsupported = True
            continue
        changes.update(validated)
    if certain_price:
        changes = {field: value for field, value in changes.items() if field not in PRICE_FIELDS} | certain_price
    changes = price_patch(changes)
    try:
        SearchContext.model_validate(changes)
    except ValidationError:
        changes = {field: value for field, value in changes.items() if field not in PRICE_FIELDS}
        unsupported = True
    notices = ["文字中的部分条件无法确认或暂不支持，请核对下方生效条件。"] if unsupported else []
    preferred = payload.get("focus")
    focus = list(dict.fromkeys(key for key in preferred if isinstance(key, str) and key in REASON_FIELDS))[:3] if isinstance(preferred, list) else []
    return changes, notices, True, focus


def merge_conditions(state):
    request = state["request"]
    previous_question = state.get("question")
    previous_filters = state.get("filters", {})
    manual = price_patch(request.filters.model_dump(exclude_unset=True))
    pending = previous_question["field"] if previous_question else None
    option_field = options.requested_field(request.message, pending)
    if option_field:
        return {"filters": previous_filters, "question": previous_question, "rounds": state.get("rounds", 0),
                "notices": [], "focus": state.get("focus", []),
                "result": {"status": "options", "reply": options.reply(option_field, previous_filters, pending)}}
    fact = fact_question(request.message) if not manual and not previous_question else None
    extracted, notices, parsed, focus = parse(request.message, pending, previous_filters) if request.message and not fact else ({}, [], True, [])
    filters = previous_filters | extracted | manual
    try:
        SearchContext.model_validate(filters)
    except ValidationError:
        return {"filters": previous_filters, "question": previous_question, "rounds": state.get("rounds", 0),
                "notices": notices, "focus": state.get("focus", []),
                "result": {"status": "degraded", "reply": "这次变更和现有预算冲突，原条件已保留。请重新填写预算区间。"}}
    rounds = state.get("rounds", 0)
    question = None
    if parsed and not fact and not request.skip_clarification and (request.message or previous_question):
        missing = next((field for field in CLARIFICATIONS if field not in filters and
                        (field != "budget" or not any(key in filters for key in PRICE_FIELDS))), None)
        if missing and rounds < MAX_CLARIFICATIONS:
            rounds += 1
            question = {"field": missing, "text": CLARIFICATIONS[missing], "round": rounds}

    result = None
    if not parsed and previous_question and not manual and not request.skip_clarification:
        question = previous_question
    if question:
        current = price_text(SearchContext.model_validate(filters))
        intro = f"我会按月租 {current} 来找。" if current and question["field"] != "budget" else ""
        result = {"status": "needs_clarification", "reply": intro + question["text"]}
    elif fact and not previous_filters:
        result = {"status": "degraded", "reply": "可以。先告诉我你想看哪个区域，或你选中了哪套推荐，我就能帮你核对公开费用和租期。",
                  "recommendations": [], "candidates": None}
    elif not parsed and not filters and not request.skip_clarification:
        result = {"status": "degraded", "recommendations": [], "candidates": None}
    return {"filters": filters, "question": question, "rounds": rounds, "notices": notices,
            "result": result, "fact": fact, "focus": focus or state.get("focus", [])}


def evidence_for(listing, filters):
    fields = {"rent_monthly": f"月租 ¥{listing['rent_monthly']}。",
              "min_lease_months": f"最短租期 {listing['min_lease_months']} 个月。"}
    if filters.budget_min is not None:
        fields["rent_monthly"] = f"月租 ¥{listing['rent_monthly']}，符合月租 {price_text(filters)} 的要求。"
    elif filters.budget is not None:
        fields["rent_monthly"] = f"月租 ¥{listing['rent_monthly']}，符合 ¥{filters.budget:.2f} 的月租预算。"
    if filters.lease_months is not None:
        fields["min_lease_months"] = f"最短租期 {listing['min_lease_months']} 个月，符合计划租期。"
    if listing["allow_pet"]:
        fields["allow_pet"] = "允许养宠物。"
    if filters.district:
        fields["district"] = f"位于你选择的{listing['district']}。"
    if filters.layout:
        fields["layout"] = f"户型为你选择的{listing['layout']}。"
    return fields


def results_for(filters, candidates, top, focus=()):
    recommendations = []
    for _, house in top:
        evidence = evidence_for(house, filters)
        priority = dict.fromkeys(("rent_monthly", *focus, *evidence))
        fields = [field for field in priority if field in evidence][:3]
        recommendations.append({"listing": house, "reasons": [evidence[field] for field in fields],
                                "evidence": {field: house[field] for field in fields}})
    return {"candidates": candidates, "recommendations": recommendations}


def assistant_reply(filters, candidates, top, fact=None):
    if fact and top:
        field, index = fact
        if index >= len(top):
            return f"当前只有 {len(top)} 套推荐。你可以点击其中一套查看详情，或直接问我其中一套的费用。"
        house = top[index][1]
        facts = {
            "deposit_amount": f"公开押金为 ¥{house['deposit_amount']}。",
            "service_fee": f"公开服务费为 ¥{house['service_fee']}。",
            "other_fee": f"公开其他费用为 ¥{house['other_fee']}。",
            "allow_pet": "房源标注可以养宠物。" if house["allow_pet"] else "房源标注不允许养宠物。",
            "min_lease_months": f"最短租期是 {house['min_lease_months']} 个月。",
            "rent_monthly": f"公开月租是 ¥{house['rent_monthly']}。",
        }
        return f"当前推荐的第 {index + 1} 套是 {house['district']} · {house['layout']}，{facts[field]}"
    price = price_text(filters)
    if filters.budget_target is not None:
        intro = f"我把「{amount_text(filters.budget_target)} 元左右」按 {price} 查找。"
    else:
        intro = f"我按月租 {price} 查找。" if price else "我按你当前的条件查找。"
    if not top:
        return intro + "暂时没有找到都符合的在架房源。你想调整价格，还是换个区域？"
    return intro + f"找到 {candidates['total']} 套符合条件的在架房源，下面推荐 {len(top)} 套。"


def recommend(state):
    request = state["request"]
    filters = SearchContext.model_validate(state["filters"])
    candidates, top = repository.find(filters, request.page, request.page_size)
    notices = state["notices"][:]
    fact = state.get("fact")
    status = "no_match" if not top else "degraded" if notices else "matched"
    return {"notices": notices, "result": {"status": status, "reply": assistant_reply(filters, candidates, top, fact),
                                            **results_for(filters, candidates, top, state.get("focus", []))}}


graph = (StateGraph(SearchState)
         .add_node("merge_conditions", merge_conditions)
         .add_node("recommend", recommend)
         .add_edge(START, "merge_conditions")
         .add_conditional_edges("merge_conditions", lambda state: "done" if state["result"] else "recommend",
                                {"done": END, "recommend": "recommend"})
         .add_edge("recommend", END)
         .compile())
