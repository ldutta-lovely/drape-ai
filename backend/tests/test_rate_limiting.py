"""Rate limiting and request body size limit middleware tests."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.api.deps import get_rate_limiter
from app.core.config import Settings, get_settings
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
