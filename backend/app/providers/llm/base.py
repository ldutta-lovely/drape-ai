"""Provider-agnostic VLM/LLM abstraction for FAST and DEEP garment analysis."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.garment import ColorItem, FabricBlendItem, QualityAssessment


class LLMFastOutput(BaseModel):
    garment_type: str
    cultural_category: str
    colors: list[ColorItem]
    pattern: str
    style: str
    formality: str
    season: str
    rough_fabric: str
    confidence: float = Field(ge=0.0, le=1.0)
    provider: str


class LLMDeepOutput(BaseModel):
    garment_type: str
    cultural_category: str
    colors: list[ColorItem]
    pattern: str
    style: str
    formality: str
    season: str
    primary_fabric: str
    blend: list[FabricBlendItem]
    texture_notes: str
    fabric_confidence: float = Field(ge=0.0, le=1.0)
    quality: QualityAssessment
    care_notes: list[str] = Field(default_factory=list)
    provider: str


FAST_SYSTEM_PROMPT = """You are DrapeAI's fast visual garment analyst.
Analyze the garment image and return STRICT JSON only (no markdown fences) matching:
{
  "garment_type": "string (prefer canonical taxonomy: saree, kurta, lehenga, salwar, dhoti, dupatta, blouse, sherwani, shirt, t_shirt, trousers, jeans, dress, jacket, blazer, skirt, sweater, coat)",
  "cultural_category": "south_asian | global",
  "colors": [{"name": "string", "hex": "#RRGGBB", "role": "primary|secondary", "confidence": 0.0-1.0}],
  "pattern": "solid|striped|checked|floral|block_print|ikat|brocade|jamdani_motif|bandhani|paisley|geometric|embroidered",
  "style": "string",
  "formality": "casual|smart_casual|business_formal|festive|ceremonial",
  "season": "summer|monsoon|winter|spring_autumn|all_season",
  "rough_fabric": "cotton|khadi|muslin|tussar|murshidabad_silk|handloom|banarasi|jamdani|linen|silk|wool|denim|polyester|viscose|chiffon|georgette",
  "confidence": 0.0-1.0
}
Never claim certainty; calibrate confidence honestly based on image clarity."""


DEEP_SYSTEM_PROMPT = """You are DrapeAI's textile & garment quality analyst.
You receive: (1) primary garment photo, (2) optional macro texture photo, (3) optional care-label photo + OCR text, and (4) preliminary FAST pass output.
If care-label OCR percentages are supplied, fuse them honestly with visual cues. If no macro close-up is provided, lower confidence for weave_density and stitching and state that caveat explicitly.
Return STRICT JSON matching:
{
  "garment_type": "string",
  "cultural_category": "south_asian|global",
  "colors": [{"name": "string", "hex": "#RRGGBB", "role": "primary|secondary", "confidence": 0.0-1.0}],
  "pattern": "string",
  "style": "string",
  "formality": "casual|smart_casual|business_formal|festive|ceremonial",
  "season": "summer|monsoon|winter|spring_autumn|all_season",
  "primary_fabric": "string",
  "blend": [{"material": "string", "percentage": 0-100, "source": "visual_estimate|ocr_fused"}],
  "texture_notes": "string",
  "fabric_confidence": 0.0-1.0,
  "quality": {
    "weave_density": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "pilling": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "stitching": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "drape": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "sheen": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "wrinkle_tendency": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "durability": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "expected_wash_life": {"score": 0.0-5.0, "label": "string", "confidence": 0.0-1.0, "notes": "string"},
    "overall_score": 0.0-5.0,
    "confidence": 0.0-1.0,
    "confidence_band": "high|medium|low",
    "macro_used": true|false,
    "is_estimated": true,
    "caveats": ["string"]
  },
  "care_notes": ["string"]
}"""


def parse_json_payload(raw_text: str) -> dict[str, Any]:
    """Extract JSON from an LLM response even if wrapped in markdown fences."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    return json.loads(cleaned)


class LLMProvider(ABC):
    provider_name: str

    @abstractmethod
    async def analyze_fast(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> LLMFastOutput:
        """Fast pass (<3s target): identification, color, pattern, rough fabric."""

    @abstractmethod
    async def analyze_deep(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        macro_image_bytes: bytes | None,
        label_image_bytes: bytes | None,
        fast_output: LLMFastOutput,
        ocr_data: dict[str, Any] | None,
        context: dict[str, Any] | None = None,
    ) -> LLMDeepOutput:
        """Deep pass: fabric refinement, OCR fusion, and 8-axis quality estimation."""
