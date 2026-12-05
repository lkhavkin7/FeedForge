from __future__ import annotations

from pydantic import BaseModel, EmailStr

from app.schemas.common import StrictRequest


class RegisterRequest(StrictRequest):
    email: EmailStr
    password: str


class RegisterResponse(BaseModel):
    # Section 7.0 step 4: identical regardless of whether the email already
    # existed — never change this message to be "friendlier" for the
    # duplicate-email case, that's exactly the MUC-3 regression this spec
    # calls out.
    message: str = "If an account can be created with this email, check your inbox."


class LoginRequest(StrictRequest):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    message: str = "Logged in successfully."
