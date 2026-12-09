"""Async and sync SQLAlchemy session factories with SQLite FK enforcement."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import contextmanager
from typing import Any, Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base

_async_engine: AsyncEngine | None = None
_async_session_factory: async_sessionmaker[AsyncSession] | None = None
_sync_engine: Any = None
_sync_session_factory: sessionmaker[Session] | None = None


def _enable_sqlite_fks(dbapi_connection: Any, _: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _to_sync_url(async_url: str) -> str:
    if "+asyncpg" in async_url:
        return async_url.replace("+asyncpg", "+psycopg")
    if "+aiosqlite" in async_url:
        return async_url.replace("+aiosqlite", "")
    return async_url


def configure_engines(settings: Settings | None = None) -> None:
    global _async_engine, _async_session_factory, _sync_engine, _sync_session_factory
    cfg = settings or get_settings()

    async_kwargs: dict[str, Any] = {"echo": False, "future": True}
    if cfg.database_url.startswith("sqlite"):
        async_kwargs["connect_args"] = {"check_same_thread": False}

    _async_engine = create_async_engine(cfg.database_url, **async_kwargs)
    if cfg.database_url.startswith("sqlite"):
        event.listen(_async_engine.sync_engine, "connect", _enable_sqlite_fks)

    _async_session_factory = async_sessionmaker(
        bind=_async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    sync_url = _to_sync_url(cfg.database_url)
    sync_kwargs: dict[str, Any] = {"echo": False, "future": True}
    if sync_url.startswith("sqlite"):
        sync_kwargs["connect_args"] = {"check_same_thread": False}
    _sync_engine = create_engine(sync_url, **sync_kwargs)
    if sync_url.startswith("sqlite"):
        event.listen(_sync_engine, "connect", _enable_sqlite_fks)

    _sync_session_factory = sessionmaker(bind=_sync_engine, expire_on_commit=False, autoflush=False)


def get_async_engine() -> AsyncEngine:
    if _async_engine is None:
        configure_engines()
    assert _async_engine is not None
    return _async_engine


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    if _async_session_factory is None:
        configure_engines()
    assert _async_session_factory is not None
    return _async_session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    factory = get_async_session_factory()
    async with factory() as session:
        yield session


@contextmanager
def get_sync_session() -> Iterator[Session]:
    if _sync_session_factory is None:
        configure_engines()
    assert _sync_session_factory is not None
    session = _sync_session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def init_db_schema() -> None:
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def dispose_engines() -> None:
    """Dispose async and sync SQLAlchemy connection pools cleanly on shutdown."""
    global _async_engine, _async_session_factory, _sync_engine, _sync_session_factory
    if _async_engine is not None:
        await _async_engine.dispose()
        _async_engine = None
        _async_session_factory = None
    if _sync_engine is not None:
        _sync_engine.dispose()
        _sync_engine = None
        _sync_session_factory = None
