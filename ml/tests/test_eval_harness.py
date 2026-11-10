"""Tests for gold-set eval harness (accuracy, per-class, ECE, slices) and outfit-quality eval."""

from __future__ import annotations

from eval.metrics import compute_classification_metrics, compute_ece, compute_outfit_ranker_metrics
from eval.outfit_eval import DEFAULT_PAIRS_CSV, evaluate_outfit_pairs
from eval.run_eval import DEFAULT_GOLD_DIR, evaluate_gold_set


def test_metrics_ece_and_per_class() -> None:
    cls_metrics = compute_classification_metrics(
        ["kurta", "kurta", "saree", "shirt"],
        ["kurta", "shirt", "saree", "shirt"],
    )
    assert cls_metrics["accuracy"] == 0.75
    assert cls_metrics["per_class"]["kurta"]["recall"] == 0.5
    assert cls_metrics["per_class"]["saree"]["f1"] == 1.0

    ece = compute_ece([0.9, 0.9, 0.2, 0.2], [True, False, False, False], n_bins=5)
    assert 0.0 <= ece["ece"] <= 1.0

    outfit_m = compute_outfit_ranker_metrics([1, 1, 0, 0], [0.91, 0.85, 0.62, 0.55], threshold=0.78)
    assert outfit_m["agreement_accuracy"] == 1.0
    assert outfit_m["roc_auc"] == 1.0
    assert outfit_m["score_separation"] > 0.25


def test_gold_set_eval_harness_runs_end_to_end() -> None:
    assert (DEFAULT_GOLD_DIR / "labels.csv").is_file()
    report = evaluate_gold_set(DEFAULT_GOLD_DIR, backend="stub", use_notes_hint=True)
    assert report["evaluated_samples"] == 5
    assert "garment_classification" in report
    assert "calibration" in report["garment_classification"]
    assert "ece" in report["garment_classification"]["calibration"]
    assert "per_class" in report["garment_classification"]
    assert "quality_regression" in report
    assert "south_asian" in report["slices"]["cultural_category"]
    assert "global" in report["slices"]["cultural_category"]
    assert isinstance(report["failure_cases"], list)


def test_outfit_quality_eval_agrees_with_sample_ratings() -> None:
    assert DEFAULT_PAIRS_CSV.is_file()
    report = evaluate_outfit_pairs(DEFAULT_PAIRS_CSV, threshold=0.78)
    metrics = report["metrics"]
    assert metrics["total"] == 8
    assert metrics["agreement_accuracy"] >= 0.875
    assert metrics["roc_auc"] == 1.0
    assert metrics["score_separation"] > 0.20
