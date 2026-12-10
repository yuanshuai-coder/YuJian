import re

from backend.repositories import search as repository
from backend.schemas.listings import SearchContext


LABELS = {"district": "区域", "layout": "户型"}
TERMS = {"district": r"(?:区域|地区|地段|片区)", "layout": r"(?:户型|房型)"}
OPTION_QUESTIONS = (
    r"(?:现在|目前)?(?:有(?:哪些|什么){term}(?:可以选(?:择)?|可选|能选)?|"
    r"能选(?:择)?(?:哪些|什么){term}|{term}(?:有)?(?:哪些|什么)(?:选项|可以选(?:择)?|可选))"
    r"(?:呢|呀|啊|吗)?"
)


def requested_field(message, pending=None):
    text = message.strip().rstrip("？?。！!").strip()
    for field, term in TERMS.items():
        if re.fullmatch(OPTION_QUESTIONS.format(term=term), text):
            return field
    if pending in LABELS and re.fullmatch(r"(?:有)?(?:哪些|什么)(?:选项|可以选(?:择)?|可选)(?:呢|呀|啊)?", text):
        return pending
    return None


def availability(field, filters):
    conditions = SearchContext.model_validate(filters)
    has_other_filters = any(value is not None for key, value in conditions.model_dump().items()
                            if key not in {field, "budget_target"})
    if not has_other_filters:
        return repository.options(cached=True).get(field, []), False, False
    matches = repository.matching_options(field, conditions)
    if matches:
        return matches, True, False
    return repository.options(cached=True).get(field, []), False, True


def reply(field, filters, pending):
    if field not in LABELS:
        return "你想了解哪些区域在架，还是有哪些户型可以选？"
    values, matches, no_matching = availability(field, filters)
    label = LABELS[field]
    if not values:
        return f"当前没有在架房源可提供{label}选项。你的找房条件已保留。"
    names = "、".join(values[:20]) + ("等" if len(values) > 20 else "")
    if matches:
        text = f"按你当前的其他条件，有在架房源的{label}包括{names}。"
    elif no_matching:
        text = f"当前条件下没有匹配的房源。全站在架房源的{label}包括{names}。"
    else:
        text = f"当前在架房源的{label}包括{names}。"
    if field == pending:
        return text + f"你可以回复一个{label}，也可以选择不限。"
    return text
