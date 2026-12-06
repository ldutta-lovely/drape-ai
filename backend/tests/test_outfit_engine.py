"""Outfit engine ranking, vector matching, and 5-axis explanation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from drape_ml import LearnedOutfitCompatibilityRanker
from drape_ml.stubs import StubOutfitCompatibilityRanker

from app.core.config import Settings
from app.db.models import Garment
from app.schemas.garment import (
    CareGuidance,
    ColorItem,
    DeepGarmentResult,
    FabricAnalysis,
    FabricBlendItem,
    QualityAssessment,
    QualityMetric,
)
from app.services.outfit_engine import OutfitEngine, _build_outfit_ranker


def _sample_deep_result(garment_type: str = "kurta", primary_fabric: str = "khadi") -> DeepGarmentResult:
    metric = QualityMetric(score=4.1, label="Good", confidence=0.78, notes="Estimated.")
    return DeepGarmentResult(
        garment_id="garment-src-1",
        garment_type=garment_type,
        cultural_category="south_asian" if garment_type in {"kurta", "saree"} else "global",
        colors=[ColorItem(name="Indigo Navy", hex="#243668", role="primary", confidence=0.9)],
        pattern="block_print",
        style="artisanal",
        formality="smart_casual",
        season="summer",
        fabric=FabricAnalysis(
            primary_fabric=primary_fabric,
            blend=[FabricBlendItem(material=primary_fabric, percentage=100)],
            texture_notes="Breathable slub weave.",
            confidence=0.81,
            confidence_band="high",
            ocr_fused=False,
        ),
        quality=QualityAssessment(
            weave_density=metric,
            pilling=metric,
            stitching=metric,
            drape=metric,
            sheen=metric,
            wrinkle_tendency=metric,
            durability=metric,
            expected_wash_life=metric,
            overall_score=4.1,
            confidence=0.78,
            confidence_band="medium",
            macro_used=True,
        ),
        care_guidance=CareGuidance(
            washing="Cold wash",
            drying="Shade dry",
            ironing="Medium iron",
            storage="Fold",
            fabric_basis=primary_fabric,
        ),
        provider="mock",
    )


def test_outfit_engine_generates_5_axis_explanations() -> None:
    deep = _sample_deep_result("kurta", "khadi")
    emb = [0.1] * 768
    outfits = OutfitEngine().generate_outfits(
        deep_result=deep,
        source_embedding=emb,
        wardrobe_garments=[],
        context={"occasion": "festive", "season": "summer"},
    )
    assert len(outfits) == 3
    for outfit in outfits:
        exp = outfit["explanation"]
        assert exp["color"]
        assert exp["texture_contrast"]
        assert exp["silhouette_proportion"]
        assert exp["formality"]
        assert exp["season"]
        assert exp["overall_summary"]
        assert 0.0 <= outfit["score"] <= 1.0


def test_outfit_engine_includes_wardrobe_vector_match_when_available() -> None:
    deep = _sample_deep_result("kurta", "khadi")
    emb = [0.1] * 768
    wardrobe_trouser = Garment(
        id="garment-w-1",
        user_id="user-1",
        garment_type="trousers",
        cultural_category="global",
        colors=[{"name": "Ivory Cream", "hex": "#F5F2EB", "role": "primary", "confidence": 0.9}],
        pattern="solid",
        style="classic",
        formality="smart_casual",
        season="summer",
        fabric_pred={"primary_fabric": "linen"},
        fabric_confidence=0.85,
        quality_scores={},
        quality_confidence=0.8,
        care_guidance={},
        embedding=[0.1] * 768,
    )
    outfits = OutfitEngine().generate_outfits(
        deep_result=deep,
        source_embedding=emb,
        wardrobe_garments=[wardrobe_trouser],
        context={"season": "summer"},
    )
    assert any(o["title"].startswith("Wardrobe Match:") for o in outfits)


def test_outfit_ranker_backend_selection_and_trained_artifact(tmp_path: Path) -> None:
    assert isinstance(_build_outfit_ranker(Settings(outfit_ranker_backend="learned")), LearnedOutfitCompatibilityRanker)
    assert isinstance(_build_outfit_ranker(Settings(outfit_ranker_backend="stub")), StubOutfitCompatibilityRanker)

    with pytest.raises(FileNotFoundError, match="OUTFIT_RANKER_PATH"):
        _build_outfit_ranker(Settings(outfit_ranker_backend="learned", outfit_ranker_path=str(tmp_path / "missing.json")))

    from train.ranker_trainer import RankerTrainConfig, train_outfit_ranker

    pairs_csv = Path(__file__).resolve().parents[2] / "ml" / "eval" / "gold" / "outfit_pairs.csv"
    artifact = tmp_path / "outfit_ranker.json"
    train_outfit_ranker(pairs_csv, artifact, config=RankerTrainConfig(epochs=40))

    engine = OutfitEngine(settings=Settings(outfit_ranker_backend="learned", outfit_ranker_path=str(artifact)))
    assert isinstance(engine.ranker, LearnedOutfitCompatibilityRanker)
    assert engine.ranker.model_source == "learned_pairwise_ranker_v1"

    outfits = engine.generate_outfits(
        deep_result=_sample_deep_result("kurta", "khadi"),
        source_embedding=[0.1] * 768,
        wardrobe_garments=[],
        context={"occasion": "smart_casual", "season": "summer"},
    )
    assert len(outfits) == 3
    assert all(0.05 <= o["score"] <= 0.99 for o in outfits)
