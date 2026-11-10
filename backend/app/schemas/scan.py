"""Two-stage scan upload, status polling, and SSE event schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.garment import DeepGarmentResult, FastGarmentResult
from app.schemas.outfit import OutfitResponse


class ScanImageUrls(BaseModel):
    primary: str
    macro: str | None = None
    label: str | None = None
    segmentation_mask: str | None = None


class ScanResponse(BaseModel):
    scan_id: str
    garment_id: str | None = None
    status: Literal["pending", "fast_complete", "deep_running", "completed", "failed"]
    idempotent_replay: bool = False
    exif_stripped: bool = True
    image_urls: ScanImageUrls
    context: dict[str, Any] = Field(default_factory=dict)
    timings_ms: dict[str, Any] = Field(default_factory=dict)
    fast_result: FastGarmentResult | None = None
    deep_result: DeepGarmentResult | None = None
    outfits: list[OutfitResponse] = Field(default_factory=list)
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class ScanListResponse(BaseModel):
    items: list[ScanResponse]
    total: int
