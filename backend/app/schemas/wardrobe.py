"""Digital wardrobe, garment listing, and save/remove schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.garment import ColorItem


class WardrobeResponse(BaseModel):
    id: str
    name: str
    is_default: bool
    garment_count: int = 0
    created_at: datetime


class SaveToWardrobeRequest(BaseModel):
    garment_id: str
    wardrobe_id: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class WardrobeGarmentResponse(BaseModel):
    id: str
    wardrobe_id: str | None
    scan_id: str | None
    is_in_wardrobe: bool
    garment_type: str
    cultural_category: str
    colors: list[ColorItem]
    pattern: str
    style: str
    formality: str
    season: str
    primary_fabric: str
    fabric_confidence: float = Field(ge=0.0, le=1.0)
    quality_overall_score: float = Field(ge=0.0, le=5.0)
    quality_confidence: float = Field(ge=0.0, le=1.0)
    care_guidance: dict[str, Any] = Field(default_factory=dict)
    image_urls: dict[str, str | None] = Field(default_factory=dict)
    notes: str | None = None
    is_estimated: bool = True
    created_at: datetime


class WardrobeGarmentListResponse(BaseModel):
    items: list[WardrobeGarmentResponse]
    total: int
