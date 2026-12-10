"""Rate limiting and request body size limit middleware tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_auth_state_store, get_rate_limiter
from app.core.config import Settings, get_settings
from app.core.exceptions import DrapeAIError
from app.db.session import configure_engines, init_db_schema
from app.main import create_app
from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


async def test_scan_rate_limit_enforced(tmp_path: Path) -> None:
    cfg = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'rl.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
        task_execution_mode="local_async",
        storage_backend="local",
        llm_provider="mock",
        ocr_backend="stub",
        embedder_backend="stub",
        rate_limit_scans_per_minute=2,
        rate_limit_reads_per_minute=60,
    )
    app = create_app(settings_override=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    configure_engines(cfg)
    await init_db_schema()
    get_rate_limiter(cfg).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        auth = await create_user_and_consent(ac, email="rl@drapeai.app")
        headers = {"Authorization": f"Bearer {auth['token']}"}
        img = make_jpeg_with_gps_exif()

        for _ in range(2):
            r = await ac.post("/v1/scans", headers=headers, files={"primary_image": ("a.jpg", img, "image/jpeg")})
            assert r.status_code == 201

        r3 = await ac.post("/v1/scans", headers=headers, files={"primary_image": ("a.jpg", img, "image/jpeg")})
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"


async def test_max_request_body_size_middleware(tmp_path: Path) -> None:
    cfg = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'size.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
        max_request_body_bytes=200,
    )
    app = create_app(settings_override=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    configure_engines(cfg)
    await init_db_schema()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        r = await ac.post("/v1/auth/dev-token", content=b"x" * 500, headers={"Content-Type": "application/json"})
        assert r.status_code == 413


async def test_write_rate_limit_and_api_csp_headers(tmp_path: Path) -> None:
    cfg = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'writes.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
        rate_limit_writes_per_minute=2,
    )
    app = create_app(settings_override=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    configure_engines(cfg)
    await init_db_schema()
    get_rate_limiter(cfg).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        tok_resp = await ac.post("/v1/auth/dev-token", json={"email": "writes@drapeai.app", "display_name": "W"})
        assert tok_resp.status_code == 200
        assert tok_resp.headers.get("Content-Security-Policy") == "default-src 'none'; frame-ancestors 'none'"
        headers = {"Authorization": f"Bearer {tok_resp.json()['access_token']}"}

        r1 = await ac.patch("/v1/users/me/profile", headers=headers, json={"display_name": "W1"})
        r2 = await ac.patch("/v1/users/me/profile", headers=headers, json={"display_name": "W2"})
        r3 = await ac.patch("/v1/users/me/profile", headers=headers, json={"display_name": "W3"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429

        # CORS preflight exposes strict allow_methods rather than wildcard *
        cors_resp = await ac.options(
            "/v1/users/me/profile",
            headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "PATCH"},
        )
        assert cors_resp.status_code == 200
        allowed = cors_resp.headers.get("Access-Control-Allow-Methods", "")
        assert "*" not in allowed
        assert "PATCH" in allowed


async def test_chunked_body_limit_request_id_sanitization_and_ip_rotation_quota(tmp_path: Path) -> None:
    cfg = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'sec_edges.db').as_posix()}",
        local_storage_dir=str(tmp_path / "storage"),
        max_request_body_bytes=200,
        rate_limit_writes_per_minute=2,
        trusted_proxy_ips=["127.0.0.1", "testclient"],
    )
    app = create_app(settings_override=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    configure_engines(cfg)
    await init_db_schema()
    get_rate_limiter(cfg).reset()
    get_auth_state_store(cfg).reset()

    async def _chunked_payload():
        for _ in range(5):
            yield b"x" * 80

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        # Chunked upload without Content-Length returns clean 413 rather than 500
        chunked_resp = await ac.post(
            "/v1/auth/dev-token",
            content=_chunked_payload(),
            headers={"Content-Type": "application/json"},
        )
        assert chunked_resp.status_code == 413
        assert chunked_resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"

        # Unsafe X-Request-ID is replaced rather than reflected verbatim
        bad_id_resp = await ac.get("/v1/health/live", headers={"X-Request-ID": "bad id; evil=1"})
        assert bad_id_resp.status_code == 200
        assert bad_id_resp.headers["X-Request-ID"].startswith("req_")

        good_id_resp = await ac.get("/v1/health/live", headers={"X-Request-ID": "trace-ok_123"})
        assert good_id_resp.headers["X-Request-ID"] == "trace-ok_123"

        # Rotating X-Forwarded-For does not bypass per-user write rate limit
        tok = (await ac.post("/v1/auth/dev-token", json={"email": "ip@drapeai.app", "display_name": "IP"})).json()[
            "access_token"
        ]
        for idx, fake_ip in enumerate(["198.51.100.1", "198.51.100.2", "198.51.100.3"]):
            r = await ac.patch(
                "/v1/users/me/profile",
                headers={"Authorization": f"Bearer {tok}", "X-Forwarded-For": fake_ip},
                json={"display_name": f"N{idx}"},
            )
            assert r.status_code == (200 if idx < 2 else 429)

        # Oversized/nested style_prefs rejected cleanly on a separate user quota
        tok2 = (await ac.post("/v1/auth/dev-token", json={"email": "prefs@drapeai.app", "display_name": "P"})).json()[
            "access_token"
        ]
        nested = await ac.patch(
            "/v1/users/me/profile",
            headers={"Authorization": f"Bearer {tok2}"},
            json={"style_prefs": {"nested": {"deep": True}}},
        )
        assert nested.status_code == 422

        # Concurrent SSE/WS stream slot cap enforces 429 and cleans up on release
        store = get_auth_state_store(cfg)
        for _ in range(6):
            await store.acquire_stream_slot("u-stream", max_concurrent=6)

        with pytest.raises(DrapeAIError) as exc_info:
            await store.acquire_stream_slot("u-stream", max_concurrent=6)
        assert exc_info.value.status_code == 429
        await store.release_stream_slot("u-stream")
        await store.acquire_stream_slot("u-stream", max_concurrent=6)
