"""Two-stage ML + VLM orchestration pipeline (FAST pass <3s, DEEP pass background)."""

from __future__ import annotations

from typing import Any

from drape_ml.embedder import HFGarmentEmbedder
from drape_ml.interfaces import AttributePrediction, CareLabelOCR, ColorPrediction, GarmentEmbedder
from drape_ml.ocr import PaddleCareLabelOCR
from drape_ml.stubs import StubCareLabelOCR, StubGarmentEmbedder, StubGarmentSegmenter

from app.core.config import Settings
from app.providers.llm.base import LLMFastOutput, LLMProvider
from app.providers.storage.base import StorageBackend
from app.schemas.common import confidence_band
from app.schemas.garment import DeepGarmentResult, FabricAnalysis, FabricBlendItem, FastGarmentResult
from app.services.care_service import build_care_guidance


def _build_ocr_backend(settings: Settings | None) -> CareLabelOCR:
    mode = settings.ocr_backend if settings else "auto"
    lang = settings.ocr_lang if settings else "en"
    if mode == "stub":
        return StubCareLabelOCR()
    if mode == "paddle":
        return PaddleCareLabelOCR(lang=lang, fallback_to_stub=False)
    return PaddleCareLabelOCR(lang=lang, fallback_to_stub=True)


def _build_embedder_backend(settings: Settings | None) -> GarmentEmbedder:
    mode = settings.embedder_backend if settings else "auto"
    if mode == "stub":
        return StubGarmentEmbedder()
    model_id = settings.embedder_model_id if settings else "google/siglip-base-patch16-224"
    allow_nc = settings.allow_non_commercial_research if settings else False
    return HFGarmentEmbedder(
        model_id=model_id,
        fallback_to_stub=(mode != "hf"),
        allow_non_commercial=allow_nc,
    )


class MLPipelineOrchestrator:
    def __init__(
        self,
        llm_provider: LLMProvider,
        storage: StorageBackend,
        settings: Settings | None = None,
        ocr: CareLabelOCR | None = None,
        embedder: GarmentEmbedder | None = None,
    ) -> None:
        self.llm = llm_provider
        self.storage = storage
        self.segmenter = StubGarmentSegmenter()
        self.ocr = ocr or _build_ocr_backend(settings)
        self.embedder = embedder or _build_embedder_backend(settings)

    async def run_fast_pass(
        self,
        primary_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> FastGarmentResult:
        out = await self.llm.analyze_fast(primary_bytes, mime_type, context=context)
        return FastGarmentResult(
            garment_type=out.garment_type,
            cultural_category=out.cultural_category,
            colors=out.colors,
            pattern=out.pattern,
            style=out.style,
            formality=out.formality,
            season=out.season,
            rough_fabric=out.rough_fabric,
            confidence=out.confidence,
            confidence_band=confidence_band(out.confidence),
            is_estimated=True,
            provider=out.provider,
        )

    async def run_deep_pass(
        self,
        *,
        user_id: str,
        scan_id: str,
        garment_id: str,
        primary_bytes: bytes,
        mime_type: str,
        macro_bytes: bytes | None,
        label_bytes: bytes | None,
        fast_result: FastGarmentResult,
        context: dict[str, Any] | None = None,
        signed_url_ttl: int = 900,
    ) -> tuple[DeepGarmentResult, list[float], dict[str, Any] | None, str | None]:
        seg = self.segmenter.segment(primary_bytes)
        mask_key: str | None = None
        mask_url: str | None = None
        if seg.mask_png_bytes:
            mask_key = f"users/{user_id}/scans/{scan_id}/mask.png"
            self.storage.put_bytes(mask_key, seg.mask_png_bytes, content_type="image/png")
            mask_url = self.storage.get_signed_url(mask_key, expires_in=signed_url_ttl)

        ocr_data: dict[str, Any] | None = None
        ocr_symbols: list[str] = []
        if label_bytes:
            ocr_res = self.ocr.extract(label_bytes)
            ocr_data = ocr_res.model_dump()
            ocr_symbols = list(ocr_res.care_symbols_detected)

        fast_llm_input = LLMFastOutput(
            garment_type=fast_result.garment_type,
            cultural_category=fast_result.cultural_category,
            colors=fast_result.colors,
            pattern=fast_result.pattern,
            style=fast_result.style,
            formality=fast_result.formality,
            season=fast_result.season,
            rough_fabric=fast_result.rough_fabric,
            confidence=fast_result.confidence,
            provider=fast_result.provider,
        )

        deep_out = await self.llm.analyze_deep(
            primary_image_bytes=primary_bytes,
            mime_type=mime_type,
            macro_image_bytes=macro_bytes,
            label_image_bytes=label_bytes,
            fast_output=fast_llm_input,
            ocr_data=ocr_data,
            context=context,
        )

        ocr_fused = bool(ocr_data and ocr_data.get("fiber_composition"))
        blend_items = deep_out.blend or [
            FabricBlendItem(material=deep_out.primary_fabric, percentage=100, source="visual_estimate")
        ]

        fabric_analysis = FabricAnalysis(
            primary_fabric=deep_out.primary_fabric,
            blend=blend_items,
            texture_notes=deep_out.texture_notes,
            confidence=deep_out.fabric_confidence,
            confidence_band=confidence_band(deep_out.fabric_confidence),
            ocr_fused=ocr_fused,
            is_estimated=True,
        )

        care = build_care_guidance(
            primary_fabric=deep_out.primary_fabric,
            ocr_care_symbols=ocr_symbols,
            extra_notes=deep_out.care_notes,
        )

        attr_for_embed = AttributePrediction(
            garment_type=deep_out.garment_type,
            cultural_category=deep_out.cultural_category,
            colors=[
                ColorPrediction(name=c.name, hex=c.hex, role=c.role, confidence=c.confidence)
                for c in deep_out.colors
            ],
            pattern=deep_out.pattern,
            style=deep_out.style,
            formality=deep_out.formality,
            season=deep_out.season,
            confidence=deep_out.fabric_confidence,
        )
        embedding = self.embedder.embed(primary_bytes, attributes=attr_for_embed)

        deep_schema = DeepGarmentResult(
            garment_id=garment_id,
            garment_type=deep_out.garment_type,
            cultural_category=deep_out.cultural_category,
            colors=deep_out.colors,
            pattern=deep_out.pattern,
            style=deep_out.style,
            formality=deep_out.formality,
            season=deep_out.season,
            fabric=fabric_analysis,
            label_data=ocr_data,
            quality=deep_out.quality,
            care_guidance=care,
            segmentation_bbox=seg.bbox_xyxy,
            segmentation_mask_url=mask_url,
            provider=deep_out.provider,
            is_estimated=True,
        )
        return deep_schema, embedding, ocr_data, mask_key
