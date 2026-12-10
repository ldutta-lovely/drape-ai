"""Health and pluggable JWT auth tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from starlette.requests import Request
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.deps import authenticate_ws_user, get_auth_state_store, get_client_ip, get_rate_limiter, get_token_for_ws
from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.core.redis_client import AsyncRedisManager
from app.db.session import configure_engines, get_async_session_factory, init_db_schema
from app.main import create_app
from app.providers.auth.jwt_verifier import UnifiedJWTVerifier


async def test_health_endpoint(client: AsyncClient) -> None:
    live = await client.get("/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    resp = await client.get("/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["redis"] == "not_required"
    assert body["llm_provider"] == "mock"


async def test_health_ready_returns_503_and_redacts_in_production(tmp_path: Path) -> None:
    from app.core.config import get_settings
    from app.db.session import get_db_session

    prod_settings = Settings(
        environment="production",
        allow_dev_auth=False,
        auth_provider="supabase",
        supabase_jwt_secret="prod-supabase-secret-at-least-32-chars!!",
        supabase_issuer="https://example.supabase.co/auth/v1",
        supabase_audience="authenticated",
        local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'h_prod.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings_override=prod_settings)
    app.dependency_overrides[get_settings] = lambda: prod_settings
    configure_engines(prod_settings)
    await init_db_schema()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        ok = await ac.get("/v1/health/ready")
        assert ok.status_code == 200
        ok_body = ok.json()
        assert ok_body["status"] == "ok"
        assert ok_body["llm_provider"] is None
        assert ok_body["storage"] is None

        broken_session = AsyncMock()
        broken_session.execute = AsyncMock(side_effect=RuntimeError("db down"))

        async def _broken_db():
            yield broken_session

        app.dependency_overrides[get_db_session] = _broken_db
        degraded = await ac.get("/v1/health")
        assert degraded.status_code == 503
        assert degraded.json()["status"] == "degraded"
        assert degraded.json()["database"] == "error"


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
        auth_provider="supabase",
        supabase_jwt_secret="prod-supabase-secret-at-least-32-chars!!",
        supabase_issuer="https://example.supabase.co/auth/v1",
        supabase_audience="authenticated",
        local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'prod.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings_override=prod_settings)
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: prod_settings
    configure_engines(prod_settings)
    await init_db_schema()
    get_rate_limiter(prod_settings).reset()
    get_auth_state_store(prod_settings).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        resp = await ac.post("/v1/auth/dev-token", json={"email": "x@y.com", "display_name": "X"})
        assert resp.status_code == 403
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert resp.headers.get("Strict-Transport-Security") is not None
        assert resp.headers.get("Cache-Control") == "no-store"

        openapi_resp = await ac.get("/v1/openapi.json")
        assert openapi_resp.status_code == 404


def test_production_settings_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="AUTH_PROVIDER='dev'"):
        Settings(
            environment="production",
            allow_dev_auth=False,
            auth_provider="dev",
            local_signed_url_secret="prod-local-url-signing-secret-32chars!",
            local_storage_dir=str(tmp_path / "storage"),
        )

    with pytest.raises(ValidationError, match="ALLOW_DEV_AUTH"):
        Settings(
            environment="staging",
            allow_dev_auth=True,
            auth_provider="firebase",
            firebase_project_id="drapeai-prod",
            local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        )

    with pytest.raises(ValidationError, match="SUPABASE_AUDIENCE"):
        Settings(
            environment="production",
            allow_dev_auth=False,
            auth_provider="supabase",
            supabase_jwt_secret="prod-supabase-secret-at-least-32-chars!!",
            supabase_issuer="https://example.supabase.co/auth/v1",
            supabase_audience="",
            local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        )

    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            environment="production",
            allow_dev_auth=False,
            auth_provider="firebase",
            firebase_project_id="drapeai-prod",
            cors_origins=["*"],
            local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        )

    with pytest.raises(ValidationError, match="https://"):
        Settings(
            environment="production",
            allow_dev_auth=False,
            auth_provider="supabase",
            supabase_jwks_url="http://example.supabase.co/auth/v1/.well-known/jwks.json",
            supabase_issuer="https://example.supabase.co/auth/v1",
            supabase_audience="authenticated",
            local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        )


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


def test_jwt_verifier_enforces_exp_audience_and_email_verified() -> None:
    secret = "supabase-test-secret-32-characters-long!"
    cfg = Settings(
        auth_provider="supabase",
        supabase_jwt_secret=secret,
        supabase_audience="authenticated",
        environment="test",
    )
    verifier = UnifiedJWTVerifier(cfg)

    no_exp = jwt.encode({"sub": "u1", "aud": "authenticated"}, secret, algorithm="HS256")
    with pytest.raises(DrapeAIError, match="Invalid Supabase token"):
        verifier.verify_token(no_exp)

    wrong_aud = jwt.encode(
        {"sub": "u1", "aud": "wrong-aud", "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp())},
        secret,
        algorithm="HS256",
    )
    with pytest.raises(DrapeAIError, match="Invalid Supabase token"):
        verifier.verify_token(wrong_aud)

    unverified_email = jwt.encode(
        {
            "sub": "u1",
            "aud": "authenticated",
            "email": "a@b.com",
            "email_verified": False,
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    with pytest.raises(DrapeAIError, match="not verified"):
        verifier.verify_token(unverified_email)

    unverified_str = jwt.encode(
        {
            "sub": "u1",
            "aud": "authenticated",
            "email": "a@b.com",
            "email_verified": "false",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )
    with pytest.raises(DrapeAIError, match="not verified"):
        verifier.verify_token(unverified_str)


async def test_logout_revokes_token(client: AsyncClient) -> None:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": "logout@drapeai.app", "display_name": "L"})
    assert tok_resp.status_code == 200
    headers = {"Authorization": f"Bearer {tok_resp.json()['access_token']}"}

    assert (await client.get("/v1/auth/me", headers=headers)).status_code == 200

    logout_resp = await client.post("/v1/auth/logout", headers=headers)
    assert logout_resp.status_code == 200
    assert logout_resp.json()["revoked"] is True

    after_logout = await client.get("/v1/auth/me", headers=headers)
    assert after_logout.status_code == 401


async def test_auth_endpoint_rate_limiting(tmp_path: Path) -> None:
    limited_settings = Settings(
        environment="test",
        auth_provider="dev",
        allow_dev_auth=True,
        rate_limit_auth_per_minute=2,
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'rl.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings_override=limited_settings)
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: limited_settings
    configure_engines(limited_settings)
    await init_db_schema()
    get_rate_limiter(limited_settings).reset()
    get_auth_state_store(limited_settings).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        r1 = await ac.post("/v1/auth/dev-token", json={"email": "rl1@drapeai.app", "display_name": "R1"})
        r2 = await ac.post("/v1/auth/dev-token", json={"email": "rl2@drapeai.app", "display_name": "R2"})
        r3 = await ac.post("/v1/auth/dev-token", json={"email": "rl3@drapeai.app", "display_name": "R3"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429


def test_trusted_proxy_ip_extraction() -> None:
    def _make_req(peer: str, xff: str | None) -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        scope = {"type": "http", "method": "GET", "path": "/", "headers": headers, "client": (peer, 12345)}
        return Request(scope)

    untrusted_cfg = Settings(environment="test", trusted_proxy_ips=[])
    assert get_client_ip(_make_req("10.0.0.5", "203.0.113.99"), untrusted_cfg) == "10.0.0.5"

    trusted_cfg = Settings(environment="test", trusted_proxy_ips=["10.0.0.5", "172.16.0.0/12"])
    assert get_client_ip(_make_req("10.0.0.5", "1.1.1.1, 203.0.113.99, 172.18.0.4"), trusted_cfg) == "203.0.113.99"
    assert get_client_ip(_make_req("172.18.0.4", "203.0.113.99"), trusted_cfg) == "203.0.113.99"
    assert get_client_ip(_make_req("198.51.100.1", "203.0.113.99"), trusted_cfg) == "198.51.100.1"


async def test_ws_ticket_single_use_and_scan_scoped(client: AsyncClient, test_settings: Settings) -> None:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": "ws@drapeai.app", "display_name": "WS"})
    assert tok_resp.status_code == 200
    headers = {"Authorization": f"Bearer {tok_resp.json()['access_token']}"}
    await client.post(
        "/v1/users/me/consent",
        headers=headers,
        json={"policy_version": "2026-11-v1", "essential_processing": True, "ml_training_opt_in": False, "analytics_opt_in": False},
    )

    from tests.conftest import make_jpeg_with_gps_exif

    scan_resp = await client.post(
        "/v1/scans",
        headers=headers,
        files={"primary_image": ("kurta.jpg", make_jpeg_with_gps_exif(), "image/jpeg")},
        data={"occasion": "office", "weather": "humid"},
    )
    assert scan_resp.status_code == 201
    scan_id = scan_resp.json()["scan_id"]

    with pytest.raises(DrapeAIError, match="Query-string JWTs are disabled"):
        await get_token_for_ws(authorization=None, token=tok_resp.json()["access_token"])

    ticket_resp = await client.post("/v1/auth/ws-ticket", headers=headers, json={"scan_id": scan_id})
    assert ticket_resp.status_code == 200
    assert ticket_resp.headers.get("Cache-Control") == "no-store"
    ticket = ticket_resp.json()["ticket"]

    async with get_async_session_factory()() as session:
        # Wrong scan_id leaves ticket unusable or rejects it
        with pytest.raises(DrapeAIError):
            await authenticate_ws_user(
                scan_id="wrong-scan-id",
                ticket=ticket,
                authorization=None,
                session=session,
                settings=test_settings,
            )

        # Issue a valid ticket for the target scan: first consume succeeds, replay fails
        t2_resp = await client.post("/v1/auth/ws-ticket", headers=headers, json={"scan_id": scan_id})
        t2 = t2_resp.json()["ticket"]
        user = await authenticate_ws_user(
            scan_id=scan_id,
            ticket=t2,
            authorization=None,
            session=session,
            settings=test_settings,
        )
        assert user.email == "ws@drapeai.app"

        with pytest.raises(DrapeAIError):
            await authenticate_ws_user(
                scan_id=scan_id,
                ticket=t2,
                authorization=None,
                session=session,
                settings=test_settings,
            )


async def test_cookie_session_csrf_and_logout(client: AsyncClient) -> None:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": "cookie@drapeai.app", "display_name": "Cookie"})
    assert tok_resp.status_code == 200
    token = tok_resp.json()["access_token"]

    # Explicitly clear cookies and establish cookie session via POST /v1/auth/session
    client.cookies.clear()
    sess_resp = await client.post("/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert sess_resp.status_code == 200
    assert sess_resp.json()["authenticated"] is True
    assert "drapeai_session=" in sess_resp.headers.get("set-cookie", "")
    assert "HttpOnly" in sess_resp.headers.get("set-cookie", "")

    # Cookie-authenticated GET works without Bearer header
    me_resp = await client.get("/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "cookie@drapeai.app"

    # State-changing cookie request without X-Requested-With anti-CSRF header is blocked (403)
    csrf_fail = await client.post("/v1/auth/logout")
    assert csrf_fail.status_code == 403

    # With anti-CSRF header, logout revokes the token and clears the session cookie
    logout_resp = await client.post("/v1/auth/logout", headers={"X-Requested-With": "DrapeAI-Web"})
    assert logout_resp.status_code == 200
    assert logout_resp.json()["revoked"] is True

    # Token is now invalid even when presented explicitly as Bearer
    after_bearer = await client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert after_bearer.status_code == 401


async def test_auth_providers_endpoint_hides_secrets(client: AsyncClient, tmp_path: Path) -> None:
    dev_resp = await client.get("/v1/auth/providers")
    assert dev_resp.status_code == 200
    assert dev_resp.json()["auth_provider"] == "dev"
    assert dev_resp.json()["dev_auth_enabled"] is True

    supa_settings = Settings(
        environment="production",
        allow_dev_auth=False,
        auth_provider="supabase",
        supabase_anon_key="public-anon-key",
        supabase_jwt_secret="prod-supabase-secret-at-least-32-chars!!",
        supabase_issuer="https://example.supabase.co/auth/v1",
        supabase_audience="authenticated",
        local_signed_url_secret="prod-local-url-signing-secret-32chars!",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'prov.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
    )
    app = create_app(settings_override=supa_settings)
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: supa_settings
    configure_engines(supa_settings)
    await init_db_schema()
    get_rate_limiter(supa_settings).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        resp = await ac.get("/v1/auth/providers")
        assert resp.status_code == 200
        body = resp.json()
        assert body["auth_provider"] == "supabase"
        assert body["dev_auth_enabled"] is False
        assert body["supabase_url"] == "https://example.supabase.co"
        assert body["supabase_anon_key"] == "public-anon-key"
        assert "jwt_secret" not in str(body)


async def test_redis_manager_recovers_after_cooldown() -> None:
    import asyncio

    mgr = AsyncRedisManager("redis://localhost:6379/0", cooldown_seconds=0.1)
    bad_client = AsyncMock()
    bad_client.ping = AsyncMock(side_effect=ConnectionError("down"))
    good_client = AsyncMock()
    good_client.ping = AsyncMock(return_value=True)

    with patch("redis.asyncio.from_url", side_effect=[bad_client, good_client]) as mock_from_url:
        assert await mgr.get_client() is None
        # During cooldown, reconnect is skipped
        assert await mgr.get_client() is None
        assert mock_from_url.call_count == 1

        await asyncio.sleep(0.15)
        recovered = await mgr.get_client()
        assert recovered is good_client
        assert mock_from_url.call_count == 2


def test_websocket_live_ticket_and_rejects_query_jwt(tmp_path: Path) -> None:
    from app.core.config import get_settings
    from tests.conftest import make_jpeg_with_gps_exif

    cfg = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'ws_live.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
        task_execution_mode="local_async",
        storage_backend="local",
        llm_provider="mock",
        ocr_backend="stub",
        embedder_backend="stub",
    )
    app = create_app(settings_override=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    get_rate_limiter(cfg).reset()
    get_auth_state_store(cfg).reset()

    with TestClient(app) as tc:
        tok_resp = tc.post("/v1/auth/dev-token", json={"email": "livews@drapeai.app", "display_name": "LiveWS"})
        assert tok_resp.status_code == 200
        jwt_tok = tok_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {jwt_tok}"}

        consent_resp = tc.post(
            "/v1/users/me/consent",
            headers=headers,
            json={
                "policy_version": "2026-11-v1",
                "essential_processing": True,
                "ml_training_opt_in": False,
                "analytics_opt_in": False,
            },
        )
        assert consent_resp.status_code == 200

        scan_resp = tc.post(
            "/v1/scans",
            headers=headers,
            files={"primary_image": ("kurta.jpg", make_jpeg_with_gps_exif(), "image/jpeg")},
        )
        assert scan_resp.status_code == 201
        scan_id = scan_resp.json()["scan_id"]

        ticket_resp = tc.post("/v1/auth/ws-ticket", headers=headers, json={"scan_id": scan_id})
        assert ticket_resp.status_code == 200
        ticket = ticket_resp.json()["ticket"]

        # Valid single-use ticket connects and streams scan update JSON
        with tc.websocket_connect(f"/v1/ws/scans/{scan_id}?ticket={ticket}") as ws:
            frame = ws.receive_json()
            assert frame["scan_id"] == scan_id

        # Ticket replay must be rejected with close code 4401
        with pytest.raises(WebSocketDisconnect) as replay_exc:
            with tc.websocket_connect(f"/v1/ws/scans/{scan_id}?ticket={ticket}"):
                pass
        assert replay_exc.value.code == 4401

        # Raw ?token=<JWT> in WebSocket URL must be rejected with close code 4401
        with pytest.raises(WebSocketDisconnect) as query_jwt_exc:
            with tc.websocket_connect(f"/v1/ws/scans/{scan_id}?token={jwt_tok}"):
                pass
        assert query_jwt_exc.value.code == 4401


async def test_auth_state_fail_closed_in_distributed_mode() -> None:
    from app.core.auth_state import AuthStateStore

    store = AuthStateStore("redis://127.0.0.1:6399/0", fail_closed=True)
    with patch.object(store._redis_mgr, "get_client", AsyncMock(return_value=None)):
        with pytest.raises(DrapeAIError, match="unavailable"):
            await store.revoke_token("tok-1", ttl_seconds=60)
        with pytest.raises(DrapeAIError, match="unavailable"):
            await store.is_token_revoked("tok-1")
