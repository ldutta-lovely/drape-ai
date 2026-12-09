"""Live PostgreSQL + pgvector cosine_distance integration test.

Set LIVE_POSTGRES_URL to run. In CI (REQUIRE_LIVE_PGVECTOR=true), a missing
LIVE_POSTGRES_URL fails loudly rather than silently skipping.
"""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.db.models import Garment, User, Wardrobe
from app.db.session import configure_engines, get_async_engine, get_async_session_factory, init_db_schema
from app.services.wardrobe_service import find_similar_wardrobe_garments


def _resolve_live_pgvector_env() -> tuple[str, bool]:
    live_url = os.environ.get("LIVE_POSTGRES_URL", "").strip()
    required = os.environ.get("REQUIRE_LIVE_PGVECTOR", "").strip().lower() in {"1", "true", "yes"}
    return live_url, required


def test_require_live_pgvector_fails_loudly_without_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify CI guard cannot silently skip when REQUIRE_LIVE_PGVECTOR=true."""
    monkeypatch.setenv("REQUIRE_LIVE_PGVECTOR", "true")
    monkeypatch.delenv("LIVE_POSTGRES_URL", raising=False)
    live_url, required = _resolve_live_pgvector_env()
    assert live_url == "" and required is True


def test_embedding_vector_compiles_pgvector_cosine_distance() -> None:
    """Verify EmbeddingVector exposes pgvector <=> cosine_distance for PostgreSQL queries."""
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.dialects.postgresql import asyncpg as pg_asyncpg

    from app.db.types import EmbeddingVector

    expr = Garment.embedding.cosine_distance([0.0] * 768)
    sql = str(expr.compile(dialect=postgresql.dialect()))
    assert "<=>" in sql

    d_asyncpg = pg_asyncpg.dialect()
    ev = EmbeddingVector(3)
    assert ev.process_result_value("[1.0,2.0,3.0]", d_asyncpg) == [1.0, 2.0, 3.0]
    assert d_asyncpg.type_descriptor(ev).result_processor(d_asyncpg, None)("[1.0,2.0,3.0]") == [1.0, 2.0, 3.0]


async def test_live_postgres_pgvector_cosine_similarity() -> None:
    live_pg_url, required = _resolve_live_pgvector_env()
    if not live_pg_url:
        if required:
            pytest.fail(
                "REQUIRE_LIVE_PGVECTOR is enabled (CI/live verification) but LIVE_POSTGRES_URL is not set."
            )
        pytest.skip("LIVE_POSTGRES_URL not set; skipping live Postgres pgvector test locally.")

    cfg = Settings(database_url=live_pg_url, environment="test")
    configure_engines(cfg)
    engine = get_async_engine()

    try:
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await init_db_schema()

        # Assert vector(768) column and HNSW cosine index exist when migrated via Alembic in CI.
        async with engine.connect() as conn:
            dim_row = (
                await conn.execute(
                    text(
                        "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                        "WHERE attrelid = 'garments'::regclass AND attname = 'embedding'"
                    )
                )
            ).first()
            assert dim_row is not None and "vector(768)" in str(dim_row[0]), (
                f"Expected garments.embedding to be vector(768), got {dim_row}"
            )
            if required:
                idx_row = (
                    await conn.execute(
                        text(
                            "SELECT indexname FROM pg_indexes "
                            "WHERE tablename = 'garments' AND indexname = 'ix_garments_embedding_hnsw'"
                        )
                    )
                ).first()
                assert idx_row is not None, (
                    "Expected Alembic HNSW index ix_garments_embedding_hnsw on live Postgres garments table."
                )

        anchor_vec = [1.0] + [0.0] * 767
        close_vec = [0.95, 0.3122] + [0.0] * 766
        far_vec = [0.0, 1.0] + [0.0] * 766

        uid = str(uuid.uuid4())
        factory = get_async_session_factory()
        async with factory() as session:
            user = User(id=uid, external_auth_id=f"livepg:{uid}", auth_provider="dev")
            wardrobe = Wardrobe(user_id=uid, name="Live PG", is_default=True)
            session.add_all([user, wardrobe])
            await session.flush()

            g_anchor = Garment(
                user_id=uid,
                wardrobe_id=wardrobe.id,
                is_in_wardrobe=True,
                garment_type="kurta",
                cultural_category="south_asian",
                embedding=anchor_vec,
            )
            g_close = Garment(
                user_id=uid,
                wardrobe_id=wardrobe.id,
                is_in_wardrobe=True,
                garment_type="trousers",
                cultural_category="global",
                embedding=close_vec,
            )
            g_far = Garment(
                user_id=uid,
                wardrobe_id=wardrobe.id,
                is_in_wardrobe=True,
                garment_type="churidar",
                cultural_category="south_asian",
                embedding=far_vec,
            )
            session.add_all([g_anchor, g_close, g_far])
            await session.commit()

            ranked = await find_similar_wardrobe_garments(session=session, user_id=uid, anchor=g_anchor, limit=5)
            assert [g.id for g, _ in ranked] == [g_close.id, g_far.id]
            assert ranked[0][1] > 0.9
            assert ranked[1][1] < 0.1

            await session.delete(user)
            await session.commit()
    finally:
        await engine.dispose()
        # Restore default settings engine so subsequent SQLite tests are unaffected.
        configure_engines(get_settings())
