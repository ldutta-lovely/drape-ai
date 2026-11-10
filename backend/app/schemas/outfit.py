"""Outfit recommendation, 5-axis explanation, and feedback schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class OutfitItemSuggestion(BaseModel):
    role: str
    garment_type: str
    color: str
    fabric: str
    source: Literal["catalog", "wardrobe"] = "catalog"
    garment_id: str | None = None
    notes: str = ""


class OutfitExplanation(BaseModel):
    color: str
    texture_contrast: str
    silhouette_proportion: str
    formality: str
    season: str
    overall_summary: str


class OutfitResponse(BaseModel):
    id: str
    title: str
    score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    items: list[OutfitItemSuggestion]
    explanation: OutfitExplanation
    context: dict[str, str] = Field(default_factory=dict)


class OutfitFeedbackRequest(BaseModel):
    action: Literal["like", "dislike", "save", "wear"]
    notes: str | None = Field(default=None, max_length=500)


class OutfitFeedbackResponse(BaseModel):
    id: str
    outfit_id: str
    action: str
    notes: str | None
    created_at: datetime


class WardrobeOutfitsRequest(BaseModel):
    anchor_garment_id: str | None = None
    occasion: str | None = Field(default=None, max_length=64)
    season: str | None = Field(default=None, max_length=64)
    weather: str | None = Field(default=None, max_length=120)
    limit: int = Field(default=5, ge=1, le=12)


class BuildOutfitRequest(BaseModel):
    garment_ids: list[str] = Field(min_length=2, max_length=6)
    title: str | None = Field(default=None, max_length=160)
    occasion: str | None = Field(default=None, max_length=64)
    season: str | None = Field(default=None, max_length=64)
    weather: str | None = Field(default=None, max_length=120)


class OutfitListResponse(BaseModel):
    items: list[OutfitResponse]
    total: int
    feedback_applied: bool = False
