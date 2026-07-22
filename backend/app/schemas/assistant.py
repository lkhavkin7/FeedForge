from __future__ import annotations

from pydantic import BaseModel, Field


class SummarizeRequest(BaseModel):
    article_id: str


class AskRequest(BaseModel):
    article_id: str
    question: str = Field(max_length=500)


class AssistantResponse(BaseModel):
    answer: str
