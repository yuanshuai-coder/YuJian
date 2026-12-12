import json
from uuid import uuid4

from redis.exceptions import WatchError

from backend.agents import history, inventory, workflow
from backend.agents.search import assistant_reply, graph, results_for
from backend.core.responses import ok, require
from backend.core.security import limited, role
from backend.infrastructure.cache import redis_client
from backend.repositories import search as repository
from backend.schemas.listings import SearchContext


CONTEXT_SECONDS = 86400


def context_key(uid):
    return f"house:search-context:{uid}"


def search_context(user):
    key = context_key(role(user, "tenant"))
    raw = redis_client().get(key)
    saved = json.loads(raw) if raw else None
    if not saved or not saved.get("session_id"):
        return ok(saved)
    if saved.get("workflow"):
        if saved.get("listing_info_id"):
            listing = repository.public_matches([saved["listing_info_id"]])[0]
            if listing:
                return ok(saved | {"listing_info": listing[1]})
            return ok(saved | {"reply": "这套房源已不在架，你可以让我重新查询。"})
        if saved["status"] == "comparison":
            homes = [item[1] for item in repository.public_matches(saved["ranked_ids"]) if item]
            return ok(saved | {"comparison": homes})
        if not saved["has_results"]:
            return ok(saved)
        filters = SearchContext.model_validate(saved["filters"])
        candidates, _ = repository.find(filters, saved["page"], saved["page_size"])
        top = [item for item in repository.public_matches(saved["ranked_ids"], filters) if item]
        return ok(saved | workflow.recommendation_results(filters, candidates, top, saved.get("focus", [])) |
                  {"status": "matched" if top else "no_match", "reply": assistant_reply(filters, candidates, top)})
    if not saved["has_results"]:
        return ok(saved | {"candidates": None, "recommendations": []})
    filters = SearchContext.model_validate(saved["filters"])
    candidates, top = repository.find(filters, saved["page"], saved["page_size"])
    return ok(saved | results_for(filters, candidates, top, saved.get("focus", [])) |
              {"status": "matched" if top else "no_match", "reply": assistant_reply(filters, candidates, top)})


def save_filters(body, user):
    redis_client().set(context_key(role(user, "tenant")), body.model_dump_json(), ex=CONTEXT_SECONDS)
    return ok(body.model_dump(mode="json"))


def clear_context(user):
    redis_client().delete(context_key(role(user, "tenant")))
    return ok()


def options(user):
    role(user, "tenant")
    return ok(repository.options())


def search_history(previous, body, result):
    turns = previous.get("history")
    if turns is None:
        turns = []
        if previous.get("reply"):
            latest = {"reply": previous["reply"]}
            if previous.get("has_results") and previous.get("ranked_ids"):
                filters = SearchContext.model_validate(previous["filters"])
                top = [item for item in repository.public_matches(previous["ranked_ids"], filters) if item]
                latest |= workflow.recommendation_results(filters, None, top, previous.get("focus", []))
            turns = [history.turn(latest)]
    if body.action == "page":
        return turns
    return (turns + [history.turn(result, history.user_text(body, previous))])[-history.MAX_TURNS:]


def search(body, user):
    uid = role(user, "tenant")
    limited(f"house:search-rate:{uid}", 24, 60)
    key = context_key(uid)
    cache = redis_client()
    before = cache.get(key)
    previous = json.loads(before) if before and body.session_id else {}
    if body.session_id:
        require(previous.get("session_id") == str(body.session_id), 404,
                "找房会话已失效，请保留当前条件重新开始")
    initial = {"request": body, "filters": previous.get("filters", {}),
               "question": previous.get("question"), "rounds": previous.get("rounds", 0),
               "focus": previous.get("focus", []), "notices": []}
    if body.action:
        initial |= {"draft": previous.get("draft"), "resume_search": previous.get("resume_search", False),
                    "draft_focus": previous.get("draft_focus", []),
                    "ranked_ids": previous.get("ranked_ids", []), "inventory_reference": previous.get("inventory_reference"),
                    "legacy_count_scope": (inventory.prior_count(previous.get("history", []))
                                           if "inventory_reference" not in previous else None)}
        if initial["question"] and not initial["question"].get("id"):
            field = initial["question"].get("field")
            initial["question"] = (workflow.clarification_question(field, initial["filters"])
                                   if field in workflow.FIELDS else None)
            initial["resume_search"] = initial["question"] is not None
        state = workflow.graph.invoke(initial)
    else:
        state = graph.invoke(initial)
    filters = SearchContext.model_validate(state["filters"]).model_dump(mode="json", exclude_unset=True)
    result = state["result"]
    saved = {"session_id": str(body.session_id or uuid4()), "filters": filters, "question": state["question"],
             "rounds": state["rounds"], "notices": state["notices"], "status": result["status"],
             "has_results": result.get("candidates") is not None, "page": body.page, "page_size": body.page_size,
             "reply": result.get("reply"), "focus": state["focus"]}
    if body.action:
        saved |= {"workflow": True, "draft": state.get("draft"), "resume_search": state.get("resume_search", False),
                  "draft_focus": state.get("draft_focus", []) if state.get("draft") else [],
                  "ranked_ids": state.get("ranked_ids", []), "listing_action": result.get("listing_action"),
                  "inventory_reference": state.get("inventory_reference"),
                  "listing_info_id": (result.get("listing_info") or {}).get("listing_id"),
                  "history": search_history(previous, body, result)}
    try:
        with cache.pipeline() as pipe:
            pipe.watch(key)
            require(pipe.get(key) == before, 409, "找房条件已在另一处更新，请刷新后重试")
            pipe.multi()
            pipe.set(key, json.dumps(saved, ensure_ascii=False), ex=CONTEXT_SECONDS)
            pipe.execute()
    except WatchError:
        require(False, 409, "找房条件已在另一处更新，请刷新后重试")
    return ok(saved | result)
