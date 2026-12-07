from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class Decision(Input):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def reason_required(self):
        if self.decision == "reject" and not self.reason:
            raise ValueError("驳回必须填写原因")
        return self


class Reason(Input):
    reason: str = Field(min_length=1, max_length=255)
