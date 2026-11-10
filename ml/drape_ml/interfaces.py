"""Pluggable ML component interfaces and structured prediction contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class ColorPrediction(BaseModel):
    name: str
    hex: str
    role: str = "primary"
    confidence: float = Field(ge=0.0, le=1.0)


class SegmentationResult(BaseModel):
    bbox_xyxy: list[float] = Field(min_length=4, max_length=4)
    mask_png_bytes: bytes | None = None
    foreground_ratio: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    model_name: str


class AttributePrediction(BaseModel):
    garment_type: str
    cultural_category: str
    colors: list[ColorPrediction]
    pattern: str
    style: str
    formality: str
    season: str
    confidence: float = Field(ge=0.0, le=1.0)


class FabricPrediction(BaseModel):
    primary_fabric: str
    blend: list[dict[str, Any]] = Field(default_factory=list)
    texture_notes: str
    confidence: float = Field(ge=0.0, le=1.0)
    ocr_fused: bool = False
    is_estimated: bool = True


class QualityMetricScore(BaseModel):
    score: float = Field(ge=0.0, le=5.0)
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    notes: str


class QualityPrediction(BaseModel):
    weave_density: QualityMetricScore
    pilling: QualityMetricScore
    stitching: QualityMetricScore
    drape: QualityMetricScore
    sheen: QualityMetricScore
    wrinkle_tendency: QualityMetricScore
    durability: QualityMetricScore
    expected_wash_life: QualityMetricScore
    overall_score: float = Field(ge=0.0, le=5.0)
    overall_confidence: float = Field(ge=0.0, le=1.0)
    macro_used: bool = False
    caveats: list[str] = Field(default_factory=list)
    is_estimated: bool = True


class CareLabelResult(BaseModel):
    raw_text: str = ""
    fiber_composition: dict[str, int] = Field(default_factory=dict)
    care_symbols_detected: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    model_name: str = "stub-ocr"


class OutfitCandidateScore(BaseModel):
    candidate_id: str
    compatibility_score: float = Field(ge=0.0, le=1.0)
    color_harmony_score: float = Field(ge=0.0, le=1.0)
    texture_contrast_score: float = Field(ge=0.0, le=1.0)
    silhouette_score: float = Field(ge=0.0, le=1.0)
    formality_score: float = Field(ge=0.0, le=1.0)
    season_score: float = Field(ge=0.0, le=1.0)


class GarmentSegmenter(ABC):
    @abstractmethod
    def segment(self, image_bytes: bytes) -> SegmentationResult:
        """Segment primary garment from background."""


class AttributeClassifier(ABC):
    @abstractmethod
    def predict(self, image_bytes: bytes, context: dict[str, Any] | None = None) -> AttributePrediction:
        """Predict garment type, colors, pattern, style, formality, season."""


class FabricClassifier(ABC):
    @abstractmethod
    def predict(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        label_result: CareLabelResult | None = None,
    ) -> FabricPrediction:
        """Predict fabric composition and texture with optional macro and OCR fusion."""


class QualityAssessor(ABC):
    @abstractmethod
    def assess(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        fabric: FabricPrediction | None = None,
    ) -> QualityPrediction:
        """Estimate 8 garment quality dimensions with confidence scores."""


class CareLabelOCR(ABC):
    @abstractmethod
    def extract(self, label_image_bytes: bytes) -> CareLabelResult:
        """Extract raw text and structured fiber percentages from a care-label photo."""


class GarmentEmbedder(ABC):
    @abstractmethod
    def embed(self, image_bytes: bytes, attributes: AttributePrediction | None = None) -> list[float]:
        """Generate an L2-normalized embedding vector matching EMBEDDING_DIM."""


class OutfitCompatibilityRanker(ABC):
    @abstractmethod
    def score(
        self,
        source_attributes: AttributePrediction,
        source_fabric: FabricPrediction,
        candidate: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> OutfitCandidateScore:
        """Score compatibility between source garment and candidate complementary piece."""
