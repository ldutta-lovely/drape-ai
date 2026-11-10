"""Verify 768-d garment embeddings and pgvector cosine similarity against a live Postgres container."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

from PIL import Image
from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))


def _solid_image_bytes(color: tuple[int, int, int], size: tuple[int, int] = (224, 224)) -> bytes:
    import io

    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


async def run_live_pgvector_check(database_url: str, use_hf: bool = True) -> int:
    from app.core.config import Settings
    from app.db.models import Garment, User, Wardrobe
    from app.db.session import configure_engines, get_async_engine, get_async_session_factory
    from app.services.wardrobe_service import find_similar_wardrobe_garments
    from drape_ml.embedder import HFGarmentEmbedder
    from drape_ml.stubs import StubGarmentEmbedder

    cfg = Settings(database_url=database_url, environment="test")
    configure_engines(cfg)
    engine = get_async_engine()

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    # Verify HNSW index exists (created by Alembic migrations 0001-0003)
    async with engine.connect() as conn:
        res = await conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'garments' AND indexname = 'ix_garments_embedding_hnsw'")
        )
        idx_row = res.first()
        if idx_row is None:
            raise RuntimeError(
                "ix_garments_embedding_hnsw not found; run 'alembic upgrade head' against Postgres first."
            )

    embedder = HFGarmentEmbedder(fallback_to_stub=True) if use_hf else StubGarmentEmbedder()
    anchor_img = _solid_image_bytes((32, 54, 110))
    similar_img = _solid_image_bytes((36, 58, 114))
    dissimilar_img = _solid_image_bytes((220, 40, 40))

    emb_anchor = embedder.embed(anchor_img)
    emb_similar = embedder.embed(similar_img)
    emb_dissimilar = embedder.embed(dissimilar_img)
    assert len(emb_anchor) == 768

    factory = get_async_session_factory()
    user_id = str(uuid.uuid4())
    async with factory() as session:
        user = User(id=user_id, external_auth_id=f"pgtest:{user_id}", auth_provider="dev")
        wardrobe = Wardrobe(user_id=user_id, name="PG Test Wardrobe", is_default=True)
        session.add_all([user, wardrobe])
        await session.flush()

        g_anchor = Garment(
            user_id=user_id,
            wardrobe_id=wardrobe.id,
            is_in_wardrobe=True,
            garment_type="kurta",
            cultural_category="south_asian",
            colors=[{"name": "Indigo", "hex": "#20366E"}],
            embedding=emb_anchor,
        )
        g_sim = Garment(
            user_id=user_id,
            wardrobe_id=wardrobe.id,
            is_in_wardrobe=True,
            garment_type="trousers",
            cultural_category="global",
            colors=[{"name": "Navy", "hex": "#243A72"}],
            embedding=emb_similar,
        )
        g_diff = Garment(
            user_id=user_id,
            wardrobe_id=wardrobe.id,
            is_in_wardrobe=True,
            garment_type="churidar",
            cultural_category="south_asian",
            colors=[{"name": "Red", "hex": "#DC2828"}],
            embedding=emb_dissimilar,
        )
        session.add_all([g_anchor, g_sim, g_diff])
        await session.commit()

        ranked = await find_similar_wardrobe_garments(session=session, user_id=user_id, anchor=g_anchor, limit=5)
        output = [{"garment_id": g.id, "garment_type": g.garment_type, "similarity": round(sim, 4)} for g, sim in ranked]
        print("Live Postgres pgvector ranked results:", json.dumps(output, indent=2))
        assert len(ranked) == 2
        assert ranked[0][0].id == g_sim.id, "Expected closer indigo garment to rank above red garment"

        # Clean up test user
        await session.delete(user)
        await session.commit()

    await engine.dispose()
    print("LIVE PGVECTOR VERIFICATION PASSED.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--database-url",
        default=os.environ.get("LIVE_POSTGRES_URL", "postgresql+asyncpg://drapeai:drapeai_dev_password@localhost:5432/drapeai"),
    )
    parser.add_argument("--stub-embedder", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run_live_pgvector_check(args.database_url, use_hf=not args.stub_embedder))


if __name__ == "__main__":
    raise SystemExit(main())
