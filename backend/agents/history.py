from fastapi.encoders import jsonable_encoder


MAX_TURNS = 32


def turn(result, user_text=""):
    blocks = []
    if result.get("reply"):
        blocks.append({"type": "text", "text": result["reply"]})
    if result.get("recommendations"):
        blocks.append({"type": "recommendations", "items": result["recommendations"]})
    if result.get("comparison"):
        blocks.append({"type": "comparison", "items": result["comparison"]})
    if result.get("listing_info"):
        blocks.append({"type": "listing_info", "item": result["listing_info"]})
    if result.get("listing_action"):
        action = result["listing_action"]
        blocks.append({"type": "listing_link", "listing_id": action["id"], "label": "查看房源"})
    return jsonable_encoder({"user_text": user_text, "blocks": blocks})


def user_text(request, previous):
    if request.action == "choose":
        choices = (previous.get("question") or {}).get("choices", [])
        return next((choice["label"] for choice in choices if choice["id"] == request.choice), "")
    if request.action == "search":
        return "按已选条件找房"
    return request.message or "更新找房条件"
