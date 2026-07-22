from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class UpdatePreferencesRequest(BaseModel):
    sectors: list[str] | None = None
    delivery_method: str | None = None


class PreferencesResponse(BaseModel):
    sectors: list[str]
    delivery_method: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=256)


class ChangeEmailRequest(BaseModel):
    current_password: str
    new_email: EmailStr


class AccountProfileResponse(BaseModel):
    email: str
    role: str
    sectors: list[str]
    delivery_method: str
