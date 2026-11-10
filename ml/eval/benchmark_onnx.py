"""Export pretrained fast-pass model to ONNX, INT8-quantize it, benchmark CPU latency, and measure accuracy impact."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from drape_ml.datasets import DEFAULT_FAST_PASS_BACKBONE
from drape_ml.fast_pass_onnx import (
    benchmark_onnx_cpu,
    export_fast_pass_to_onnx,
    quantize_fast_pass_onnx,
)

from eval.run_eval import DEFAULT_GOLD_DIR, evaluate_gold_set

DEFAULT_ONNX_OUT = Path(__file__).resolve().parents[1] / "checkpoints" / "fast_pass.onnx"


def _load_calibration_images(gold_dir: Path) -> list[bytes]:
    img_dir = gold_dir / "images"
    if not img_dir.is_dir():
        return []
    return [
        p.read_bytes()
        for p in sorted(img_dir.iterdir())
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    ]


def run_export_and_benchmark(
    output_path: Path = DEFAULT_ONNX_OUT,
    *,
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
    allow_non_commercial: bool = False,
    opset_version: int = 18,
    warmup_runs: int = 5,
    benchmark_runs: int = 25,
    quantize: bool = True,
    quant_mode: Literal["static_per_channel", "dynamic"] = "static_per_channel",
    gold_dir: Path = DEFAULT_GOLD_DIR,
) -> dict:
    onnx_file, max_diff = export_fast_pass_to_onnx(
        output_path,
        backbone_id=backbone_id,
        allow_non_commercial=allow_non_commercial,
        opset_version=opset_version,
    )
    fp32_bench = benchmark_onnx_cpu(
        onnx_file,
        backbone_id=backbone_id,
        opset_version=opset_version,
        max_abs_parity_diff=max_diff,
        warmup_runs=warmup_runs,
        benchmark_runs=benchmark_runs,
    )
    payload: dict = {
        "backbone_id": backbone_id,
        "fp32": asdict(fp32_bench),
        "head_status": (
            "Backbone weights are pretrained ImageNet-1k; linear DrapeAI classification heads "
            "remain randomly initialized until Stage B custom-data fine-tuning."
        ),
        "mobile_export_notes": {
            "ios_coreml": "Convert exported PyTorch/ONNX model via coremltools (ct.convert(..., convert_to='mlprogram', compute_precision=ct.precision.FLOAT16)) for Apple Neural Engine.",
            "android_tflite": "Convert exported PyTorch/ONNX via ai-edge-torch or onnx2tf with int8/fp16 quantization for NNAPI / GPU delegate.",
        },
    }

    if (gold_dir / "labels.csv").is_file():
        fp32_eval = evaluate_gold_set(gold_dir, backend="onnx", onnx_path=onnx_file)
        payload["fp32_gold_accuracy"] = {
            "garment_accuracy": fp32_eval["garment_classification"]["accuracy"],
            "fabric_accuracy": fp32_eval["fabric_classification"]["accuracy"],
            "garment_ece": fp32_eval["garment_classification"]["calibration"]["ece"],
        }

    if quantize:
        quant_path = output_path.with_name(f"{output_path.stem}_int8{output_path.suffix}")
        cal_images = _load_calibration_images(gold_dir)
        q_report = quantize_fast_pass_onnx(
            onnx_file,
            quant_path,
            mode=quant_mode,
            calibration_images=cal_images,
        )
        q_bench = benchmark_onnx_cpu(
            quant_path,
            backbone_id=backbone_id,
            opset_version=opset_version,
            max_abs_parity_diff=q_report.max_abs_logit_diff,
            warmup_runs=warmup_runs,
            benchmark_runs=benchmark_runs,
        )
        speedup_p50 = round(fp32_bench.p50_latency_ms / max(q_bench.p50_latency_ms, 0.01), 2)
        payload["int8"] = {
            **asdict(q_bench),
            "quantization": asdict(q_report),
            "p50_speedup_vs_fp32": speedup_p50,
        }
        if (gold_dir / "labels.csv").is_file() and "fp32_gold_accuracy" in payload:
            int8_eval = evaluate_gold_set(gold_dir, backend="onnx", onnx_path=quant_path)
            payload["int8_gold_accuracy"] = {
                "garment_accuracy": int8_eval["garment_classification"]["accuracy"],
                "fabric_accuracy": int8_eval["fabric_classification"]["accuracy"],
                "garment_ece": int8_eval["garment_classification"]["calibration"]["ece"],
                "garment_acc_delta_vs_fp32": round(
                    int8_eval["garment_classification"]["accuracy"] - payload["fp32_gold_accuracy"]["garment_accuracy"],
                    4,
                ),
                "fabric_acc_delta_vs_fp32": round(
                    int8_eval["fabric_classification"]["accuracy"] - payload["fp32_gold_accuracy"]["fabric_accuracy"],
                    4,
                ),
            }

    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DrapeAI fast-pass model to ONNX, quantize INT8, and benchmark on CPU.")
    parser.add_argument("--output", type=Path, default=DEFAULT_ONNX_OUT)
    parser.add_argument("--backbone", default=DEFAULT_FAST_PASS_BACKBONE)
    parser.add_argument("--allow-non-commercial", action="store_true")
    parser.add_argument("--opset", type=int, default=18)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--runs", type=int, default=25)
    parser.add_argument("--no-quantize", action="store_true")
    parser.add_argument("--quant-mode", choices=["static_per_channel", "dynamic"], default="static_per_channel")
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    args = parser.parse_args()

    result = run_export_and_benchmark(
        output_path=args.output,
        backbone_id=args.backbone,
        allow_non_commercial=args.allow_non_commercial,
        opset_version=args.opset,
        warmup_runs=args.warmup,
        benchmark_runs=args.runs,
        quantize=not args.no_quantize,
        quant_mode=args.quant_mode,
        gold_dir=args.gold_dir,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
