"""Deterministic Phase 1 stub implementations of DrapeAI ML interfaces."""

from __future__ import annotations

import hashlib
import io
import math
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from drape_ml.interfaces import (
    AttributeClassifier,
    AttributePrediction,
    CareLabelOCR,
    CareLabelResult,
    ColorPrediction,
    FabricClassifier,
    FabricPrediction,
    GarmentEmbedder,
    GarmentSegmenter,
    OutfitCandidateScore,
    OutfitCompatibilityRanker,
    QualityAssessor,
    QualityMetricScore,
    QualityPrediction,
    SegmentationResult,
)
from drape_ml.taxonomy import EMBEDDING_DIM, FORMALITY_LEVELS, GARMENT_TYPES, classify_cultural_category


def _inspect_image_stats(image_bytes: bytes) -> dict[str, Any]:
    """Compute lightweight foreground-centered image stats for deterministic stub responses."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        width, height = rgb.size
        # Focus on the central garment foreground region to avoid background color bias.
        crop_box = (
            int(width * 0.30),
            int(height * 0.20),
            max(int(width * 0.30) + 1, int(width * 0.70)),
            max(int(height * 0.20) + 1, int(height * 0.80)),
        )
        fg = rgb.crop(crop_box) if width >= 16 and height >= 16 else rgb
        thumb = fg.resize((64, 64))
        arr = np.asarray(thumb, dtype=np.float32)

    mean_rgb = arr.mean(axis=(0, 1))
    std_rgb = arr.std(axis=(0, 1))
    # Approximate horizontal + vertical edge energy as a proxy for weave/pattern texture
    dx = np.abs(np.diff(arr, axis=1)).mean()
    dy = np.abs(np.diff(arr, axis=0)).mean()
    texture_energy = float((dx + dy) / 2.0)

    r, g, b = (int(round(x)) for x in mean_rgb)
    hex_code = f"#{r:02X}{g:02X}{b:02X}"
    color_name = _rgb_to_named_color(r, g, b)
    aspect_ratio = width / max(height, 1)

    return {
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "mean_rgb": (r, g, b),
        "hex": hex_code,
        "color_name": color_name,
        "color_variance": float(std_rgb.mean()),
        "texture_energy": texture_energy,
        "sha256": hashlib.sha256(image_bytes).hexdigest(),
    }


def _rgb_to_named_color(r: int, g: int, b: int) -> str:
    brightness = (r + g + b) / 3.0
    if brightness < 45:
        return "Charcoal Black"
    if brightness > 220 and max(r, g, b) - min(r, g, b) < 25:
        return "Ivory White"
    if max(r, g, b) - min(r, g, b) < 20:
        return "Slate Grey"
    if r >= g and r >= b:
        if g > 140 and b < 90:
            return "Marigold Gold"
        if g > 95:
            return "Terracotta Rust"
        return "Crimson Maroon" if r < 170 else "Vermilion Red"
    if g >= r and g >= b:
        return "Olive Sage" if r > 100 else "Emerald Green"
    if r > 90 and b > 120:
        return "Plum Violet"
    return "Indigo Navy" if b < 150 else "Cobalt Blue"


class StubGarmentSegmenter(GarmentSegmenter):
    def segment(self, image_bytes: bytes) -> SegmentationResult:
        with Image.open(io.BytesIO(image_bytes)) as img:
            width, height = img.size
        x1, y1 = round(width * 0.12, 1), round(height * 0.08, 1)
        x2, y2 = round(width * 0.88, 1), round(height * 0.92, 1)

        mask = Image.new("L", (128, 128), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle([16, 10, 112, 118], fill=255)
        buf = io.BytesIO()
        mask.save(buf, format="PNG")

        return SegmentationResult(
            bbox_xyxy=[x1, y1, x2, y2],
            mask_png_bytes=buf.getvalue(),
            foreground_ratio=0.64,
            confidence=0.82,
            model_name="stub-segmenter-v1",
        )


class StubAttributeClassifier(AttributeClassifier):
    def predict(self, image_bytes: bytes, context: dict[str, Any] | None = None) -> AttributePrediction:
        stats = _inspect_image_stats(image_bytes)
        ctx = context or {}
        notes = str(ctx.get("notes", "")).lower()

        garment_type: str | None = None
        for candidate_type in GARMENT_TYPES:
            if candidate_type.replace("_", " ") in notes or candidate_type in notes:
                garment_type = candidate_type
                break
        if garment_type is None:
            if "denim" in notes:
                garment_type = "jeans"
            elif stats["aspect_ratio"] < 0.72:
                garment_type = "kurta"
            elif stats["aspect_ratio"] > 1.25:
                garment_type = "saree"
            else:
                garment_type = "shirt"

        pattern = "embroidered" if stats["texture_energy"] > 24 else ("block_print" if stats["color_variance"] > 42 else "solid")
        formality = str(ctx.get("occasion") or ("festive" if garment_type in {"saree", "lehenga"} else "smart_casual"))
        season = str(ctx.get("season") or "all_season")

        return AttributePrediction(
            garment_type=garment_type,
            cultural_category=classify_cultural_category(garment_type),
            colors=[
                ColorPrediction(
                    name=stats["color_name"],
                    hex=stats["hex"],
                    role="primary",
                    confidence=0.81,
                )
            ],
            pattern=pattern,
            style="artisanal_heritage" if garment_type in {"saree", "kurta", "lehenga"} else "classic_tailored",
            formality=formality if formality in {"casual", "smart_casual", "business_formal", "festive", "ceremonial"} else "smart_casual",
            season=season if season in {"summer", "monsoon", "winter", "spring_autumn", "all_season"} else "all_season",
            confidence=0.76,
        )


class StubCareLabelOCR(CareLabelOCR):
    def extract(self, label_image_bytes: bytes) -> CareLabelResult:
        # Phase 1 deterministic stub; Phase 2 plugs in PaddleOCR + regex fiber parser.
        _ = _inspect_image_stats(label_image_bytes)
        return CareLabelResult(
            raw_text="100% COTTON HAND WASH COLD LINE DRY IN SHADE",
            fiber_composition={"cotton": 100},
            care_symbols_detected=["hand_wash_cold", "do_not_bleach", "line_dry_shade"],
            confidence=0.68,
            model_name="stub-care-label-ocr-v1",
        )


class StubFabricClassifier(FabricClassifier):
    def predict(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        label_result: CareLabelResult | None = None,
    ) -> FabricPrediction:
        stats = _inspect_image_stats(macro_image_bytes or primary_image_bytes)
        ocr_fused = bool(label_result and label_result.fiber_composition)

        if ocr_fused and label_result:
            sorted_fibers = sorted(label_result.fiber_composition.items(), key=lambda kv: kv[1], reverse=True)
            primary_fabric = sorted_fibers[0][0]
            blend = [{"material": k, "percentage": v, "source": "ocr_fused"} for k, v in sorted_fibers]
            confidence = round(min(0.94, 0.78 + 0.14 * label_result.confidence), 2)
            texture_notes = "Care-label OCR fiber percentages fused with visual surface sheen/weave cues."
        else:
            if stats["texture_energy"] > 22:
                primary_fabric = "handloom"
                texture_notes = "Visible slub and interlace texture suggestive of handloom or coarse cotton weave."
            elif stats["color_variance"] > 45:
                primary_fabric = "silk"
                texture_notes = "Higher tonal highlight contrast suggestive of lustrous silk or silk-blend drape."
            else:
                primary_fabric = "cotton"
                texture_notes = "Matte, even surface reflection suggestive of breathable combed cotton."
            blend = [{"material": primary_fabric, "percentage": 100, "source": "visual_estimate"}]
            confidence = 0.74 if macro_image_bytes else 0.63

        return FabricPrediction(
            primary_fabric=primary_fabric,
            blend=blend,
            texture_notes=texture_notes,
            confidence=confidence,
            ocr_fused=ocr_fused,
            is_estimated=True,
        )


class StubQualityAssessor(QualityAssessor):
    def assess(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        fabric: FabricPrediction | None = None,
    ) -> QualityPrediction:
        stats = _inspect_image_stats(macro_image_bytes or primary_image_bytes)
        macro_used = macro_image_bytes is not None
        base_conf = 0.78 if macro_used else 0.61
        energy = stats["texture_energy"]

        weave_score = round(min(4.7, max(2.8, 3.6 + (0.5 if macro_used else 0.0) - energy * 0.01)), 1)
        sheen_score = round(min(4.6, max(2.2, 2.7 + stats["color_variance"] * 0.02)), 1)
        durability_score = round((weave_score + 3.9) / 2.0, 1)

        def m(score: float, label: str, conf_delta: float, notes: str) -> QualityMetricScore:
            return QualityMetricScore(
                score=score,
                label=label,
                confidence=round(min(0.95, max(0.45, base_conf + conf_delta)), 2),
                notes=notes,
            )

        caveats = [
            "All quality metrics are visually estimated and do not replace physical tensile, GSM, or lab fiber testing."
        ]
        if not macro_used:
            caveats.append(
                "No macro close-up photo was provided; weave density and stitching confidence are lower."
            )

        scores = [weave_score, 4.1, 3.9, 4.0, sheen_score, 3.4, durability_score, 3.8]
        overall = round(sum(scores) / len(scores), 1)

        return QualityPrediction(
            weave_density=m(weave_score, "Tightly balanced" if weave_score >= 3.8 else "Moderate open weave", 0.02 if macro_used else -0.06, "Estimated from surface yarn uniformity."),
            pilling=m(4.1, "Low visible pilling", 0.04 if macro_used else -0.05, "No prominent fuzz halos detected along surface highlights."),
            stitching=m(3.9, "Clean seam alignment", 0.03 if macro_used else -0.10, "Seam tension appears consistent along visible edges."),
            drape=m(4.0, "Fluid natural fall", 0.0, "Fold curvature suggests balanced yarn weight."),
            sheen=m(sheen_score, "Subtle luster" if sheen_score >= 3.4 else "Matte natural finish", 0.02, "Evaluated from specular contrast."),
            wrinkle_tendency=m(3.4, "Moderate creasing", -0.02, f"Typical crease recovery expected for {fabric.primary_fabric if fabric else 'natural'} weave."),
            durability=m(durability_score, "Everyday resilient", -0.03, "Composite estimate from weave density and surface integrity."),
            expected_wash_life=m(3.8, "45–70 gentle cycles (est.)", -0.08, "Depends strongly on cold wash & shade drying adherence."),
            overall_score=overall,
            overall_confidence=round(base_conf, 2),
            macro_used=macro_used,
            caveats=caveats,
            is_estimated=True,
        )


class StubGarmentEmbedder(GarmentEmbedder):
    def embed(self, image_bytes: bytes, attributes: AttributePrediction | None = None) -> list[float]:
        """Generate a deterministic perceptual 768-d embedding preserving color/spatial similarity."""
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            width, height = rgb.size
            crop_box = (
                int(width * 0.20),
                int(height * 0.15),
                max(int(width * 0.20) + 1, int(width * 0.80)),
                max(int(height * 0.15) + 1, int(height * 0.85)),
            )
            fg = rgb.crop(crop_box) if width >= 16 and height >= 16 else rgb
            grid16 = fg.resize((16, 16))
            arr = np.asarray(grid16, dtype=np.float32)

        visual_vec = ((arr.reshape(-1) - 127.5) / 127.5).astype(np.float64)
        if len(visual_vec) != EMBEDDING_DIM:
            visual_vec = np.resize(visual_vec, EMBEDDING_DIM)
        # Keep non-zero energy even on exact neutral gray frames.
        visual_vec[0] += 0.05 + 0.05 * float(arr.mean() / 255.0)

        if attributes:
            tag_hash = hashlib.sha256(
                f"{attributes.garment_type}:{attributes.pattern}:{attributes.formality}".encode()
            ).digest()
            tag_vec = np.array(
                [((tag_hash[idx % len(tag_hash)] - 127.5) / 127.5) for idx in range(EMBEDDING_DIM)],
                dtype=np.float64,
            )
            tag_norm = float(np.linalg.norm(tag_vec)) or 1.0
            vis_norm = float(np.linalg.norm(visual_vec)) or 1.0
            combined = (visual_vec / vis_norm) * 0.85 + (tag_vec / tag_norm) * 0.15
        else:
            combined = visual_vec

        norm = float(np.linalg.norm(combined)) or 1.0
        unit = combined / norm
        return [round(float(v), 6) for v in unit]


class StubOutfitCompatibilityRanker(OutfitCompatibilityRanker):
    def score(
        self,
        source_attributes: AttributePrediction,
        source_fabric: FabricPrediction,
        candidate: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> OutfitCandidateScore:
        ctx = context or {}
        cand_formality = str(candidate.get("formality", "smart_casual"))
        cand_season = str(candidate.get("season", "all_season"))
        cand_fabric = str(candidate.get("fabric", "cotton"))

        formality_idx = {lvl: idx for idx, lvl in enumerate(FORMALITY_LEVELS)}
        src_f = formality_idx.get(source_attributes.formality, 1)
        cand_f = formality_idx.get(cand_formality, 1)
        f_diff = abs(src_f - cand_f)
        formality_score = {0: 0.94, 1: 0.80, 2: 0.60}.get(f_diff, 0.35)

        target_season = str(ctx.get("season") or source_attributes.season)
        if cand_season in {target_season, "all_season"} or target_season == "all_season":
            season_score = 0.94
        elif {cand_season, target_season} == {"summer", "winter"}:
            season_score = 0.45
        else:
            season_score = 0.72

        texture_score = 0.90 if cand_fabric != source_fabric.primary_fabric else 0.78
        color_score = float(candidate.get("base_color_harmony", 0.86))
        silhouette_score = float(candidate.get("base_silhouette_fit", 0.88))

        total = round(
            0.25 * color_score
            + 0.20 * texture_score
            + 0.20 * silhouette_score
            + 0.20 * formality_score
            + 0.15 * season_score,
            3,
        )
        return OutfitCandidateScore(
            candidate_id=str(candidate["id"]),
            compatibility_score=total,
            color_harmony_score=round(color_score, 3),
            texture_contrast_score=round(texture_score, 3),
            silhouette_score=round(silhouette_score, 3),
            formality_score=round(formality_score, 3),
            season_score=round(season_score, 3),
        )
