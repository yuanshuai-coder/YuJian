from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from backend.schemas.common import Input


class Text(Input):
    content: str = Field(min_length=1, max_length=3000)


class NotificationRead(Input):
    ids: list[int] = Field(min_length=1, max_length=50)


class Review(Text):
    rating: int = Field(ge=1, le=5)


class Report(Text):
    report_type: str = Field(min_length=1, max_length=32)


class ReportResult(Text):
    status: Literal["resolved", "rejected"]
    offline: bool = False


class Ticket(Text):
    subject: str = Field(min_length=1, max_length=120)


class Announcement(Text):
    title: str = Field(min_length=1, max_length=120)
    starts_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    pin_order: int = Field(default=0, ge=0, le=3)
    publish: bool = True

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.publish and (self.starts_at is None or self.expires_at is None):
            raise ValueError("发布公告时须填写开始和结束时间")
        if self.starts_at is not None and self.expires_at is not None and self.starts_at >= self.expires_at:
            raise ValueError("公告结束时间必须晚于开始时间")
        return self


class ConfigChange(Input):
    value: int
    reason: str = Field(min_length=1, max_length=255)


class AccountStatus(Input):
    enabled: bool
    reason: str = Field(min_length=1, max_length=255)
