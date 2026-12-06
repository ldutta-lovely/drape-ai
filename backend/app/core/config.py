"""Typed application settings loaded strictly from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "DrapeAI"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:8080", "http://127.0.0.1:8080"]
    )

    # Database
    database_url: str = "sqlite+aiosqlite:///./drapeai_local.db"
    alembic_database_url: str = "sqlite:///./drapeai_local.db"

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    task_execution_mode: Literal["celery", "local_async"] = "local_async"

    # Object Storage (Private by default)
    storage_backend: Literal["s3", "local"] = "local"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_public_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "drapeai-private"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    signed_url_ttl_seconds: int = 900
    local_storage_dir: str = ".local_storage"
    local_signed_url_secret: str = "dev-only-local-url-signing-secret-change-in-prod"

    # Authentication
    auth_provider: Literal["dev", "supabase", "firebase"] = "dev"
    allow_dev_auth: bool = True
    dev_jwt_secret: str = "dev-only-jwt-secret-change-in-prod-32chars"
    supabase_jwt_secret: str = ""
    supabase_jwks_url: str = ""
    supabase_issuer: str = ""
    firebase_project_id: str = ""

    # LLM / VLM Layer & OCR
    llm_provider: Literal["mock", "gemini", "claude"] = "mock"
    gemini_api_key: str = ""
    gemini_fast_model: str = "gemini-2.5-flash"
    gemini_deep_model: str = "gemini-2.5-pro"
    anthropic_api_key: str = ""
    claude_fast_model: str = "claude-3-5-haiku-latest"
    claude_deep_model: str = "claude-3-7-sonnet-latest"
    llm_timeout_seconds: float = 20.0
    ocr_backend: Literal["auto", "paddle", "stub"] = "auto"
    ocr_lang: str = "en"
    embedder_backend: Literal["auto", "hf", "stub"] = "auto"
    embedder_model_id: str = "google/siglip-base-patch16-224"
    segmenter_backend: Literal["auto", "hf", "salient", "stub"] = "salient"
    segmenter_model_id: str = "facebook/sam-vit-base"
    fast_pass_backend: Literal["vlm", "onnx", "auto"] = "vlm"
    fast_pass_onnx_path: str = ""
    fast_pass_calibration_path: str = ""
    quality_model_backend: Literal["vlm", "dual_view", "auto"] = "vlm"
    quality_model_path: str = ""
    input_quality_gate_mode: Literal["warn", "reject", "off"] = "warn"
    outfit_ranker_backend: Literal["learned", "stub"] = "learned"
    outfit_ranker_path: str = ""
    multi_garment_detection_enabled: bool = True
    care_symbol_detection_enabled: bool = True
    mask_embeddings: bool = True
    allow_non_commercial_research: bool = False

    # Limits & Rate Limiting
    max_upload_image_bytes: int = 10 * 1024 * 1024
    max_request_body_bytes: int = 25 * 1024 * 1024
    rate_limit_scans_per_minute: int = 20
    rate_limit_reads_per_minute: int = 60

    # Observability
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.1
    posthog_api_key: str = ""
    posthog_host: str = "https://app.posthog.com"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_dev_auth_enabled(self) -> bool:
        return self.allow_dev_auth and self.environment in {"development", "test"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
