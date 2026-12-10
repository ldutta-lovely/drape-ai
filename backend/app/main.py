"""DrapeAI FastAPI application entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.observability import init_sentry
from app.core.rate_limit import MaxBodySizeMiddleware, RequestContextMiddleware, SecurityHeadersMiddleware
from app.db.session import configure_engines, dispose_engines, init_db_schema


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)
    init_sentry(settings)
    configure_engines(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.database_url.startswith("sqlite"):
            await init_db_schema()
        try:
            yield
        finally:
            await dispose_engines()

    prefix = settings.api_v1_prefix.rstrip("/")
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        openapi_url=f"{prefix}/openapi.json" if settings.environment != "production" else None,
        docs_url=f"{prefix}/docs" if settings.environment != "production" else None,
        redoc_url=f"{prefix}/redoc" if settings.environment != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "Idempotency-Key",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        environment=settings.environment,
        api_prefix=prefix,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=settings.max_request_body_bytes)

    register_exception_handlers(app)
    app.include_router(v1_router, prefix=prefix)
    return app


app = create_app()
