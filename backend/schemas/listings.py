from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from backend.schemas.common import Decision, Input, Money


class Certification(Input):
    real_name: str = Field(min_length=1, max_length=32)
    id_no_mask: str = Field(pattern=r"^[A-Za-z0-9]{1,6}\*{3,16}[A-Za-z0-9]{1,4}$", max_length=32)
    materials: list[str] = Field(min_length=1, max_length=5)


class Listing(Input):
    district: str = Field(min_length=1, max_length=64)
    address_detail: str = Field(min_length=1, max_length=255)
    layout: str = Field(min_length=1, max_length=32)
    area_sqm: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    orientation: str | None = Field(default=None, max_length=16)
    floor_info: str | None = Field(default=None, max_length=32)
    rent_monthly: Money
    deposit_months: int = Field(ge=0, le=3)
    service_fee: Money
    other_fee: Money
    min_lease_months: int = Field(ge=1, le=120)
    allow_pet: bool = False
    available_time_note: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    images: list[str] = Field(min_length=3, max_length=20)


class ListingDecision(Decision):
    revision_no: int = Field(ge=1)


class Visibility(Input):
    status: Literal["listed", "offline"]


class ListingTakedown(Input):
    reason: str = Field(min_length=1, max_length=255)


class SearchContext(Input):
    district: str | None = Field(default=None, max_length=64)
    layout: str | None = Field(default=None, max_length=32)
    budget: Money | None = None
    budget_min: Money | None = None
    budget_target: Money | None = None
    lease_months: int | None = Field(default=None, ge=1, le=120)
    allow_pet: bool | None = None

    @model_validator(mode="after")
    def ordered_budget(self):
        if self.budget_min is not None and self.budget is not None and self.budget_min > self.budget:
            raise ValueError("月租下限不能高于上限")
        return self
