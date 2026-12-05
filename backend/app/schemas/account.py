from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import StrictRequest


class UpdatePreferencesRequest(StrictRequest):
    sectors: list[str] | None = Field(default=None, max_length=7)
    delivery_method: str | None = Field(default=None, max_length=20)


class PreferencesResponse(BaseModel):
    sectors: list[str]
    delivery_method: str


class ChangePasswordRequest(StrictRequest):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class ChangeEmailRequest(StrictRequest):
    current_password: str = Field(max_length=256)
    new_email: EmailStr


class AccountProfileResponse(BaseModel):
    email: str
    role: str
    sectors: list[str]
    delivery_method: str
