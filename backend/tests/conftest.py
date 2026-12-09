"""Shared pytest fixtures for DrapeAI backend tests."""

from __future__ import annotations

import io
from collections.abc import AsyncIterator
from fractions import Fraction
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.api.deps import get_auth_state_store, get_rate_limiter
from app.core.config import Settings, get_settings
from app.db.session import configure_engines, dispose_engines, init_db_schema
from app.main import create_app


def make_jpeg_with_gps_exif(color: tuple[int, int, int] = (32, 54, 108), size: tuple[int, int] = (240, 320)) -> bytes:
    """Create a valid JPEG containing synthetic camera & GPS EXIF metadata."""
    img = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[0x010F] = "TestCameraMake"  # Make
    exif[0x0110] = "TestPhoneModel"  # Model
    exif[0x8825] = {  # GPSInfo IFD
        1: "N",
        2: (Fraction(22, 1), Fraction(34, 1), Fraction(0, 1)),
        3: "E",
        4: (Fraction(88, 1), Fraction(21, 1), Fraction(0, 1)),
    }
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_drapeai.db"
    storage_dir = tmp_path / "storage"
    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        alembic_database_url=f"sqlite:///{db_file.as_posix()}",
        task_execution_mode="local_async",
        storage_backend="local",
        local_storage_dir=str(storage_dir),
        local_signed_url_secret="test-local-signing-secret-32chars!",
        auth_provider="dev",
        allow_dev_auth=True,
        dev_jwt_secret="test-dev-jwt-secret-32characters!!",
        llm_provider="mock",
        ocr_backend="stub",
        embedder_backend="stub",
        rate_limit_scans_per_minute=20,
        rate_limit_reads_per_minute=60,
    )


@pytest.fixture()
async def client(test_settings: Settings) -> AsyncIterator[AsyncClient]:
    get_settings.cache_clear()
    app = create_app(settings_override=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    configure_engines(test_settings)
    await init_db_schema()
    get_rate_limiter(test_settings).reset()
    get_auth_state_store(test_settings).reset()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac

    get_rate_limiter(test_settings).reset()
    get_auth_state_store(test_settings).reset()
    await dispose_engines()
    get_settings.cache_clear()


async def create_user_and_consent(client: AsyncClient, email: str = "asha@drapeai.app") -> dict[str, str]:
    tok_resp = await client.post("/v1/auth/dev-token", json={"email": email, "display_name": "Asha"})
    assert tok_resp.status_code == 200
    data = tok_resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    consent_resp = await client.post(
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
    return {"user_id": data["user_id"], "token": data["access_token"]}
