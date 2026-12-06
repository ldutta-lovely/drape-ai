"""Tests for pairwise outfit feature extraction, ranker training, calibration, and outfit_eval."""

from __future__ import annotations

from pathlib import Path

from drape_ml import (
    FEATURE_NAMES,
    AttributePrediction,
    ColorPrediction,
    FabricPrediction,
    LearnedOutfitCompatibilityRanker,
    extract_outfit_pair_features,
)
from eval.outfit_eval import DEFAULT_PAIRS_CSV, evaluate_outfit_pairs
from train.ranker_trainer import RankerTrainConfig, train_outfit_ranker


def test_pairwise_features_capture_slot_season_and_cultural_clashes() -> None:
    src_attrs = AttributePrediction(
        garment_type="kurta",
        cultural_category="south_asian",
        colors=[ColorPrediction(name="Indigo Navy", hex="#243668", role="primary", confidence=0.9)],
        pattern="block_print",
        style="artisanal_heritage",
        formality="smart_casual",
        season="summer",
        confidence=0.9,
    )
    src_fab = FabricPrediction(primary_fabric="khadi", blend=[], texture_notes="", confidence=0.9)

    good_cand = {
        "id": "good-1",
        "garment_type": "churidar",
        "color": "Ivory Cream",
        "fabric": "cotton",
        "formality": "smart_casual",
        "season": "summer",
    }
    bad_cand = {
        "id": "bad-1",
        "garment_type": "t_shirt",
        "color": "Charcoal Black",
        "fabric": "wool",
        "formality": "casual",
        "season": "winter",
    }

    f_good, _ = extract_outfit_pair_features(src_attrs, src_fab, good_cand, context={"season": "summer"})
    f_bad, _ = extract_outfit_pair_features(src_attrs, src_fab, bad_cand, context={"season": "summer"})
    assert len(f_good) == len(FEATURE_NAMES) == 12

    idx = {name: i for i, name in enumerate(FEATURE_NAMES)}
    assert f_good[idx["slot_complementary"]] == 1.0
    assert f_bad[idx["slot_complementary"]] == 0.0
    assert f_good[idx["fabric_season_fit"]] > f_bad[idx["fabric_season_fit"]]

    ranker = LearnedOutfitCompatibilityRanker()
    s_good = ranker.score(src_attrs, src_fab, good_cand, context={"season": "summer"})
    s_bad = ranker.score(src_attrs, src_fab, bad_cand, context={"season": "summer"})
    assert s_good.compatibility_score > s_bad.compatibility_score + 0.30


def test_learned_ranker_training_and_held_out_outfit_eval(tmp_path: Path) -> None:
    # 1. Domain default learned ranker evaluated strictly on held-out test split
    default_eval = evaluate_outfit_pairs(DEFAULT_PAIRS_CSV, backend="learned")
    assert default_eval["backend"] == "learned"
    assert default_eval["test"]["metrics"]["roc_auc"] >= 0.90
    assert default_eval["test"]["metrics"]["agreement_accuracy"] >= 0.875

    # 2. Train calibrated pairwise ranker on tune split -> export JSON -> evaluate on test split
    artifact_path = tmp_path / "outfit_ranker.json"
    train_report = train_outfit_ranker(
        DEFAULT_PAIRS_CSV,
        artifact_path,
        config=RankerTrainConfig(hidden_dim=0, epochs=120, lr=0.05, seed=42),
    )
    assert artifact_path.is_file()
    assert train_report["train_count"] == 8
    assert train_report["test_count"] == 8
    assert train_report["test_metrics"]["roc_auc"] >= 0.95

    trained_eval = evaluate_outfit_pairs(
        DEFAULT_PAIRS_CSV,
        backend="learned",
        ranker_path=artifact_path,
    )
    assert trained_eval["test"]["metrics"]["roc_auc"] >= 0.95
    assert trained_eval["test"]["metrics"]["agreement_accuracy"] >= 0.875

    # 3. Also verify non-linear hidden_dim=16 MLP export & loading works cleanly
    mlp_path = tmp_path / "outfit_ranker_mlp.json"
    mlp_report = train_outfit_ranker(
        DEFAULT_PAIRS_CSV,
        mlp_path,
        config=RankerTrainConfig(hidden_dim=16, epochs=80, lr=0.03, seed=42),
    )
    assert mlp_path.is_file()
    assert mlp_report["train_metrics"]["roc_auc"] >= 0.95
