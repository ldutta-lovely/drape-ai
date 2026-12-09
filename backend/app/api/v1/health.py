"""Liveness and readiness health check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.schemas.common import HealthResponse, LivenessResponse

router = APIRouter(tags=["health"])


async def _check_redis(redis_url: str) -> str:
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(redis_url, socket_connect_timeout=0.5)
        try:
            await client.ping()
        finally:
            await client.aclose()
        return "ok"
    except Exception:
        return "error"


async def _build_readiness_response(
    session: AsyncSession,
    settings: Settings,
) -> Response:
    db_status = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_status = "not_required"
    if settings.task_execution_mode == "celery":
        redis_status = await _check_redis(settings.redis_url)

    ready = db_status == "ok" and redis_status in {"ok", "not_required"}
    expose_details = settings.environment in {"development", "test"}

    payload = HealthResponse(
        status="ok" if ready else "degraded",
        version=settings.app_version,
        environment=settings.environment,
        database=db_status,
        redis=redis_status,
        storage=settings.storage_backend if expose_details else None,
        llm_provider=settings.llm_provider if expose_details else None,
        task_execution_mode=settings.task_execution_mode if expose_details else None,
    )
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )


@router.get("/health/live", response_model=LivenessResponse)
async def liveness_check(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    """Fast process liveness probe that avoids external dependency calls."""
    return LivenessResponse(status="ok", version=settings.app_version)


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def readiness_check(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Readiness probe returning HTTP 503 when DB or required Redis broker is unreachable."""
    return await _build_readiness_response(session, settings)


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
async def health_check(
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Backward-compatible health endpoint backed by the strict readiness probe."""
    return await _build_readiness_response(session, settings)
