"""Live PostgreSQL + pgvector cosine_distance integration test (runs when LIVE_POSTGRES_URL is set)."""

from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text

from app.core.config import Settings
from app.db.models import Garment, User, Wardrobe
from app.db.session import configure_engines, get_async_engine, get_async_session_factory, init_db_schema
from app.services.wardrobe_service import find_similar_wardrobe_garments

LIVE_PG_URL = os.environ.get("LIVE_POSTGRES_URL", "")


@pytest.mark.skipif(not LIVE_PG_URL, reason="LIVE_POSTGRES_URL not set; skipping live Postgres pgvector test.")
async def test_live_postgres_pgvector_cosine_similarity() -> None:
    cfg = Settings(database_url=LIVE_PG_URL, environment="test")
    configure_engines(cfg)
    engine = get_async_engine()

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    await init_db_schema()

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
    await engine.dispose()
