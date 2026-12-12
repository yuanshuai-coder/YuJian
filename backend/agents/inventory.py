import re

from pydantic import ValidationError

from backend.agents.prices import explicit_price, price_text
from backend.repositories import search as repository
from backend.schemas.listings import SearchContext


QUANTITY = r"(?:现在|目前)?(?:还|一共)?有(?:多少|几)(?:套)?(?:符合(?:当前)?条件的)?(?:在架)?(?:房源|房子)?(?:可(?:以)?选(?:择)?|能选(?:择)?)?(?:吗|呢|呀|啊)?"
DISTRICT = r"(?P<district>[\u4e00-\u9fff]{2,12}(?:区|市))"
DISTRICT_COUNT = (
    rf"(?:那|那么)?(?:我)?(?:想要|想找|想看|想租|要找)?{DISTRICT}(?:的)?(?:房源|房子)[，,、]?"
    rf"(?:你)?(?:能|可以)?(?:告诉我)?{QUANTITY}",
    rf"{DISTRICT}(?:里|内)?{QUANTITY}",
)
SAVED_COUNT = re.compile(r"(?:按(?P<scope>.+)查询，目前有 (?P<total>\d+) 套符合条件的|目前全站有 (?P<global_total>\d+) 套)在架房源。")


def asks_for_listing(message):
    text = re.sub(r"\s+", "", message).rstrip("？?。！!")
    return bool(re.fullmatch(r"(?:请)?(?:给我|发我|告诉我|我想(?:看|了解)|(?:帮我)?看看|看看)?"
                             r"(?:这|那)(?:一)?(?:条)?(?:套|个)(?:的)?(?:房源)?(?:的)?(?:信息|详情|资料)(?:吧|吗)?", text))


def prior_count(history):
    for turn in reversed(history):
        for block in turn.get("blocks", []):
            if block.get("type") in {"recommendations", "comparison", "listing_info"}:
                return None
            if block.get("type") == "text":
                match = SAVED_COUNT.fullmatch(block.get("text", ""))
                if match:
                    if (match["total"] or match["global_total"]) != "1":
                        return None
                    return match["scope"] or ""
    return None


def recover_filters(scope):
    if not scope:
        return SearchContext()
    available = repository.options(cached=True)
    filters = {}
    for term in scope.split("、"):
        field = next((key for key in ("district", "layout") if term in available.get(key, [])), None)
        if field:
            filters[field] = term
        elif term == "可养宠物":
            filters["allow_pet"] = True
        elif lease := re.fullmatch(r"租期 (\d+) 个月", term):
            filters["lease_months"] = int(lease[1])
        elif term.startswith("月租 ") and (price := explicit_price(term, None)):
            filters.update(price)
        else:
            return None
    try:
        return SearchContext.model_validate(filters)
    except ValidationError:
        return None


def explicit_count(message):
    text = re.sub(r"\s+", "", message).rstrip("？?。！!")
    if re.fullmatch(QUANTITY, text) and any(term in text for term in ("套", "房源", "房子", "可选", "可以选", "能选")):
        return SearchContext()
    for pattern in DISTRICT_COUNT:
        match = re.fullmatch(pattern, text)
        if match:
            district = match["district"]
            if district in repository.options(cached=True).get("district", []):
                return SearchContext(district=district)
    return None


def count_available(filters):
    matches = repository.count_matches(filters)
    total = matches["total"]
    budget = price_text(filters)
    descriptions = [filters.district, filters.layout, f"月租 {budget}" if budget else None,
                    f"租期 {filters.lease_months} 个月" if filters.lease_months else None,
                    "可养宠物" if filters.allow_pet else None]
    scope = "、".join(value for value in descriptions if value)
    reply = (f"按{scope}查询，目前有 {total} 套符合条件的在架房源。" if scope else
             f"目前全站有 {total} 套在架房源。")
    return {"status": "count", "reply": reply, "availability_count": matches | {
            "filters": filters.model_dump(mode="json", exclude_none=True)}}
