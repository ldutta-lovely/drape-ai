"""Deterministic image-aware MockLLMProvider backed by drape_ml stubs."""

from __future__ import annotations

from typing import Any

from drape_ml.interfaces import CareLabelResult
from drape_ml.stubs import StubAttributeClassifier, StubFabricClassifier, StubQualityAssessor
from drape_ml.taxonomy import SOUTH_ASIAN_TEXTILES

from app.providers.llm.base import LLMDeepOutput, LLMFastOutput, LLMProvider
from app.schemas.common import confidence_band
from app.schemas.garment import ColorItem, FabricBlendItem, QualityAssessment, QualityMetric


class MockLLMProvider(LLMProvider):
    provider_name = "mock"

    def __init__(self) -> None:
        self._attr_stub = StubAttributeClassifier()
        self._fabric_stub = StubFabricClassifier()
        self._quality_stub = StubQualityAssessor()

    def _maybe_detect_textile_hint(self, context: dict[str, Any] | None) -> str | None:
        notes = str((context or {}).get("notes", "")).lower()
        for textile in SOUTH_ASIAN_TEXTILES:
            if textile.replace("_", " ") in notes or textile in notes:
                return textile
        return None

    async def analyze_fast(
        self,
        primary_image_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> LLMFastOutput:
        attrs = self._attr_stub.predict(primary_image_bytes, context=context)
        fabric = self._fabric_stub.predict(primary_image_bytes)
        hinted_textile = self._maybe_detect_textile_hint(context)
        rough_fabric = hinted_textile or fabric.primary_fabric

        return LLMFastOutput(
            garment_type=attrs.garment_type,
            cultural_category=attrs.cultural_category,
            colors=[ColorItem(**c.model_dump()) for c in attrs.colors],
            pattern=attrs.pattern,
            style=attrs.style,
            formality=attrs.formality,
            season=attrs.season,
            rough_fabric=rough_fabric,
            confidence=attrs.confidence,
            provider=self.provider_name,
        )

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
        attrs = self._attr_stub.predict(primary_image_bytes, context=context)
        label_model = CareLabelResult(**ocr_data) if ocr_data else None
        fabric = self._fabric_stub.predict(
            primary_image_bytes,
            macro_image_bytes=macro_image_bytes,
            label_result=label_model,
        )
        hinted_textile = self._maybe_detect_textile_hint(context)
        if hinted_textile and not fabric.ocr_fused:
            fabric.primary_fabric = hinted_textile
            fabric.blend = [{"material": hinted_textile, "percentage": 100, "source": "visual_estimate"}]

        quality = self._quality_stub.assess(
            primary_image_bytes,
            macro_image_bytes=macro_image_bytes,
            fabric=fabric,
        )

        quality_schema = QualityAssessment(
            weave_density=QualityMetric(**quality.weave_density.model_dump()),
            pilling=QualityMetric(**quality.pilling.model_dump()),
            stitching=QualityMetric(**quality.stitching.model_dump()),
            drape=QualityMetric(**quality.drape.model_dump()),
            sheen=QualityMetric(**quality.sheen.model_dump()),
            wrinkle_tendency=QualityMetric(**quality.wrinkle_tendency.model_dump()),
            durability=QualityMetric(**quality.durability.model_dump()),
            expected_wash_life=QualityMetric(**quality.expected_wash_life.model_dump()),
            overall_score=quality.overall_score,
            confidence=quality.overall_confidence,
            confidence_band=confidence_band(quality.overall_confidence),
            macro_used=quality.macro_used,
            is_estimated=True,
            caveats=quality.caveats,
        )

        return LLMDeepOutput(
            garment_type=fast_output.garment_type,
            cultural_category=fast_output.cultural_category,
            colors=fast_output.colors or [ColorItem(**c.model_dump()) for c in attrs.colors],
            pattern=fast_output.pattern,
            style=fast_output.style,
            formality=fast_output.formality,
            season=fast_output.season,
            primary_fabric=fabric.primary_fabric,
            blend=[FabricBlendItem(**item) for item in fabric.blend],
            texture_notes=fabric.texture_notes,
            fabric_confidence=fabric.confidence,
            quality=quality_schema,
            care_notes=["Handle dyes gently during first two washes."],
            provider=self.provider_name,
        )
