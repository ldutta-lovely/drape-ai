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
