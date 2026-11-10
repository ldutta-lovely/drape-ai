"""Health and pluggable JWT auth tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import configure_engines, init_db_schema
from app.main import create_app
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier


async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["llm_provider"] == "mock"


async def test_auth_requires_bearer_token(client: AsyncClient) -> None:
    resp = await client.get("/v1/auth/me")
    assert resp.status_code == 401


async def test_dev_token_and_me_flow(client: AsyncClient) -> None:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": "devuser@drapeai.app", "display_name": "Meera"})
    assert tok_resp.status_code == 200
    token = tok_resp.json()["access_token"]

    me_resp = await client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    me = me_resp.json()
    assert me["email"] == "devuser@drapeai.app"
    assert me["has_essential_consent"] is False
    assert me["ml_training_opt_in"] is False


async def test_dev_token_disabled_in_production(tmp_path: Path) -> None:
    prod_settings = Settings(
        environment="production",
        allow_dev_auth=False,
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'prod.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings_override=prod_settings)
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: prod_settings
    configure_engines(prod_settings)
    await init_db_schema()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        resp = await ac.post("/v1/auth/dev-token", json={"email": "x@y.com", "display_name": "X"})
        assert resp.status_code == 403


def test_supabase_hs256_jwt_verifier() -> None:
    secret = "supabase-test-secret-32-characters-long!"
    cfg = Settings(auth_provider="supabase", supabase_jwt_secret=secret, environment="test")
    token = jwt.encode(
        {
            "sub": "user-uuid-123",
            "email": "priya@example.com",
            "user_metadata": {"full_name": "Priya Sen"},
            "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    claims = UnifiedJWTVerifier(cfg).verify_token(token)
    assert claims.external_auth_id == "supabase:user-uuid-123"
    assert claims.auth_provider == "supabase"
    assert claims.email == "priya@example.com"
    assert claims.display_name == "Priya Sen"
