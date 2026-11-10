"""Outfit candidate retrieval + multi-axis re-ranker & plain-language explanation generator."""

from __future__ import annotations

import math
from typing import Any

from drape_ml.interfaces import AttributePrediction, ColorPrediction, FabricPrediction
from drape_ml.stubs import StubOutfitCompatibilityRanker

from app.db.models import Garment
from app.schemas.garment import DeepGarmentResult
from app.schemas.outfit import OutfitExplanation, OutfitItemSuggestion, OutfitResponse
from app.services.style_catalog import COMPLEMENTARY_CATALOG


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, (dot / (na * nb) + 1.0) / 2.0))


class OutfitEngine:
    def __init__(self) -> None:
        self.ranker = StubOutfitCompatibilityRanker()

    def generate_outfits(
        self,
        deep_result: DeepGarmentResult,
        source_embedding: list[float],
        wardrobe_garments: list[Garment],
        context: dict[str, Any] | None = None,
        top_k: int = 3,
    ) -> list[dict[str, Any]]:
        ctx = context or {}
        primary_color = deep_result.colors[0].name if deep_result.colors else "Neutral"
        primary_fabric = deep_result.fabric.primary_fabric

        source_attrs = AttributePrediction(
            garment_type=deep_result.garment_type,
            cultural_category=deep_result.cultural_category,
            colors=[
                ColorPrediction(name=c.name, hex=c.hex, role=c.role, confidence=c.confidence)
                for c in deep_result.colors
            ],
            pattern=deep_result.pattern,
            style=deep_result.style,
            formality=deep_result.formality,
            season=deep_result.season,
            confidence=deep_result.fabric.confidence,
        )
        source_fabric = FabricPrediction(
            primary_fabric=primary_fabric,
            blend=[b.model_dump() for b in deep_result.fabric.blend],
            texture_notes=deep_result.fabric.texture_notes,
            confidence=deep_result.fabric.confidence,
            ocr_fused=deep_result.fabric.ocr_fused,
            is_estimated=True,
        )

        candidates: list[dict[str, Any]] = []

        # 1. Include vector-matched candidates from user's saved garments (excluding self & same type)
        scored_wardrobe: list[tuple[float, Garment]] = []
        for g in wardrobe_garments:
            if g.id == deep_result.garment_id or g.garment_type == deep_result.garment_type:
                continue
            sim = _cosine_similarity(source_embedding, g.embedding or []) if g.embedding else 0.72
            scored_wardrobe.append((sim, g))

        scored_wardrobe.sort(key=lambda pair: pair[0], reverse=True)
        for sim, wg in scored_wardrobe[:2]:
            w_color = (wg.colors[0]["name"] if wg.colors else "Neutral")
            w_fabric = (wg.fabric_pred or {}).get("primary_fabric", "cotton")
            candidates.append(
                {
                    "id": f"wardrobe-{wg.id}",
                    "title": f"Wardrobe Match: {w_color} {wg.garment_type.replace('_', ' ').title()}",
                    "items": [
                        {
                            "role": "wardrobe_pair",
                            "garment_type": wg.garment_type,
                            "color": w_color,
                            "fabric": w_fabric,
                            "source": "wardrobe",
                            "garment_id": wg.id,
                            "notes": f"Matched from your wardrobe (vector similarity {sim:.2f}).",
                        }
                    ],
                    "garment_ids": [deep_result.garment_id, wg.id],
                    "formality": wg.formality,
                    "season": wg.season,
                    "fabric": w_fabric,
                    "base_color_harmony": round(0.82 + 0.12 * sim, 2),
                    "base_silhouette_fit": 0.89,
                    "silhouette_reason": (
                        f"Pairing your {deep_result.garment_type} with your saved {wg.garment_type} "
                        "balances proportions cleanly across top and bottom silhouettes."
                    ),
                }
            )

        # 2. Add curated style catalog candidates tailored to garment silhouette
        catalog_pool = COMPLEMENTARY_CATALOG.get(deep_result.garment_type, COMPLEMENTARY_CATALOG["default"])
        for entry in catalog_pool:
            candidates.append(
                {
                    **entry,
                    "garment_ids": [deep_result.garment_id],
                    "items": [
                        {**item, "source": "catalog", "garment_id": None}
                        for item in entry["items"]
                    ],
                }
            )

        # 3. Score and build structured 5-axis plain-language explanations
        ranked: list[dict[str, Any]] = []
        for cand in candidates:
            score_obj = self.ranker.score(source_attrs, source_fabric, cand, context=ctx)
            lead_item = cand["items"][0]
            lead_color = lead_item["color"]
            lead_fabric = lead_item["fabric"]

            color_text = (
                f"{primary_color} anchors cleanly against {lead_color}, creating deliberate tonal contrast "
                f"without clashing with the {deep_result.pattern.replace('_', ' ')} pattern."
            )
            if lead_fabric != primary_fabric:
                texture_text = (
                    f"Contrast between your {primary_fabric.replace('_', ' ')} garment and "
                    f"{lead_fabric.replace('_', ' ')} adds tactile depth and visual richness."
                )
            else:
                texture_text = (
                    f"Matching {primary_fabric.replace('_', ' ')} textures keep the drape cohesive and effortless."
                )

            silhouette_text = cand["silhouette_reason"]
            formality_text = (
                f"Aligns smoothly around {deep_result.formality.replace('_', ' ')} styling"
                + (f" for your {ctx['occasion']} occasion." if ctx.get("occasion") else ".")
            )
            target_season = ctx.get("season") or deep_result.season
            season_text = (
                f"Breathable weight and layering suit {target_season.replace('_', ' ')} conditions"
                + (f" ({ctx['weather']})." if ctx.get("weather") else ".")
            )
            summary = (
                f"Works because {lead_color} {lead_fabric.replace('_', ' ')} highlights your "
                f"{primary_color} {deep_result.garment_type.replace('_', ' ')} with balanced proportions and "
                f"{deep_result.formality.replace('_', ' ')} polish."
            )

            ranked.append(
                {
                    "title": cand["title"],
                    "garment_ids": cand["garment_ids"],
                    "items": [OutfitItemSuggestion(**it).model_dump() for it in cand["items"]],
                    "score": score_obj.compatibility_score,
                    "explanation": OutfitExplanation(
                        color=color_text,
                        texture_contrast=texture_text,
                        silhouette_proportion=silhouette_text,
                        formality=formality_text,
                        season=season_text,
                        overall_summary=summary,
                    ).model_dump(),
                    "context": {
                        "occasion": str(ctx.get("occasion") or deep_result.formality),
                        "season": str(target_season),
                        "confidence": f"{round(min(0.95, score_obj.compatibility_score), 2)}",
                    },
                }
            )

        ranked.sort(key=lambda r: r["score"], reverse=True)
        return ranked[:top_k]


def outfit_model_to_schema(outfit: Any) -> OutfitResponse:
    return OutfitResponse(
        id=outfit.id,
        title=outfit.title,
        score=round(float(outfit.score), 3),
        confidence=round(min(0.95, float(outfit.score)), 2),
        items=[OutfitItemSuggestion(**item) for item in outfit.items],
        explanation=OutfitExplanation(**outfit.explanation),
        context={str(k): str(v) for k, v in (outfit.context or {}).items()},
    )
