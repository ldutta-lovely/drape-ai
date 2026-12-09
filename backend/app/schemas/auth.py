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


class WsTicketRequest(BaseModel):
    scan_id: str = Field(..., min_length=1, max_length=128)


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in: int


class SessionRequest(BaseModel):
    access_token: str | None = None


class SessionResponse(BaseModel):
    authenticated: bool = True
    user_id: str
    auth_provider: str


class LogoutResponse(BaseModel):
    revoked: bool = True


class AuthProvidersResponse(BaseModel):
    auth_provider: str
    dev_auth_enabled: bool
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    firebase_project_id: str | None = None
    firebase_api_key: str | None = None
