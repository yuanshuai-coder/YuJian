import re
from decimal import Decimal


PRICE_FIELDS = ("budget_min", "budget", "budget_target")
AMOUNT = r"(?<![\d.])(\d{1,8}(?:\.\d{1,2})?)(?![\d.])"
CURRENCY = r"\s*(?:元|块(?:钱)?)?\s*"
RANGE = re.compile(AMOUNT + CURRENCY + r"(?:至|到|[-–—~～])\s*" + AMOUNT + CURRENCY)
APPROX = re.compile(r"(?:大约|大概|约莫|差不多|约)\s*" + AMOUNT + r"(?:\s*(?:元|块钱?)|\s*(?:的|左右|上下|附近)|\s*$)|" + AMOUNT + CURRENCY + r"(?:左右|上下|附近)")
UPPER = re.compile(r"(?:最多|不超过|上限(?:是|为)?|最高)\s*" + AMOUNT + "|" + AMOUNT + CURRENCY + r"(?:以内|以下|封顶)")
LOWER = re.compile(r"(?:至少|不低于|下限(?:是|为)?)\s*" + AMOUNT + "|" + AMOUNT + CURRENCY + r"(?:以上|起步)")
NO_BUDGET = re.compile(
    r"(?:月租|租金|预算)\s*(?:不限制|不限|不设限)(?!\s*(?:制|[上下]限))|"
    r"(?:不限|不限制|取消)\s*(?:月租|租金|预算)(?!\s*(?:的)?[上下]限)(?:限制)?"
)
NO_UPPER = re.compile(r"(?:无|没有|不设|取消)(?:月租|租金|预算)?(?:的)?上限|上限(?:不限|不限制)")
NO_LOWER = re.compile(r"(?:无|没有|不设|取消)(?:月租|租金|预算)?(?:的)?下限|下限(?:不限|不限制)")
MAX_MONEY = Decimal("99999999.99")


def amount_text(value):
    return f"{value:.0f}" if value == value.to_integral_value() else f"{value:.2f}"


def price_text(filters):
    if filters.budget_min is not None and filters.budget is not None:
        return f"{amount_text(filters.budget_min)}–{amount_text(filters.budget)} 元"
    if filters.budget_min is not None:
        return f"至少 {amount_text(filters.budget_min)} 元"
    if filters.budget is not None:
        return f"不超过 {amount_text(filters.budget)} 元"
    return ""


def price_patch(changes):
    if not any(field in changes for field in PRICE_FIELDS):
        return changes
    patch = {"budget_target": None} | changes
    target = patch.get("budget_target")
    if target is not None:
        patch["budget_min"] = (target * Decimal("0.90")).quantize(Decimal("0.01"))
        patch["budget"] = min(MAX_MONEY, (target * Decimal("1.10")).quantize(Decimal("0.01")))
    return patch


def explicit_price(message, pending):
    if NO_BUDGET.search(message) or pending == "budget" and message.strip() == "不限":
        return {"budget_min": None, "budget": None}
    interval = RANGE.search(message)
    if interval:
        lower, upper = map(Decimal, interval.groups())
        # Avoid treating a lease like “6–12个月” as the monthly price.
        if min(lower, upper) >= 100 or re.search(r"元|块|预算|月租|租金", message):
            return dict(zip(("budget_min", "budget"), sorted((lower, upper))))
    bounds = {}
    for pattern, clear, field in ((UPPER, NO_UPPER, "budget"), (LOWER, NO_LOWER, "budget_min")):
        if clear.search(message):
            bounds[field] = None
            continue
        found = pattern.search(message)
        if found and not re.match(r"\s*(?:个?月|年|平米|平方米)", message[found.end():]):
            bounds[field] = Decimal(next(value for value in found.groups() if value is not None))
    if bounds:
        return bounds
    found = APPROX.search(message)
    if found and not re.match(r"\s*(?:个?月|年|平米|平方米)", message[found.end():]):
        return {"budget_target": Decimal(next(value for value in found.groups() if value is not None))}
    return {}
