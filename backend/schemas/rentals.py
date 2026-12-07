from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from backend.schemas.common import Input, Money


class Intent(Input):
    move_in_date: date
    lease_months: int = Field(ge=1, le=120)
    appt_id: int | None = Field(default=None, gt=0)


class Terms(Input):
    clause_text: str = Field(min_length=1, max_length=10000)


class Handover(Input):
    checklist: str = Field(min_length=1, max_length=5000)
    photos: list[str] = Field(default_factory=list, max_length=10)


class Checkout(Input):
    requested_date: date
    reason: str = Field(min_length=1, max_length=500)


class Inspection(Input):
    inspection_note: str = Field(min_length=1, max_length=5000)
    deduction_amount: Money
    deduction_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reason_required(self):
        if self.deduction_amount and not self.deduction_reason:
            raise ValueError("扣款必须填写原因")
        return self


class CheckoutDecision(Input):
    decision: Literal["confirm", "dispute"]
    reason: str | None = Field(default=None, max_length=500)


class Relist(Input):
    action: Literal["keep_offline", "relist"]
