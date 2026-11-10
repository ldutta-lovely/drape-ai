"""DPDP Act & GDPR consent and user privacy schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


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
