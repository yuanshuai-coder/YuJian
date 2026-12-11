from typing import Literal

from pydantic import AwareDatetime, Field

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
    expires_at: AwareDatetime | None = None
    pin_order: int = Field(default=0, ge=0, le=3)
    publish: bool = True


class ConfigChange(Input):
    value: int
    reason: str = Field(min_length=1, max_length=255)


class AccountStatus(Input):
    enabled: bool
    reason: str = Field(min_length=1, max_length=255)
