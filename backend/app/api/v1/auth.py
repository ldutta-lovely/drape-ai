"""Authentication endpoints (session inspection & strictly dev-only token helper)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import _get_or_create_user_from_token, get_current_user
from app.core.config import Settings, get_settings
from app.db.models import User
from app.db.session import get_db_session
from app.providers.auth.jwt_verifier import issue_dev_jwt
from app.schemas.auth import AuthenticatedUserResponse, DevTokenRequest, TokenResponse
from app.services.privacy_service import get_latest_consent

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/dev-token", response_model=TokenResponse)
async def create_dev_token(
    payload: DevTokenRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    token = issue_dev_jwt(email=payload.email, display_name=payload.display_name, settings=settings)
    user = await _get_or_create_user_from_token(token, session, settings)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        auth_provider="dev",
    )


@router.get("/me", response_model=AuthenticatedUserResponse)
async def auth_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AuthenticatedUserResponse:
    consent = await get_latest_consent(session, user.id)
    return AuthenticatedUserResponse(
        user_id=user.id,
        email=user.email,
        auth_provider=user.auth_provider,
        has_essential_consent=bool(consent and consent.essential_processing),
        ml_training_opt_in=bool(consent and consent.ml_training_opt_in),
        analytics_opt_in=bool(consent and consent.analytics_opt_in),
    )
