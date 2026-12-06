"""End-to-end Phase 3 Stage B training, calibration, slice-fairness, and ONNX export CLI."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from drape_ml.datasets import DEFAULT_COMMERCIAL_DATASET, DEFAULT_FAST_PASS_BACKBONE
from drape_ml.fast_pass_onnx import (
    export_fast_pass_to_onnx,
    load_fast_pass_checkpoint,
    quantize_fast_pass_onnx,
)

from train.calibration import fit_temperature_scaling, save_calibration_report
from train.dataset import load_garment_samples, split_samples_grouped_stratified
from train.reporting import (
    PromotionGateConfig,
    check_promotion_gate,
    evaluate_model_on_samples,
    promotion_gate_to_dict,
)
from train.trainer import (
    StageBTrainConfig,
    collect_logits_and_targets,
    train_fast_pass_model,
)


def run_stage_b_pipeline(
    *,
    csv_path: Path,
    output_dir: Path,
    image_root: Path | None = None,
    dataset_name: str = DEFAULT_COMMERCIAL_DATASET,
    train_config: StageBTrainConfig | None = None,
    gate_config: PromotionGateConfig | None = None,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    export_onnx: bool = True,
    quantize_onnx: bool = True,
) -> dict[str, Any]:
    """Run full Stage B workflow: split -> train -> calibrate -> test slices -> ONNX/INT8 -> gate."""
    cfg = train_config or StageBTrainConfig()
    samples = load_garment_samples(
        csv_path,
        image_root=image_root,
        dataset_name=dataset_name,
        allow_non_commercial=cfg.allow_non_commercial,
    )
    splits = split_samples_grouped_stratified(
        samples,
        val_ratio=val_ratio,
        test_ratio=test_ratio,
        seed=cfg.seed,
    )

    train_res = train_fast_pass_model(
        splits.train,
        splits.val,
        output_dir,
        config=cfg,
    )

    best_model, _ = load_fast_pass_checkpoint(
        train_res.checkpoint_path,
        allow_non_commercial=cfg.allow_non_commercial,
        device=cfg.device,
    )

    val_logits, val_targets, _ = collect_logits_and_targets(
        best_model,
        splits.val,
        image_size=cfg.image_size,
        batch_size=cfg.batch_size,
        device=cfg.device,
    )
    cal_report = fit_temperature_scaling(val_logits, val_targets)
    calibration_path = save_calibration_report(cal_report, output_dir / "calibration.json")

    test_logits, _, _ = collect_logits_and_targets(
        best_model,
        splits.test,
        image_size=cfg.image_size,
        batch_size=cfg.batch_size,
        device=cfg.device,
    )
    test_eval_uncalibrated = evaluate_model_on_samples(test_logits, splits.test, temperatures=None)
    test_eval_calibrated = evaluate_model_on_samples(
        test_logits,
        splits.test,
        temperatures=cal_report.temperatures,
    )
    gate_result = check_promotion_gate(test_eval_calibrated, gate_config)

    onnx_summary: dict[str, Any] | None = None
    if export_onnx:
        fp32_path = output_dir / "fast_pass_stage_b.onnx"
        _, max_diff = export_fast_pass_to_onnx(
            fp32_path,
            backbone_id=cfg.backbone_id,
            allow_non_commercial=cfg.allow_non_commercial,
            image_size=cfg.image_size,
            model=best_model.cpu(),
        )
        onnx_summary = {
            "fp32_onnx_path": str(fp32_path),
            "fp32_max_abs_parity_diff": round(max_diff, 7),
        }
        if quantize_onnx:
            int8_path = output_dir / "fast_pass_stage_b_int8.onnx"
            cal_images = [s.image_path.read_bytes() for s in splits.val[:24]]
            q_report = quantize_fast_pass_onnx(
                fp32_path,
                int8_path,
                mode="static_per_channel",
                calibration_images=cal_images,
                image_size=cfg.image_size,
            )
            onnx_summary["int8_quantization"] = asdict(q_report)

    report: dict[str, Any] = {
        "backbone_id": cfg.backbone_id,
        "dataset_name": dataset_name,
        "split_summary": {
            "split_source": splits.split_source,
            "train_count": len(splits.train),
            "val_count": len(splits.val),
            "test_count": len(splits.test),
        },
        "training": {
            "checkpoint_path": str(train_res.checkpoint_path),
            "history_path": str(train_res.history_path),
            "best_epoch": train_res.best_epoch,
            "best_val_composite_score": train_res.best_val_score,
        },
        "calibration": {
            "calibration_path": str(calibration_path),
            "temperatures": cal_report.temperatures,
            "heads": {k: asdict(v) for k, v in cal_report.heads.items()},
        },
        "test_eval_uncalibrated": test_eval_uncalibrated,
        "test_eval_calibrated": test_eval_calibrated,
        "promotion_gate": promotion_gate_to_dict(gate_result),
        "onnx": onnx_summary,
    }
    report_path = output_dir / "training_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DrapeAI Phase 3 Stage B training & calibration pipeline.")
    parser.add_argument("--csv", type=Path, required=True, help="Path to garment annotation CSV.")
    parser.add_argument("--image-root", type=Path, default=None, help="Root folder for relative image paths.")
    parser.add_argument("--output-dir", type=Path, default=Path("checkpoints/stage_b"))
    parser.add_argument("--dataset-name", default=DEFAULT_COMMERCIAL_DATASET)
    parser.add_argument("--backbone", default=DEFAULT_FAST_PASS_BACKBONE)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--freeze-backbone-epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--backbone-lr", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--no-class-weights", action="store_true")
    parser.add_argument("--no-export-onnx", action="store_true")
    parser.add_argument("--no-quantize", action="store_true")
    parser.add_argument("--enable-wandb", action="store_true")
    parser.add_argument("--allow-non-commercial", action="store_true")
    parser.add_argument("--enforce-gate", action="store_true", help="Exit non-zero if promotion gate fails.")
    args = parser.parse_args()

    cfg = StageBTrainConfig(
        backbone_id=args.backbone,
        allow_non_commercial=args.allow_non_commercial,
        epochs=args.epochs,
        freeze_backbone_epochs=args.freeze_backbone_epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        backbone_lr=args.backbone_lr,
        use_class_weights=not args.no_class_weights,
        seed=args.seed,
        device=args.device,
        enable_wandb=args.enable_wandb,
    )
    report = run_stage_b_pipeline(
        csv_path=args.csv,
        image_root=args.image_root,
        output_dir=args.output_dir,
        dataset_name=args.dataset_name,
        train_config=cfg,
        export_onnx=not args.no_export_onnx,
        quantize_onnx=not args.no_quantize,
    )
    print(json.dumps(report, indent=2))
    if args.enforce_gate and not report["promotion_gate"]["passed"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
