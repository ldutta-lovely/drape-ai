"""FastAPI dependencies for auth, storage, rate limiting, and DB sessions."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, Header, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.core.observability import AnalyticsClient
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import Profile, User
from app.db.session import get_db_session
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier
from app.providers.storage.base import StorageBackend
from app.providers.storage.factory import get_storage_backend

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def _cached_rate_limiter(redis_url: str) -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(redis_url=redis_url)


@lru_cache(maxsize=1)
def _cached_analytics(posthog_key: str, posthog_host: str) -> AnalyticsClient:
    return AnalyticsClient(get_settings())


def get_rate_limiter(settings: Settings = Depends(get_settings)) -> SlidingWindowRateLimiter:
    return _cached_rate_limiter(settings.redis_url)


def get_analytics(settings: Settings = Depends(get_settings)) -> AnalyticsClient:
    return _cached_analytics(settings.posthog_api_key, settings.posthog_host)


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    return get_storage_backend(settings)


async def _get_or_create_user_from_token(
    token: str,
    session: AsyncSession,
    settings: Settings,
) -> User:
    claims = UnifiedJWTVerifier(settings).verify_token(token)
    stmt = select(User).where(User.external_auth_id == claims.external_auth_id)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        user = User(
            external_auth_id=claims.external_auth_id,
            auth_provider=claims.auth_provider,
            email=claims.email,
        )
        session.add(user)
        await session.flush()
        session.add(Profile(user_id=user.id, display_name=claims.display_name, style_prefs={}, region="IN"))
        await session.commit()
        await session.refresh(user)
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    if credentials is None or not credentials.credentials:
        raise DrapeAIError("UNAUTHORIZED", "Authorization Bearer token required.", status.HTTP_401_UNAUTHORIZED)
    return await _get_or_create_user_from_token(credentials.credentials, session, settings)


async def get_token_for_ws(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> str:
    if token:
        return token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    raise DrapeAIError("UNAUTHORIZED", "Bearer token required for WebSocket.", status.HTTP_401_UNAUTHORIZED)


async def enforce_scan_rate_limit(
    request: Request,
    user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    client_host = request.client.host if request.client else "unknown"
    await limiter.check(f"rl:scans:{user.id}:{client_host}", limit=settings.rate_limit_scans_per_minute, window_seconds=60)


async def enforce_read_rate_limit(
    request: Request,
    user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    client_host = request.client.host if request.client else "unknown"
    await limiter.check(f"rl:reads:{user.id}:{client_host}", limit=settings.rate_limit_reads_per_minute, window_seconds=60)
