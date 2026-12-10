"""DPDP Act & GDPR consent and user privacy schemas."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


class ConsentRequest(BaseModel):
    policy_version: str = Field(default="2026-11-v1", max_length=32)
    essential_processing: bool = Field(
        description="Required to analyze uploaded garment images privately."
    )
    ml_training_opt_in: bool = Field(
        default=False,
        description="Explicit opt-in only. Defaults to false; never required.",
    )
    analytics_opt_in: bool = Field(
        default=False,
        description="Optional anonymized product analytics opt-in.",
    )


class ConsentResponse(BaseModel):
    id: str
    policy_version: str
    essential_processing: bool
    ml_training_opt_in: bool
    analytics_opt_in: bool
    consented_at: datetime


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=16)
    climate_zone: str | None = Field(default=None, max_length=64)
    style_prefs: dict[str, Any] | None = None

    @field_validator("style_prefs")
    @classmethod
    def _validate_style_prefs(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return None
        if len(value) > 32:
            raise ValueError("style_prefs may contain at most 32 keys.")
        for k, v in value.items():
            if not isinstance(k, str) or len(k) > 64:
                raise ValueError("style_prefs keys must be strings of at most 64 characters.")
            if isinstance(v, (str, int, float, bool)) or v is None:
                if isinstance(v, str) and len(v) > 256:
                    raise ValueError("style_prefs string values must be at most 256 characters.")
            elif isinstance(v, list) and len(v) <= 20 and all(
                isinstance(item, (str, int, float, bool)) and (not isinstance(item, str) or len(item) <= 64)
                for item in v
            ):
                continue
            else:
                raise ValueError("style_prefs values must be scalars or flat primitive lists (<= 20 items).")
        if len(json.dumps(value, separators=(",", ":"))) > 8192:
            raise ValueError("style_prefs serialized payload exceeds 8192 bytes.")
        return value


class ProfileResponse(BaseModel):
    display_name: str | None
    region: str
    climate_zone: str | None
    style_prefs: dict[str, Any]
    undertone: str | None = None
    body_shape: str | None = None
    personalization_note: str = (
        "Undertone and body-shape personalization are gated until Phase 4 fairness & calibration validation."
    )


class UserMeResponse(BaseModel):
    user_id: str
    email: str | None
    auth_provider: str
    profile: ProfileResponse
    latest_consent: ConsentResponse | None


class DataExportResponse(BaseModel):
    exported_at: datetime
    user: dict[str, Any]
    profile: dict[str, Any] | None
    consents: list[dict[str, Any]]
    scans: list[dict[str, Any]]
    garments: list[dict[str, Any]]
    outfits: list[dict[str, Any]]
    feedback: list[dict[str, Any]]


class DeleteAccountResponse(BaseModel):
    deleted: bool
    user_id: str
    purged_storage_objects: int
    purged_at: datetime
