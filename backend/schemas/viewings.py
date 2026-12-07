from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from backend.schemas.common import Input


class Times(Input):
    start_time: AwareDatetime
    end_time: AwareDatetime
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def valid_interval(self):
        if self.start_time >= self.end_time or self.start_time <= datetime.now(UTC):
            raise ValueError("请填写未来的有效起止时间")
        return self


class Feedback(Input):
    result: Literal["interested", "not_interested"]
    note: str = Field(default="", max_length=450)
