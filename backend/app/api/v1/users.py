"""User profile, DPDP/GDPR consent, data export, and account purge endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    clear_session_cookie,
    enforce_read_rate_limit,
    enforce_write_rate_limit,
    get_auth_state_store,
    get_bearer_token,
    get_current_user,
    get_storage,
)
from app.core.auth_state import AuthStateStore
from app.core.config import Settings, get_settings
from app.db.models import Profile, User
from app.db.session import get_db_session
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier
from app.providers.storage.base import StorageBackend
from app.schemas.consent import (
    ConsentRequest,
    ConsentResponse,
    DataExportResponse,
    DeleteAccountResponse,
    ProfileResponse,
    ProfileUpdateRequest,
    UserMeResponse,
)
from app.services.privacy_service import (
    delete_user_account,
    export_user_data,
    get_latest_consent,
    record_consent,
)

router = APIRouter(prefix="/users", tags=["users"])


async def _get_or_create_profile(session: AsyncSession, user: User) -> Profile:
    profile = (await session.execute(select(Profile).where(Profile.user_id == user.id))).scalar_one_or_none()
    if profile is None:
        profile = Profile(user_id=user.id, style_prefs={}, region="IN")
        session.add(profile)
        await session.commit()
        await session.refresh(profile)
    return profile


@router.get("/me", response_model=UserMeResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def get_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> UserMeResponse:
    profile = await _get_or_create_profile(session, user)
    consent = await get_latest_consent(session, user.id)
    return UserMeResponse(
        user_id=user.id,
        email=user.email,
        auth_provider=user.auth_provider,
        profile=ProfileResponse(
            display_name=profile.display_name,
            region=profile.region,
            climate_zone=profile.climate_zone,
            style_prefs=profile.style_prefs,
            undertone=profile.undertone,
            body_shape=profile.body_shape,
        ),
        latest_consent=(
            ConsentResponse(
                id=consent.id,
                policy_version=consent.policy_version,
                essential_processing=consent.essential_processing,
                ml_training_opt_in=consent.ml_training_opt_in,
                analytics_opt_in=consent.analytics_opt_in,
                consented_at=consent.consented_at,
            )
            if consent
            else None
        ),
    )


@router.patch("/me/profile", response_model=ProfileResponse, dependencies=[Depends(enforce_write_rate_limit)])
async def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ProfileResponse:
    profile = await _get_or_create_profile(session, user)
    if payload.display_name is not None:
        profile.display_name = payload.display_name
    if payload.region is not None:
        profile.region = payload.region
    if payload.climate_zone is not None:
        profile.climate_zone = payload.climate_zone
    if payload.style_prefs is not None:
        profile.style_prefs = payload.style_prefs
    await session.commit()
    await session.refresh(profile)
    return ProfileResponse(
        display_name=profile.display_name,
        region=profile.region,
        climate_zone=profile.climate_zone,
        style_prefs=profile.style_prefs,
        undertone=profile.undertone,
        body_shape=profile.body_shape,
    )


@router.post("/me/consent", response_model=ConsentResponse, dependencies=[Depends(enforce_write_rate_limit)])
async def save_consent(
    payload: ConsentRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ConsentResponse:
    consent = await record_consent(session, user.id, payload)
    return ConsentResponse(
        id=consent.id,
        policy_version=consent.policy_version,
        essential_processing=consent.essential_processing,
        ml_training_opt_in=consent.ml_training_opt_in,
        analytics_opt_in=consent.analytics_opt_in,
        consented_at=consent.consented_at,
    )


@router.get("/me/export", response_model=DataExportResponse, dependencies=[Depends(enforce_read_rate_limit)])
async def export_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> DataExportResponse:
    return await export_user_data(session, user)


@router.delete("/me", response_model=DeleteAccountResponse, dependencies=[Depends(enforce_write_rate_limit)])
async def delete_me(
    response: Response,
    user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
    session: AsyncSession = Depends(get_db_session),
    storage: StorageBackend = Depends(get_storage),
    settings: Settings = Depends(get_settings),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> DeleteAccountResponse:
    external_auth_id = user.external_auth_id
    claims = UnifiedJWTVerifier(settings).verify_token(token)
    result = await delete_user_account(session, user, storage)
    remaining_ttl = (claims.expires_at - int(time.time())) if claims.expires_at else 86400
    await auth_state.revoke_token(token, ttl_seconds=max(60, remaining_ttl))
    await auth_state.revoke_user(external_auth_id, revoked_at=int(time.time()))
    clear_session_cookie(response, settings)
    return result
