"""FastAPI dependencies for auth, storage, rate limiting, and DB sessions."""

from __future__ import annotations

import ipaddress
from functools import lru_cache

from fastapi import Depends, Header, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_state import AuthStateStore
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.core.observability import AnalyticsClient
from app.core.rate_limit import SlidingWindowRateLimiter
from app.db.models import Profile, User
from app.db.session import get_db_session
from app.providers.auth.base import AuthClaims
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier
from app.providers.storage.base import StorageBackend
from app.providers.storage.factory import get_storage_backend

bearer_scheme = HTTPBearer(auto_error=False)
SESSION_COOKIE_NAME = "drapeai_session"
CSRF_HEADER_NAME = "X-Requested-With"
CSRF_HEADER_VALUE = "DrapeAI-Web"


def set_session_cookie(
    response: Response,
    token: str,
    settings: Settings,
    max_age: int = 3600,
) -> None:
    """Attach an HttpOnly, SameSite=Lax session cookie scoped to the API."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.environment in {"staging", "production"},
        max_age=max(60, max_age),
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Expire the HttpOnly session cookie."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=settings.environment in {"staging", "production"},
        path="/",
    )


@lru_cache(maxsize=1)
def _cached_rate_limiter(redis_url: str) -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(redis_url=redis_url)


@lru_cache(maxsize=4)
def _cached_auth_state_store(redis_url: str, fail_closed: bool) -> AuthStateStore:
    return AuthStateStore(redis_url=redis_url, fail_closed=fail_closed)


@lru_cache(maxsize=1)
def _cached_analytics(posthog_key: str, posthog_host: str) -> AnalyticsClient:
    return AnalyticsClient(get_settings())


def get_rate_limiter(settings: Settings = Depends(get_settings)) -> SlidingWindowRateLimiter:
    return _cached_rate_limiter(settings.redis_url)


def _should_fail_closed_auth_state(settings: Settings) -> bool:
    return settings.environment in {"staging", "production"} and settings.task_execution_mode == "celery"


def get_auth_state_store(settings: Settings = Depends(get_settings)) -> AuthStateStore:
    return _cached_auth_state_store(settings.redis_url, _should_fail_closed_auth_state(settings))


def _is_trusted_proxy(ip_str: str, trusted_entries: list[str]) -> bool:
    if "*" in trusted_entries or ip_str in trusted_entries:
        return True
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    for entry in trusted_entries:
        if "/" not in entry:
            continue
        try:
            if ip_obj in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve the client IP, honoring X-Forwarded-For only from configured trusted proxies/CIDRs."""
    peer_ip = request.client.host if request.client else "unknown"
    trusted = settings.trusted_proxy_ips
    if not trusted or not _is_trusted_proxy(peer_ip, trusted):
        return peer_ip

    xff = request.headers.get("x-forwarded-for", "")
    if not xff:
        return peer_ip
    hops = [hop.strip() for hop in xff.split(",") if hop.strip()]
    for hop in reversed(hops):
        if not _is_trusted_proxy(hop, trusted):
            return hop
    return hops[0] if hops else peer_ip


def get_analytics(settings: Settings = Depends(get_settings)) -> AnalyticsClient:
    return _cached_analytics(settings.posthog_api_key, settings.posthog_host)


def get_storage(settings: Settings = Depends(get_settings)) -> StorageBackend:
    return get_storage_backend(settings)


async def verify_active_token_claims(
    token: str,
    settings: Settings,
    auth_state: AuthStateStore | None = None,
) -> AuthClaims:
    """Verify JWT signature/claims and ensure neither token nor deleted subject was revoked."""
    claims = UnifiedJWTVerifier(settings).verify_token(token)
    state = auth_state or _cached_auth_state_store(settings.redis_url, _should_fail_closed_auth_state(settings))
    if await state.is_token_revoked(token):
        raise DrapeAIError("UNAUTHORIZED", "Token has been revoked.", status.HTTP_401_UNAUTHORIZED)
    if await state.is_user_revoked(claims.external_auth_id, claims.issued_at):
        raise DrapeAIError("UNAUTHORIZED", "Account session has been revoked.", status.HTTP_401_UNAUTHORIZED)
    return claims


