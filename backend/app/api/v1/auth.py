"""Authentication endpoints (session inspection, logout, WS tickets, and dev token helper)."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    _get_or_create_user_from_token,
    clear_session_cookie,
    enforce_auth_rate_limit,
    get_auth_state_store,
    get_bearer_token,
    get_current_user,
    set_session_cookie,
)
from app.core.auth_state import AuthStateStore
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.db.models import User
from app.db.session import get_db_session
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier, issue_dev_jwt
from app.schemas.auth import (
    AuthenticatedUserResponse,
    AuthProvidersResponse,
    DevTokenRequest,
    LogoutResponse,
    SessionRequest,
    SessionResponse,
    TokenResponse,
    WsTicketRequest,
    WsTicketResponse,
)
from app.services.privacy_service import get_latest_consent
from app.services.scan_service import get_user_scan_or_404

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get(
    "/providers",
    response_model=AuthProvidersResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def get_auth_providers(
    settings: Settings = Depends(get_settings),
) -> AuthProvidersResponse:
    """Return non-secret client auth configuration so UI clients render the right sign-in flow."""
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    if settings.auth_provider == "supabase":
        derived_url = settings.supabase_url.rstrip("/")
        if not derived_url and settings.supabase_issuer.endswith("/auth/v1"):
            derived_url = settings.supabase_issuer.removesuffix("/auth/v1").rstrip("/")
        supabase_url = derived_url or None
        supabase_anon_key = settings.supabase_anon_key or None

    return AuthProvidersResponse(
        auth_provider=settings.auth_provider,
        dev_auth_enabled=settings.is_dev_auth_enabled,
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key,
        firebase_project_id=(settings.firebase_project_id or None) if settings.auth_provider == "firebase" else None,
        firebase_api_key=(settings.firebase_api_key or None) if settings.auth_provider == "firebase" else None,
    )


@router.post(
    "/dev-token",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def create_dev_token(
    payload: DevTokenRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    token = issue_dev_jwt(email=payload.email, display_name=payload.display_name, settings=settings)
    user = await _get_or_create_user_from_token(token, session, settings)
    set_session_cookie(response, token, settings, max_age=max(1, settings.dev_jwt_ttl_minutes) * 60)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        auth_provider="dev",
    )


@router.post(
    "/session",
    response_model=SessionResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def create_cookie_session(
    response: Response,
    payload: SessionRequest | None = None,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> SessionResponse:
    """Validate a Bearer JWT and establish an HttpOnly browser session cookie."""
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif payload and payload.access_token:
        token = payload.access_token.replace("Bearer ", "").strip()
    if not token:
        raise DrapeAIError("UNAUTHORIZED", "Bearer access token required.", status.HTTP_401_UNAUTHORIZED)

    claims = UnifiedJWTVerifier(settings).verify_token(token)
    user = await _get_or_create_user_from_token(token, session, settings, auth_state)
    remaining_ttl = (claims.expires_at - int(time.time())) if claims.expires_at else 3600
    set_session_cookie(response, token, settings, max_age=max(60, remaining_ttl))
    return SessionResponse(
        authenticated=True,
        user_id=user.id,
        auth_provider=user.auth_provider,
    )


@router.get(
    "/me",
    response_model=AuthenticatedUserResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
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


@router.post(
    "/ws-ticket",
    response_model=WsTicketResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def create_ws_ticket(
    payload: WsTicketRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> WsTicketResponse:
    """Issue a short-lived, single-use WebSocket ticket bound to an owned scan."""
    _ = await get_user_scan_or_404(session, payload.scan_id, user.id)
    ticket = await auth_state.issue_ws_ticket(
        user_id=user.id,
        scan_id=payload.scan_id,
        ttl_seconds=settings.ws_ticket_ttl_seconds,
    )
    return WsTicketResponse(ticket=ticket, expires_in=settings.ws_ticket_ttl_seconds)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
async def logout(
    response: Response,
    _user: User = Depends(get_current_user),
    token: str = Depends(get_bearer_token),
    settings: Settings = Depends(get_settings),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> LogoutResponse:
    """Revoke the current bearer JWT and clear any HttpOnly session cookie."""
    claims = UnifiedJWTVerifier(settings).verify_token(token)
    remaining_ttl = (claims.expires_at - int(time.time())) if claims.expires_at else 86400
    await auth_state.revoke_token(token, ttl_seconds=max(60, remaining_ttl))
    clear_session_cookie(response, settings)
    return LogoutResponse(revoked=True)
