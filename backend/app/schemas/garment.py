"""Garment identification, fabric estimation, quality assessment, and care schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ColorItem(BaseModel):
    name: str
    hex: str
    role: str = "primary"
    confidence: float = Field(ge=0.0, le=1.0)


class FastGarmentResult(BaseModel):
    garment_type: str
    cultural_category: str
    colors: list[ColorItem]
    pattern: str
    style: str
    formality: str
    season: str
    rough_fabric: str
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_band: str
    is_estimated: bool = True
    disclaimer: str = (
        "Preliminary visual estimate. Full fabric, quality & outfit matching are processing in the background."
    )
    provider: str


class FabricBlendItem(BaseModel):
    material: str
    percentage: int = Field(ge=0, le=100)
    source: str = "visual_estimate"


class FabricAnalysis(BaseModel):
    primary_fabric: str
    blend: list[FabricBlendItem]
    texture_notes: str
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_band: str
    ocr_fused: bool = False
    is_estimated: bool = True
    disclaimer: str = "Estimated visually (and from care label when provided) — not a lab composition test."


class QualityMetric(BaseModel):
    score: float = Field(ge=0.0, le=5.0)
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    notes: str


class QualityAssessment(BaseModel):
    weave_density: QualityMetric
    pilling: QualityMetric
    stitching: QualityMetric
    drape: QualityMetric
    sheen: QualityMetric
    wrinkle_tendency: QualityMetric
    durability: QualityMetric
    expected_wash_life: QualityMetric
    overall_score: float = Field(ge=0.0, le=5.0)
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_band: str
    macro_used: bool = False
    is_estimated: bool = True
    caveats: list[str] = Field(default_factory=list)


class CareGuidance(BaseModel):
    washing: str
    drying: str
    ironing: str
    storage: str
    special_warnings: list[str] = Field(default_factory=list)
    fabric_basis: str


class DeepGarmentResult(BaseModel):
    garment_id: str
    garment_type: str
    cultural_category: str
    colors: list[ColorItem]
    pattern: str
    style: str
    formality: str
    season: str
    fabric: FabricAnalysis
    label_data: dict[str, Any] | None = None
    quality: QualityAssessment
    care_guidance: CareGuidance
    segmentation_bbox: list[float] = Field(default_factory=list)
    segmentation_mask_url: str | None = None
    provider: str
    is_estimated: bool = True
