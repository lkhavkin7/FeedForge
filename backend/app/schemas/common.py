from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class MessageResponse(BaseModel):
    message: str


class StrictRequest(BaseModel):
    """Base for every request body: an unknown field is a 422, not silently ignored."""

    model_config = ConfigDict(extra="forbid")
