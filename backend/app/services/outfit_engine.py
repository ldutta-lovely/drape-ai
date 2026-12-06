"""Outfit candidate retrieval, pgvector/cosine similarity, feedback re-ranking, and 5-axis explanations."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from drape_ml.interfaces import (
    AttributePrediction,
    ColorPrediction,
    FabricPrediction,
    OutfitCompatibilityRanker,
)
from drape_ml.ranker import (
    GARMENT_SLOTS,
    LearnedOutfitCompatibilityRanker,
    are_slots_complementary,
    infer_garment_slot,
)
from drape_ml.stubs import StubOutfitCompatibilityRanker

from app.core.config import Settings, get_settings
from app.db.models import Garment, Outfit, OutfitFeedback
from app.schemas.garment import DeepGarmentResult
from app.schemas.outfit import OutfitExplanation, OutfitItemSuggestion, OutfitResponse
from app.services.style_catalog import COMPLEMENTARY_CATALOG

ACTION_WEIGHTS: dict[str, float] = {
    "wear": 0.12,
    "save": 0.10,
    "like": 0.08,
    "dislike": -0.18,
}


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(0.0, min(1.0, (dot / (na * nb) + 1.0) / 2.0))


def garment_slot(garment_type: str) -> str:
    return infer_garment_slot(garment_type)


def are_complementary_slots(type_a: str, type_b: str) -> bool:
    return are_slots_complementary(type_a, type_b)


__all__ = [
    "ACTION_WEIGHTS",
    "GARMENT_SLOTS",
    "FeedbackPreferenceProfile",
    "OutfitEngine",
    "are_complementary_slots",
    "build_feedback_profile",
    "compute_feedback_adjustment",
    "cosine_similarity",
    "garment_model_to_attrs",
    "garment_slot",
    "outfit_model_to_schema",
]


def _outfit_signature(items: list[dict[str, Any]]) -> str:
    parts = sorted(
        f"{str(it.get('garment_type', '')).lower()}:{str(it.get('color', '')).lower()}:{str(it.get('fabric', '')).lower()}"
        for it in items
    )
    return "|".join(parts)


@dataclass
class FeedbackPreferenceProfile:
    fabric_weights: dict[str, float] = field(default_factory=dict)
    color_weights: dict[str, float] = field(default_factory=dict)
    type_weights: dict[str, float] = field(default_factory=dict)
    signature_weights: dict[str, float] = field(default_factory=dict)
    total_events: int = 0


def build_feedback_profile(records: list[tuple[OutfitFeedback, Outfit]]) -> FeedbackPreferenceProfile:
    fabric_w: dict[str, float] = defaultdict(float)
    color_w: dict[str, float] = defaultdict(float)
    type_w: dict[str, float] = defaultdict(float)
    sig_w: dict[str, float] = defaultdict(float)

    for fb, outfit in records:
        w = ACTION_WEIGHTS.get(fb.action, 0.0)
        if w == 0.0:
            continue
        items = list(outfit.items or [])
        sig = _outfit_signature(items)
        if sig:
            sig_w[sig] += w
        for item in items:
            fab = str(item.get("fabric") or "").lower()
            col = str(item.get("color") or "").lower()
            gtype = str(item.get("garment_type") or "").lower()
            if fab:
                fabric_w[fab] += w * 0.45
            if col:
                color_w[col] += w * 0.30
            if gtype:
                type_w[gtype] += w * 0.25

    return FeedbackPreferenceProfile(
        fabric_weights=dict(fabric_w),
        color_weights=dict(color_w),
        type_weights=dict(type_w),
        signature_weights=dict(sig_w),
        total_events=len(records),
    )


def compute_feedback_adjustment(
    items: list[dict[str, Any]],
    profile: FeedbackPreferenceProfile | None,
) -> tuple[float, str | None]:
    if profile is None or profile.total_events == 0:
        return 0.0, None

    sig = _outfit_signature(items)
    delta = profile.signature_weights.get(sig, 0.0)
    for item in items:
        fab = str(item.get("fabric") or "").lower()
        col = str(item.get("color") or "").lower()
        gtype = str(item.get("garment_type") or "").lower()
        delta += profile.fabric_weights.get(fab, 0.0)
        delta += profile.color_weights.get(col, 0.0)
        delta += profile.type_weights.get(gtype, 0.0)

    clamped = round(max(-0.25, min(0.25, delta)), 3)
    if abs(clamped) < 0.01:
        return 0.0, None
    direction = "Boosted" if clamped > 0 else "Down-ranked"
    return clamped, f"{direction} from your like/save/wear/dislike history ({clamped:+.2f})."


def garment_model_to_attrs(garment: Garment) -> tuple[AttributePrediction, FabricPrediction]:
    colors = [
        ColorPrediction(
            name=str(c.get("name", "Neutral")),
            hex=str(c.get("hex", "#888888")),
            role=str(c.get("role", "primary")),
            confidence=float(c.get("confidence", 0.75)),
        )
        for c in (garment.colors or [])
    ] or [ColorPrediction(name="Neutral", hex="#888888", role="primary", confidence=0.7)]

    attrs = AttributePrediction(
        garment_type=garment.garment_type,
        cultural_category=garment.cultural_category,
        colors=colors,
        pattern=garment.pattern,
        style=garment.style,
        formality=garment.formality,
        season=garment.season,
        confidence=float(garment.fabric_confidence or 0.75),
    )
    fab_pred = garment.fabric_pred or {}
    fabric = FabricPrediction(
        primary_fabric=str(fab_pred.get("primary_fabric") or "cotton"),
        blend=list(fab_pred.get("blend") or []),
        texture_notes=str(fab_pred.get("texture_notes") or ""),
        confidence=float(garment.fabric_confidence or 0.75),
        ocr_fused=bool(fab_pred.get("ocr_fused", False)),
        is_estimated=True,
    )
    return attrs, fabric


def _build_outfit_ranker(settings: Settings | None) -> OutfitCompatibilityRanker:
    cfg = settings or get_settings()
    if cfg.outfit_ranker_backend == "stub":
        return StubOutfitCompatibilityRanker()
    raw_path = (cfg.outfit_ranker_path or "").strip()
    if raw_path:
        artifact = Path(raw_path)
        if not artifact.is_file():
            raise FileNotFoundError(f"OUTFIT_RANKER_PATH not found: {artifact}")
        return LearnedOutfitCompatibilityRanker(artifact_path=artifact)
    return LearnedOutfitCompatibilityRanker()


class OutfitEngine:
    def __init__(
        self,
        settings: Settings | None = None,
        ranker: OutfitCompatibilityRanker | None = None,
    ) -> None:
        self.ranker = ranker or _build_outfit_ranker(settings)

    def _score_and_explain(
        self,
        *,
        source_attrs: AttributePrediction,
        source_fabric: FabricPrediction,
        candidate: dict[str, Any],
        context: dict[str, Any],
        feedback_profile: FeedbackPreferenceProfile | None = None,
    ) -> dict[str, Any]:
        score_obj = self.ranker.score(source_attrs, source_fabric, candidate, context=context)
        adj, fb_note = compute_feedback_adjustment(candidate["items"], feedback_profile)
        final_score = round(max(0.05, min(0.99, score_obj.compatibility_score + adj)), 3)

        primary_color = source_attrs.colors[0].name if source_attrs.colors else "Neutral"
        primary_fabric = source_fabric.primary_fabric
        lead_item = candidate["items"][0]
        lead_color = lead_item["color"]
        lead_fabric = lead_item["fabric"]

        color_text = (
            f"{primary_color} anchors cleanly against {lead_color}, creating deliberate tonal contrast "
            f"without clashing with the {source_attrs.pattern.replace('_', ' ')} pattern."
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

        silhouette_text = candidate["silhouette_reason"]
        formality_text = (
            f"Aligns smoothly around {source_attrs.formality.replace('_', ' ')} styling"
            + (f" for your {context['occasion']} occasion." if context.get("occasion") else ".")
        )
        target_season = context.get("season") or source_attrs.season
        season_text = (
            f"Breathable weight and layering suit {target_season.replace('_', ' ')} conditions"
            + (f" ({context['weather']})." if context.get("weather") else ".")
        )
        summary = (
            f"Works because {lead_color} {lead_fabric.replace('_', ' ')} highlights your "
            f"{primary_color} {source_attrs.garment_type.replace('_', ' ')} with balanced proportions and "
            f"{source_attrs.formality.replace('_', ' ')} polish."
        )
        if fb_note:
            summary = f"{summary} {fb_note}"

        out_context = {
            "occasion": str(context.get("occasion") or source_attrs.formality),
            "season": str(target_season),
            "confidence": f"{round(min(0.95, final_score), 2)}",
        }
        if fb_note:
            out_context["feedback_adjustment"] = f"{adj:+.3f}"

        return {
            "title": candidate["title"],
            "garment_ids": candidate["garment_ids"],
            "items": [OutfitItemSuggestion(**it).model_dump() for it in candidate["items"]],
            "score": final_score,
            "explanation": OutfitExplanation(
                color=color_text,
                texture_contrast=texture_text,
                silhouette_proportion=silhouette_text,
                formality=formality_text,
                season=season_text,
                overall_summary=summary,
            ).model_dump(),
            "context": out_context,
        }

    def generate_outfits(
        self,
        deep_result: DeepGarmentResult,
        source_embedding: list[float],
        wardrobe_garments: list[Garment],
        context: dict[str, Any] | None = None,
        feedback_profile: FeedbackPreferenceProfile | None = None,
        top_k: int = 3,
    ) -> list[dict[str, Any]]:
        ctx = context or {}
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
            primary_fabric=deep_result.fabric.primary_fabric,
            blend=[b.model_dump() for b in deep_result.fabric.blend],
            texture_notes=deep_result.fabric.texture_notes,
            confidence=deep_result.fabric.confidence,
            ocr_fused=deep_result.fabric.ocr_fused,
            is_estimated=True,
        )

        candidates: list[dict[str, Any]] = []

        # 1. Include vector-matched candidates from user's owned wardrobe garments
        scored_wardrobe: list[tuple[float, Garment]] = []
        for g in wardrobe_garments:
            if g.id == deep_result.garment_id or not are_complementary_slots(deep_result.garment_type, g.garment_type):
                continue
            sim = cosine_similarity(source_embedding, g.embedding or []) if g.embedding else 0.72
            scored_wardrobe.append((sim, g))

        scored_wardrobe.sort(key=lambda pair: pair[0], reverse=True)
        for sim, wg in scored_wardrobe[:2]:
            w_color = wg.colors[0]["name"] if wg.colors else "Neutral"
            w_fabric = (wg.fabric_pred or {}).get("primary_fabric", "cotton")
            candidates.append(
                {
                    "id": f"wardrobe-{wg.id}",
                    "title": f"Wardrobe Match: {w_color} {wg.garment_type.replace('_', ' ').title()}",
                    "items": [
                        {
                            "role": garment_slot(wg.garment_type),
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
                    "color": w_color,
                    "embedding_similarity": sim,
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
                    "items": [{**item, "source": "catalog", "garment_id": None} for item in entry["items"]],
                }
            )

        ranked = [
            self._score_and_explain(
                source_attrs=source_attrs,
                source_fabric=source_fabric,
                candidate=cand,
                context=ctx,
                feedback_profile=feedback_profile,
            )
            for cand in candidates
        ]
        ranked.sort(key=lambda r: r["score"], reverse=True)
        return ranked[:top_k]

    def generate_wardrobe_outfits(
        self,
        *,
        anchor_garment: Garment,
        candidate_garments: list[tuple[Garment, float]],
        context: dict[str, Any] | None = None,
        feedback_profile: FeedbackPreferenceProfile | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Generate outfits strictly from owned wardrobe garments using vector similarity + feedback."""
        ctx = context or {}
        anchor_attrs, anchor_fabric = garment_model_to_attrs(anchor_garment)
        anchor_color = anchor_attrs.colors[0].name
        anchor_item = {
            "role": garment_slot(anchor_garment.garment_type),
            "garment_type": anchor_garment.garment_type,
            "color": anchor_color,
            "fabric": anchor_fabric.primary_fabric,
            "source": "wardrobe",
            "garment_id": anchor_garment.id,
            "notes": "Anchor piece from your wardrobe.",
        }

        ranked: list[dict[str, Any]] = []
        for comp, sim in candidate_garments:
            if comp.id == anchor_garment.id or not are_complementary_slots(anchor_garment.garment_type, comp.garment_type):
                continue
            comp_color = comp.colors[0]["name"] if comp.colors else "Neutral"
            comp_fabric = str((comp.fabric_pred or {}).get("primary_fabric") or "cotton")

            cand = {
                "id": f"own-{anchor_garment.id}-{comp.id}",
                "title": (
                    f"{anchor_color} {anchor_garment.garment_type.replace('_', ' ').title()} + "
                    f"{comp_color} {comp.garment_type.replace('_', ' ').title()}"
                ),
                "items": [
                    {
                        "role": garment_slot(comp.garment_type),
                        "garment_type": comp.garment_type,
                        "color": comp_color,
                        "fabric": comp_fabric,
                        "source": "wardrobe",
                        "garment_id": comp.id,
                        "notes": f"Owned piece (embedding similarity {sim:.2f}).",
                    },
                    anchor_item,
                ],
                "garment_ids": [anchor_garment.id, comp.id],
                "formality": comp.formality,
                "season": comp.season,
                "fabric": comp_fabric,
                "color": comp_color,
                "embedding_similarity": sim,
                "base_color_harmony": round(0.80 + 0.14 * sim, 2),
                "base_silhouette_fit": 0.90,
                "silhouette_reason": (
                    f"Combining your {anchor_garment.garment_type.replace('_', ' ')} ({garment_slot(anchor_garment.garment_type)}) "
                    f"with your {comp.garment_type.replace('_', ' ')} ({garment_slot(comp.garment_type)}) creates clean vertical balance."
                ),
            }
            ranked.append(
                self._score_and_explain(
                    source_attrs=anchor_attrs,
                    source_fabric=anchor_fabric,
                    candidate=cand,
                    context=ctx,
                    feedback_profile=feedback_profile,
                )
            )

        ranked.sort(key=lambda r: r["score"], reverse=True)
        return ranked[:limit]

    def build_custom_outfit(
        self,
        *,
        garments: list[Garment],
        title: str | None = None,
        context: dict[str, Any] | None = None,
        feedback_profile: FeedbackPreferenceProfile | None = None,
    ) -> dict[str, Any]:
        """Score and explain a user-built outfit from 2+ owned wardrobe pieces."""
        ctx = context or {}
        anchor = garments[0]
        partner = garments[1]
        anchor_attrs, anchor_fabric = garment_model_to_attrs(anchor)
        partner_fabric = str((partner.fabric_pred or {}).get("primary_fabric") or "cotton")

        sim = (
            cosine_similarity(anchor.embedding or [], partner.embedding or [])
            if anchor.embedding and partner.embedding
            else 0.80
        )

        items = [
            {
                "role": garment_slot(g.garment_type),
                "garment_type": g.garment_type,
                "color": g.colors[0]["name"] if g.colors else "Neutral",
                "fabric": str((g.fabric_pred or {}).get("primary_fabric") or "cotton"),
                "source": "wardrobe",
                "garment_id": g.id,
                "notes": "Selected in Outfit Builder.",
            }
            for g in garments
        ]
        # Place complementary partner first for lead explanation
        ordered_items = [items[1], items[0], *items[2:]]
        default_title = " + ".join(
            f"{it['color']} {str(it['garment_type']).replace('_', ' ').title()}" for it in items[:3]
        )

        slot_ok = are_complementary_slots(anchor.garment_type, partner.garment_type)
        cand = {
            "id": f"custom-{'-'.join(g.id[:8] for g in garments)}",
            "title": title or default_title,
            "items": ordered_items,
            "garment_ids": [g.id for g in garments],
            "formality": partner.formality,
            "season": partner.season,
            "fabric": partner_fabric,
            "base_color_harmony": round(0.81 + 0.12 * sim, 2),
            "base_silhouette_fit": 0.90 if slot_ok else 0.72,
            "silhouette_reason": (
                f"Selected {len(garments)} pieces establish balanced proportions across "
                + ", ".join(sorted({garment_slot(g.garment_type) for g in garments}))
                + "."
                if slot_ok
                else f"Note: {anchor.garment_type} and {partner.garment_type} occupy the same silhouette slot; layer intentionally."
            ),
        }
        return self._score_and_explain(
            source_attrs=anchor_attrs,
            source_fabric=anchor_fabric,
            candidate=cand,
            context=ctx,
            feedback_profile=feedback_profile,
        )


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
