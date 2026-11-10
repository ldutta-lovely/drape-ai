"""Authentication request & response schemas."""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class DevTokenRequest(BaseModel):
    email: EmailStr = "demo@drapeai.app"
    display_name: str = Field(default="Asha", max_length=120)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    auth_provider: str


class AuthenticatedUserResponse(BaseModel):
    user_id: str
    email: str | None
    auth_provider: str
    has_essential_consent: bool
    ml_training_opt_in: bool
    analytics_opt_in: bool