async def _get_or_create_user_from_token(
    token: str,
    session: AsyncSession,
    settings: Settings,
    auth_state: AuthStateStore | None = None,
) -> User:
    claims = await verify_active_token_claims(token, settings, auth_state)
    stmt = select(User).where(User.external_auth_id == claims.external_auth_id)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        user = User(
            external_auth_id=claims.external_auth_id,
            auth_provider=claims.auth_provider,
            email=claims.email,
        )
        session.add(user)
        try:
            await session.flush()
            session.add(Profile(user_id=user.id, display_name=claims.display_name, style_prefs={}, region="IN"))
            await session.commit()
            await session.refresh(user)
        except IntegrityError as exc:
            await session.rollback()
            user = (await session.execute(stmt)).scalar_one_or_none()
            if user is None:
                raise DrapeAIError(
                    "UNAUTHORIZED",
                    "Unable to provision user account.",
                    status.HTTP_401_UNAUTHORIZED,
                ) from exc
    return user


def get_bearer_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is not None and credentials.credentials:
        return credentials.credentials

    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.headers.get(CSRF_HEADER_NAME) != CSRF_HEADER_VALUE:
                raise DrapeAIError(
                    "CSRF_CHECK_FAILED",
                    "Missing anti-CSRF header for cookie-authenticated request.",
                    status.HTTP_403_FORBIDDEN,
                )
        return cookie_token

    raise DrapeAIError("UNAUTHORIZED", "Authorization Bearer token or session cookie required.", status.HTTP_401_UNAUTHORIZED)


async def get_current_user(
    token: str = Depends(get_bearer_token),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
    auth_state: AuthStateStore = Depends(get_auth_state_store),
) -> User:
    return await _get_or_create_user_from_token(token, session, settings, auth_state)


async def authenticate_ws_user(
    *,
    scan_id: str,
    ticket: str | None,
    authorization: str | None,
    session: AsyncSession,
    settings: Settings,
    auth_state: AuthStateStore | None = None,
) -> User:
    """Authenticate a WebSocket scan subscriber via single-use ticket or Authorization header."""
    state = auth_state or _cached_auth_state_store(settings.redis_url, _should_fail_closed_auth_state(settings))
    if ticket:
        user_id = await state.consume_ws_ticket(ticket, scan_id)
        if not user_id:
            raise DrapeAIError("UNAUTHORIZED", "Invalid or expired WebSocket ticket.", status.HTTP_401_UNAUTHORIZED)
        user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None:
            raise DrapeAIError("UNAUTHORIZED", "Account no longer exists.", status.HTTP_401_UNAUTHORIZED)
        return user

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token:
            return await _get_or_create_user_from_token(token, session, settings, state)

    raise DrapeAIError("UNAUTHORIZED", "Valid WebSocket ticket or Bearer header required.", status.HTTP_401_UNAUTHORIZED)


async def get_token_for_ws(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> str:
    """Deprecated bearer extractor kept only for header-based native clients."""
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    if token:
        raise DrapeAIError(
            "UNAUTHORIZED",
            "Query-string JWTs are disabled; pass ?ticket=<ws_ticket> or Authorization header.",
            status.HTTP_401_UNAUTHORIZED,
        )
    raise DrapeAIError("UNAUTHORIZED", "Bearer token required for WebSocket.", status.HTTP_401_UNAUTHORIZED)


async def enforce_auth_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    client_ip = get_client_ip(request, settings)
    await limiter.check(f"rl:auth:{client_ip}", limit=settings.rate_limit_auth_per_minute, window_seconds=60)


async def _enforce_user_rate_limit(
    *,
    scope: str,
    limit: int,
    request: Request,
    user: User,
    limiter: SlidingWindowRateLimiter,
    settings: Settings,
) -> None:
    await limiter.check(f"rl:{scope}:{user.id}", limit=limit, window_seconds=60)


async def enforce_scan_rate_limit(
    request: Request,
    user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    await _enforce_user_rate_limit(
        scope="scans",
        limit=settings.rate_limit_scans_per_minute,
        request=request,
        user=user,
        limiter=limiter,
        settings=settings,
    )


async def enforce_read_rate_limit(
    request: Request,
    user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    await _enforce_user_rate_limit(
        scope="reads",
        limit=settings.rate_limit_reads_per_minute,
        request=request,
        user=user,
        limiter=limiter,
        settings=settings,
    )


async def enforce_write_rate_limit(
    request: Request,
    user: User = Depends(get_current_user),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
    settings: Settings = Depends(get_settings),
) -> None:
    await _enforce_user_rate_limit(
        scope="writes",
        limit=settings.rate_limit_writes_per_minute,
        request=request,
        user=user,
        limiter=limiter,
        settings=settings,
    )
