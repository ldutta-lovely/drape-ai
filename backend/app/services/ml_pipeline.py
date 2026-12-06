"""Two-stage ML + VLM orchestration pipeline (FAST pass <3s, DEEP pass background)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from drape_ml.care_symbols import VisualCareSymbolClassifier
from drape_ml.embedder import HFGarmentEmbedder
from drape_ml.fast_pass_onnx import OnnxFastPassRunner
from drape_ml.interfaces import (
    AttributePrediction,
    CareLabelOCR,
    CareLabelResult,
    ColorPrediction,
    FabricClassifier,
    GarmentEmbedder,
    GarmentSegmenter,
    QualityAssessor,
    QualityMetricScore,
    QualityPrediction,
)
from drape_ml.ocr import PaddleCareLabelOCR
from drape_ml.quality_model import (
    DualViewFabricClassifier,
    DualViewInferenceEngine,
    DualViewQualityAssessor,
)
from drape_ml.segmentation import (
    HFGarmentSegmenter,
    SalientGarmentSegmenter,
    apply_foreground_mask,
)
from drape_ml.stubs import StubCareLabelOCR, StubGarmentEmbedder, StubGarmentSegmenter

from app.core.config import Settings
from app.providers.llm.base import LLMFastOutput, LLMProvider
from app.providers.storage.base import StorageBackend
from app.schemas.common import confidence_band
from app.schemas.garment import (
    ColorItem,
    DeepGarmentResult,
    FabricAnalysis,
    FabricBlendItem,
    FastGarmentResult,
    QualityAssessment,
    QualityMetric,
)
from app.services.care_service import build_care_guidance

logger = logging.getLogger(__name__)


def _build_ocr_backend(settings: Settings | None) -> CareLabelOCR:
    mode = settings.ocr_backend if settings else "auto"
    lang = settings.ocr_lang if settings else "en"
    if mode == "stub":
        return StubCareLabelOCR()
    sym_enabled = settings.care_symbol_detection_enabled if settings else True
    sym_detector = VisualCareSymbolClassifier(min_confidence=0.60 if sym_enabled else 2.0)
    if mode == "paddle":
        return PaddleCareLabelOCR(lang=lang, fallback_to_stub=False, symbol_detector=sym_detector)
    return PaddleCareLabelOCR(lang=lang, fallback_to_stub=True, symbol_detector=sym_detector)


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


def _build_segmenter_backend(settings: Settings | None) -> GarmentSegmenter:
    mode = settings.segmenter_backend if settings else "auto"
    if mode == "stub":
        return StubGarmentSegmenter()
    if mode == "salient":
        return SalientGarmentSegmenter()
    model_id = settings.segmenter_model_id if settings else "facebook/sam-vit-base"
    allow_nc = settings.allow_non_commercial_research if settings else False
    return HFGarmentSegmenter(
        model_id=model_id,
        allow_non_commercial=allow_nc,
        fallback_to_salient=(mode != "hf"),
    )


def _build_fast_pass_runner(settings: Settings | None) -> OnnxFastPassRunner | None:
    mode = settings.fast_pass_backend if settings else "vlm"
    if mode == "vlm":
        return None
    raw_onnx = (settings.fast_pass_onnx_path if settings else "").strip()
    if not raw_onnx:
        if mode == "onnx":
            raise ValueError("FAST_PASS_ONNX_PATH must be set when FAST_PASS_BACKEND=onnx.")
        return None
    onnx_path = Path(raw_onnx)
    if not onnx_path.is_file():
        if mode == "onnx":
            raise FileNotFoundError(f"FAST_PASS_ONNX_PATH not found: {onnx_path}")
        logger.warning("FAST_PASS_ONNX_PATH '%s' missing in auto mode; falling back to VLM fast pass.", onnx_path)
        return None
    raw_cal = (settings.fast_pass_calibration_path if settings else "").strip()
    cal_path = Path(raw_cal) if raw_cal and Path(raw_cal).is_file() else None
    return OnnxFastPassRunner(onnx_path=onnx_path, calibration_path=cal_path)


def _build_dual_view_quality_pair(settings: Settings | None) -> tuple[FabricClassifier, QualityAssessor] | None:
    mode = settings.quality_model_backend if settings else "vlm"
    if mode == "vlm":
        return None
    raw_path = (settings.quality_model_path if settings else "").strip()
    if not raw_path:
        if mode == "dual_view":
            raise ValueError("QUALITY_MODEL_PATH must be set when QUALITY_MODEL_BACKEND=dual_view.")
        return None
    model_path = Path(raw_path)
    if not model_path.is_file():
        if mode == "dual_view":
            raise FileNotFoundError(f"QUALITY_MODEL_PATH not found: {model_path}")
        logger.warning("QUALITY_MODEL_PATH '%s' missing in auto mode; falling back to VLM deep pass.", model_path)
        return None
    allow_nc = settings.allow_non_commercial_research if settings else False
    if model_path.suffix.lower() == ".onnx":
        engine = DualViewInferenceEngine(onnx_path=model_path, allow_non_commercial=allow_nc)
    else:
        engine = DualViewInferenceEngine(checkpoint_path=model_path, allow_non_commercial=allow_nc)
    return DualViewFabricClassifier(engine), DualViewQualityAssessor(engine)


def _quality_pred_to_schema(pred: QualityPrediction) -> QualityAssessment:
    def _m(metric: QualityMetricScore) -> QualityMetric:
        return QualityMetric(score=metric.score, label=metric.label, confidence=metric.confidence, notes=metric.notes)

    return QualityAssessment(
        weave_density=_m(pred.weave_density),
        pilling=_m(pred.pilling),
        stitching=_m(pred.stitching),
        drape=_m(pred.drape),
        sheen=_m(pred.sheen),
        wrinkle_tendency=_m(pred.wrinkle_tendency),
        durability=_m(pred.durability),
        expected_wash_life=_m(pred.expected_wash_life),
        overall_score=pred.overall_score,
        confidence=pred.overall_confidence,
        confidence_band=confidence_band(pred.overall_confidence),
        macro_used=pred.macro_used,
        is_estimated=pred.is_estimated,
        caveats=list(pred.caveats),
    )


def _apply_input_quality_adjustments(
    context: dict[str, Any] | None,
    confidence: float,
) -> tuple[float, list[str]]:
    iq = (context or {}).get("input_quality")
    if not isinstance(iq, dict):
        return confidence, []
    mult = float(iq.get("confidence_multiplier", 1.0))
    adj_conf = round(max(0.0, min(1.0, confidence * mult)), 3)
    recs = [str(r) for r in iq.get("recommendations", []) if r]
    return adj_conf, recs


class MLPipelineOrchestrator:
    def __init__(
        self,
        llm_provider: LLMProvider,
        storage: StorageBackend,
        settings: Settings | None = None,
        ocr: CareLabelOCR | None = None,
        embedder: GarmentEmbedder | None = None,
        segmenter: GarmentSegmenter | None = None,
        fast_pass_runner: OnnxFastPassRunner | None = None,
        fabric_classifier: FabricClassifier | None = None,
        quality_assessor: QualityAssessor | None = None,
    ) -> None:
        self.llm = llm_provider
        self.storage = storage
        self.settings = settings
        self.segmenter = segmenter or _build_segmenter_backend(settings)
        self.ocr = ocr or _build_ocr_backend(settings)
        self.embedder = embedder or _build_embedder_backend(settings)
        self.fast_pass_runner = fast_pass_runner if fast_pass_runner is not None else _build_fast_pass_runner(settings)
        dual_pair = _build_dual_view_quality_pair(settings) if (fabric_classifier is None or quality_assessor is None) else None
        self.fabric_classifier = fabric_classifier or (dual_pair[0] if dual_pair else None)
        self.quality_assessor = quality_assessor or (dual_pair[1] if dual_pair else None)
        self.mask_embeddings = settings.mask_embeddings if settings else True

    async def run_fast_pass(
        self,
        primary_bytes: bytes,
        mime_type: str,
        context: dict[str, Any] | None = None,
    ) -> FastGarmentResult:
        if self.fast_pass_runner is not None:
            mode = self.settings.fast_pass_backend if self.settings else "onnx"
            try:
                seg = self.segmenter.segment(primary_bytes)
                attrs, rough_fabric, _ = self.fast_pass_runner.predict(
                    primary_bytes,
                    mask_png_bytes=seg.mask_png_bytes,
                )
                adj_conf, _ = _apply_input_quality_adjustments(context, attrs.confidence)
                return FastGarmentResult(
                    garment_type=attrs.garment_type,
                    cultural_category=attrs.cultural_category,
                    colors=[
                        ColorItem(name=c.name, hex=c.hex, role=c.role, confidence=c.confidence)
                        for c in attrs.colors
                    ],
                    pattern=attrs.pattern,
                    style=attrs.style,
                    formality=attrs.formality,
                    season=attrs.season,
                    rough_fabric=rough_fabric,
                    confidence=adj_conf,
                    confidence_band=confidence_band(adj_conf),
                    is_estimated=True,
                    provider="onnx-fast-pass",
                )
            except (OSError, RuntimeError, ValueError) as exc:
                if mode == "onnx":
                    raise
                logger.warning("ONNX fast pass failed (%s); falling back to VLM fast pass.", exc)

        out = await self.llm.analyze_fast(primary_bytes, mime_type, context=context)
        adj_conf, _ = _apply_input_quality_adjustments(context, out.confidence)
        return FastGarmentResult(
            garment_type=out.garment_type,
            cultural_category=out.cultural_category,
            colors=out.colors,
            pattern=out.pattern,
            style=out.style,
            formality=out.formality,
            season=out.season,
            rough_fabric=out.rough_fabric,
            confidence=adj_conf,
            confidence_band=confidence_band(adj_conf),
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

        ocr_res: CareLabelResult | None = None
        ocr_data: dict[str, Any] | None = None
        ocr_symbols: list[str] = []
        if label_bytes:
            ocr_res = self.ocr.extract(label_bytes)
            ocr_data = ocr_res.model_dump()
            ocr_symbols = list(ocr_res.care_symbols_detected)

        if self.fabric_classifier is not None and self.quality_assessor is not None:
            fab_pred = self.fabric_classifier.predict(
                primary_bytes,
                macro_image_bytes=macro_bytes,
                label_result=ocr_res,
            )
            qual_pred = self.quality_assessor.assess(
                primary_bytes,
                macro_image_bytes=macro_bytes,
                fabric=fab_pred,
            )
            adj_fab_conf, iq_notes = _apply_input_quality_adjustments(context, fab_pred.confidence)
            adj_qual_conf, _ = _apply_input_quality_adjustments(context, qual_pred.overall_confidence)

            blend_items = [
                FabricBlendItem(
                    material=str(item.get("material", fab_pred.primary_fabric)),
                    percentage=int(item.get("percentage", 100)),
                    source=str(item.get("source", "visual_estimate")),
                )
                for item in (fab_pred.blend or [{"material": fab_pred.primary_fabric, "percentage": 100, "source": "visual_estimate"}])
            ]
            fabric_analysis = FabricAnalysis(
                primary_fabric=fab_pred.primary_fabric,
                blend=blend_items,
                texture_notes=fab_pred.texture_notes,
                confidence=adj_fab_conf,
                confidence_band=confidence_band(adj_fab_conf),
                ocr_fused=fab_pred.ocr_fused,
                is_estimated=True,
            )
            quality_schema = _quality_pred_to_schema(qual_pred)
            quality_schema.confidence = adj_qual_conf
            quality_schema.confidence_band = confidence_band(adj_qual_conf)
            if iq_notes:
                quality_schema.caveats = [*quality_schema.caveats, *iq_notes]

            care = build_care_guidance(
                primary_fabric=fab_pred.primary_fabric,
                ocr_care_symbols=ocr_symbols,
                extra_notes=[],
            )
            deep_colors = fast_result.colors
            garment_type = fast_result.garment_type
            cultural_category = fast_result.cultural_category
            pattern = fast_result.pattern
            style = fast_result.style
            formality = fast_result.formality
            season = fast_result.season
            provider_name = "dual-view-quality"
        else:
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

            adj_fab_conf, iq_notes = _apply_input_quality_adjustments(context, deep_out.fabric_confidence)
            fabric_analysis = FabricAnalysis(
                primary_fabric=deep_out.primary_fabric,
                blend=blend_items,
                texture_notes=deep_out.texture_notes,
                confidence=adj_fab_conf,
                confidence_band=confidence_band(adj_fab_conf),
                ocr_fused=ocr_fused,
                is_estimated=True,
            )

            care = build_care_guidance(
                primary_fabric=deep_out.primary_fabric,
                ocr_care_symbols=ocr_symbols,
                extra_notes=deep_out.care_notes,
            )
            quality_schema = deep_out.quality
            if iq_notes:
                quality_schema.caveats = [*quality_schema.caveats, *iq_notes]
                adj_q_conf, _ = _apply_input_quality_adjustments(context, quality_schema.confidence)
                quality_schema.confidence = adj_q_conf
                quality_schema.confidence_band = confidence_band(adj_q_conf)

            deep_colors = deep_out.colors
            garment_type = deep_out.garment_type
            cultural_category = deep_out.cultural_category
            pattern = deep_out.pattern
            style = deep_out.style
            formality = deep_out.formality
            season = deep_out.season
            provider_name = deep_out.provider

        attr_for_embed = AttributePrediction(
            garment_type=garment_type,
            cultural_category=cultural_category,
            colors=[
                ColorPrediction(name=c.name, hex=c.hex, role=c.role, confidence=c.confidence)
                for c in deep_colors
            ],
            pattern=pattern,
            style=style,
            formality=formality,
            season=season,
            confidence=fabric_analysis.confidence,
        )
        embed_bytes = (
            apply_foreground_mask(primary_bytes, seg.mask_png_bytes)
            if (self.mask_embeddings and seg.mask_png_bytes)
            else primary_bytes
        )
        embedding = self.embedder.embed(embed_bytes, attributes=attr_for_embed)

        deep_schema = DeepGarmentResult(
            garment_id=garment_id,
            garment_type=garment_type,
            cultural_category=cultural_category,
            colors=deep_colors,
            pattern=pattern,
            style=style,
            formality=formality,
            season=season,
            fabric=fabric_analysis,
            label_data=ocr_data,
            quality=quality_schema,
            care_guidance=care,
            segmentation_bbox=seg.bbox_xyxy,
            segmentation_mask_url=mask_url,
            provider=provider_name,
            is_estimated=True,
        )
        return deep_schema, embedding, ocr_data, mask_key
