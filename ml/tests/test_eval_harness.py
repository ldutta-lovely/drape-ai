"""Tests for gold-set eval harness, VLM side-by-side baseline, and non-circular outfit-quality eval."""

from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace

from eval.metrics import (
    compute_classification_metrics,
    compute_ece,
    compute_outfit_ranker_metrics,
    select_threshold_on_tune,
)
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

    best_t = select_threshold_on_tune([1, 1, 0, 0], [0.91, 0.85, 0.62, 0.55])
    assert 0.62 < best_t < 0.85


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


def test_gold_set_eval_vlm_side_by_side_comparison() -> None:
    class _FakeVLM:
        provider_name = "fake-vlm"

        async def analyze_fast(self, primary_image_bytes: bytes, mime_type: str, context=None):  # type: ignore[no-untyped-def]
            return SimpleNamespace(garment_type="kurta", rough_fabric="khadi", confidence=0.88)

        async def analyze_deep(self, **kwargs):  # type: ignore[no-untyped-def]
            return SimpleNamespace(
                garment_type="kurta",
                primary_fabric="khadi",
                fabric_confidence=0.84,
                quality=SimpleNamespace(overall_score=4.2),
                provider="fake-vlm",
            )

    comp = evaluate_gold_set(DEFAULT_GOLD_DIR, backend="compare", vlm_client=_FakeVLM())
    assert comp["mode"] == "stub_vs_vlm_side_by_side"
    assert comp["vlm_backend"] == "vlm:fake-vlm"
    summary = comp["side_by_side_summary"]
    assert "stub" in summary and "vlm" in summary and "vlm_minus_stub" in summary
    assert len(comp["per_item_comparison"]) == 5
    assert comp["per_item_comparison"][0]["vlm"]["garment_pred"] == "kurta"


def test_outfit_quality_eval_non_circular_tune_and_test_splits(tmp_path: Path) -> None:
    assert DEFAULT_PAIRS_CSV.is_file()
    report = evaluate_outfit_pairs(DEFAULT_PAIRS_CSV)
    assert report["split_source"] == "explicit_csv_split_column"
    assert report["selection_method"] == "tune_only_grid_midpoint"

    tune = report["tune"]["metrics"]
    test = report["test"]["metrics"]
    assert tune["total"] == 8
    assert test["total"] == 8
    assert tune["agreement_accuracy"] >= 0.875
    assert test["agreement_accuracy"] >= 0.875
    assert test["roc_auc"] >= 0.90
    assert test["score_separation"] > 0.15

    # Prove non-circularity: flipping every test label/score must NOT alter threshold_selected_on_tune.
    with DEFAULT_PAIRS_CSV.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    mutated_csv = tmp_path / "mutated_pairs.csv"
    with mutated_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for r in rows:
            r_copy = dict(r)
            if r_copy["split"] == "test":
                r_copy["human_rating"] = "bad" if r_copy["human_rating"] == "good" else "good"
                r_copy["base_color_harmony"] = "0.20"
            writer.writerow(r_copy)

    mutated_report = evaluate_outfit_pairs(mutated_csv)
    assert mutated_report["threshold_selected_on_tune"] == report["threshold_selected_on_tune"]
