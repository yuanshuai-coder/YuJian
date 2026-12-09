from uuid import UUID

from pydantic import Field, model_validator

from backend.schemas.common import Input
from backend.schemas.listings import SearchContext


class SearchRequest(Input):
    message: str = Field(default="", max_length=500)
    filters: SearchContext = Field(default_factory=SearchContext)
    session_id: UUID | None = None
    skip_clarification: bool = False
    page: int = Field(default=1, ge=1, le=10000)
    page_size: int = Field(default=12, ge=1, le=50)

    @model_validator(mode="after")
    def needs_input(self):
        if not (self.message or self.filters.model_fields_set or self.skip_clarification):
            raise ValueError("请输入找房需求或选择筛选条件")
        return self
