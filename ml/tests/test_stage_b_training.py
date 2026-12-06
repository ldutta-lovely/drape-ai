"""Tests for Phase 3 Stage B dataset loading, grouped splitting, training, calibration, and slice gates."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
import pytest
from drape_ml import NonCommercialLicenseError, OnnxFastPassRunner
from PIL import Image, ImageDraw
from train.calibration import apply_temperatures_to_logits, fit_temperature_scaling
from train.dataset import (
    IGNORE_INDEX,
    compute_head_class_weights,
    load_garment_samples,
    split_samples_grouped_stratified,
)
from train.reporting import (
    PromotionGateConfig,
    check_promotion_gate,
    evaluate_model_on_samples,
)
from train.run_train import run_stage_b_pipeline
from train.trainer import StageBTrainConfig


def _write_textured_sample(path: Path, *, kind: str, seed: int) -> None:
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (96, 96), (230, 230, 230))
    draw = ImageDraw.Draw(img)
    if kind == "kurta":
        # Vertical indigo garment silhouette with block dots
        draw.rectangle([24, 10, 72, 86], fill=(28, 52, 110))
        for y in range(18, 82, 12):
            for x in range(30, 68, 12):
                draw.ellipse([x, y, x + 4, y + 4], fill=(220, 190, 110))
    else:
        # Horizontal crimson saree with gold border stripes
        draw.rectangle([10, 22, 86, 74], fill=(165, 32, 48))
        draw.rectangle([10, 62, 86, 74], fill=(215, 175, 55))
    arr = np.asarray(img, dtype=np.int16) + rng.integers(-6, 7, size=(96, 96, 3))
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path, format="JPEG")


def _build_synthetic_stage_b_dataset(root: Path, n_per_class: int = 8) -> Path:
    rows: list[dict[str, str]] = []
    lightings = ["daylight_diffuse", "indoor_warm", "indoor_cool", "low_light"]
    msts = ["na_flat_lay", "mst_1_3", "mst_4_6", "mst_7_10"]

    for i in range(n_per_class):
        k_rel = f"images/kurta_{i:02d}.jpg"
        _write_textured_sample(root / k_rel, kind="kurta", seed=100 + i)
        rows.append(
            {
                "item_id": f"k_{i:02d}",
                "primary_image_path": k_rel,
                "garment_type": "kurta",
                "cultural_category": "south_asian",
                "primary_fabric": "khadi",
                "pattern": "block_print",
                "formality": "smart_casual",
                "season": "summer",
                "garment_region": "gujarat",
                "lighting_condition": lightings[i % len(lightings)],
                "background_type": "neutral_flat",
                "monk_skin_tone_bin": msts[i % len(msts)],
                "consent_release_id": f"rel_k_{i // 2}",
            }
        )

        s_rel = f"images/saree_{i:02d}.jpg"
        _write_textured_sample(root / s_rel, kind="saree", seed=200 + i)
        rows.append(
            {
                "item_id": f"s_{i:02d}",
                "primary_image_path": s_rel,
                "garment_type": "saree",
                "cultural_category": "south_asian",
                "primary_fabric": "banarasi",
                "pattern": "brocade",
                "formality": "festive",
                "season": "winter",
                "garment_region": "banaras",
                "lighting_condition": lightings[i % len(lightings)],
                "background_type": "worn_indoor",
                "monk_skin_tone_bin": msts[(i + 1) % len(msts)],
                "consent_release_id": f"rel_s_{i // 2}",
            }
        )

    csv_path = root / "annotations.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return csv_path


def test_dataset_loader_license_guard_and_grouped_split(tmp_path: Path) -> None:
    csv_path = _build_synthetic_stage_b_dataset(tmp_path, n_per_class=6)

    with pytest.raises(NonCommercialLicenseError):
        load_garment_samples(csv_path, dataset_name="deepfashion2", allow_non_commercial=False)

    samples = load_garment_samples(csv_path)
    assert len(samples) == 12
    splits = split_samples_grouped_stratified(samples, val_ratio=0.2, test_ratio=0.2, seed=7)
    assert splits.train and splits.val and splits.test

    g_tr = {s.group_id for s in splits.train}
    g_va = {s.group_id for s in splits.val}
    g_te = {s.group_id for s in splits.test}
    assert not (g_tr & g_va)
    assert not (g_tr & g_te)
    assert not (g_va & g_te)

    weights = compute_head_class_weights(splits.train, "garment")
    assert len(weights) > 10
    assert all(w > 0.0 for w in weights)


def test_temperature_scaling_improves_overconfident_nll() -> None:
    rng = np.random.default_rng(11)
    n_samples = 60
    garment_logits = np.full((n_samples, 22), -5.0, dtype=np.float32)
    garment_targets = np.zeros(n_samples, dtype=np.int64)
    for i in range(n_samples):
        true_cls = i % 2
        garment_targets[i] = true_cls
        # Deliberately overconfident (high logit magnitude) with ~20% label noise
        pred_cls = true_cls if rng.random() > 0.2 else (1 - true_cls)
        garment_logits[i, pred_cls] = 8.0

    logits_by_head = {
        "garment": garment_logits,
        "pattern": np.zeros((n_samples, 12), dtype=np.float32),
        "formality": np.zeros((n_samples, 5), dtype=np.float32),
        "season": np.zeros((n_samples, 5), dtype=np.float32),
        "fabric": np.zeros((n_samples, 22), dtype=np.float32),
    }
    targets_by_head = {
        "garment": garment_targets,
        "pattern": np.full(n_samples, IGNORE_INDEX, dtype=np.int64),
        "formality": np.full(n_samples, IGNORE_INDEX, dtype=np.int64),
        "season": np.full(n_samples, IGNORE_INDEX, dtype=np.int64),
        "fabric": np.full(n_samples, IGNORE_INDEX, dtype=np.int64),
    }

    report = fit_temperature_scaling(logits_by_head, targets_by_head)
    g_cal = report.heads["garment"]
    assert g_cal.temperature > 1.2
    assert g_cal.nll_after < g_cal.nll_before
    assert g_cal.ece_after <= g_cal.ece_before

    scaled = apply_temperatures_to_logits(logits_by_head, report.temperatures)
    assert np.allclose(scaled["garment"], garment_logits / g_cal.temperature, atol=1e-4)


def test_slice_reporting_and_promotion_gate(tmp_path: Path) -> None:
    csv_path = _build_synthetic_stage_b_dataset(tmp_path, n_per_class=6)
    samples = load_garment_samples(csv_path)
    n = len(samples)

    logits_by_head = {
        "garment": np.full((n, 22), -4.0, dtype=np.float32),
        "pattern": np.full((n, 12), -4.0, dtype=np.float32),
        "formality": np.full((n, 5), -4.0, dtype=np.float32),
        "season": np.full((n, 5), -4.0, dtype=np.float32),
        "fabric": np.full((n, 22), -4.0, dtype=np.float32),
    }
    for idx, sample in enumerate(samples):
        for head, arr in logits_by_head.items():
            t = sample.targets[head]
            arr[idx, t] = 4.0

    eval_rep = evaluate_model_on_samples(logits_by_head, samples, temperatures={"garment": 1.0, "fabric": 1.0}, min_slice_support=2)
    assert eval_rep["heads"]["garment"]["accuracy"] == 1.0
    assert eval_rep["fairness_summary"]["max_garment_accuracy_gap"] == 0.0

    passing = check_promotion_gate(
        eval_rep,
        PromotionGateConfig(baseline_garment_accuracy=0.5, baseline_fabric_accuracy=0.5),
    )
    assert passing.passed is True

    failing = check_promotion_gate(
        eval_rep,
        PromotionGateConfig(baseline_garment_accuracy=0.98, min_improvement_over_baseline=0.05),
    )
    assert failing.passed is False
    assert any("garment_lift_vs_baseline" in msg for msg in failing.failures)


def test_end_to_end_stage_b_training_calibration_and_onnx_export(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "artifacts"
    csv_path = _build_synthetic_stage_b_dataset(data_dir, n_per_class=8)

    cfg = StageBTrainConfig(
        backbone_id="fast-conv-edge-v1",
        image_size=96,
        epochs=4,
        freeze_backbone_epochs=1,
        batch_size=4,
        lr=2e-3,
        backbone_lr=5e-4,
        seed=42,
    )
    report = run_stage_b_pipeline(
        csv_path=csv_path,
        output_dir=out_dir,
        train_config=cfg,
        val_ratio=0.25,
        test_ratio=0.25,
        export_onnx=True,
        quantize_onnx=True,
    )

    assert (out_dir / "best_checkpoint.pt").is_file()
    assert (out_dir / "metrics_history.jsonl").is_file()
    assert (out_dir / "calibration.json").is_file()
    assert (out_dir / "training_report.json").is_file()
    assert (out_dir / "fast_pass_stage_b.onnx").is_file()
    assert (out_dir / "fast_pass_stage_b_int8.onnx").is_file()

    assert report["split_summary"]["train_count"] > 0
    assert report["split_summary"]["val_count"] > 0
    assert report["split_summary"]["test_count"] > 0
    assert report["onnx"]["fp32_max_abs_parity_diff"] < 1e-4

    runner = OnnxFastPassRunner(
        out_dir / "fast_pass_stage_b_int8.onnx",
        image_size=96,
        calibration_path=out_dir / "calibration.json",
    )
    sample_img = (data_dir / "images/kurta_00.jpg").read_bytes()
    attrs, fabric, emb = runner.predict(sample_img)
    assert 0.0 <= attrs.confidence <= 1.0
    assert fabric
    assert len(emb) == 768
    assert abs(math.sqrt(sum(v * v for v in emb)) - 1.0) < 1e-3
