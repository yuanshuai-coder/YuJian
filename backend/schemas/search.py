from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from backend.schemas.common import Input
from backend.schemas.listings import SearchContext


class SearchRequest(Input):
    message: str = Field(default="", max_length=500)
    filters: SearchContext = Field(default_factory=SearchContext)
    session_id: UUID | None = None
    skip_clarification: bool = False
    action: Literal["message", "search", "page", "choose"] | None = None
    question_id: UUID | None = None
    choice: str | None = Field(default=None, max_length=32)
    page: int = Field(default=1, ge=1, le=10000)
    page_size: int = Field(default=12, ge=1, le=50)

    @model_validator(mode="after")
    def needs_input(self):
        if self.action == "choose":
            if not self.session_id or not self.question_id or not self.choice:
                raise ValueError("请选择当前问题的选项")
        elif self.question_id or self.choice:
            raise ValueError("仅可在选择答案时提交问题和选项")
        if not (self.message or self.filters.model_fields_set or self.skip_clarification
                or self.action in {"search", "page", "choose"}):
            raise ValueError("请输入找房需求或选择筛选条件")
        return self
