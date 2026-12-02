from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import StrictRequest


class SummarizeRequest(StrictRequest):
    article_id: str = Field(max_length=200)


class AskRequest(StrictRequest):
    article_id: str = Field(max_length=200)
    question: str = Field(max_length=500)


class AssistantResponse(BaseModel):
    answer: str
