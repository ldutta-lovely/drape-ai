"""Export fast-pass model to ONNX and benchmark CPU inference latency."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from drape_ml.fast_pass_onnx import benchmark_onnx_cpu, export_fast_pass_to_onnx

DEFAULT_ONNX_OUT = Path(__file__).resolve().parents[1] / "checkpoints" / "fast_pass.onnx"


def run_export_and_benchmark(
    output_path: Path = DEFAULT_ONNX_OUT,
    *,
    backbone_id: str = "fast-conv-edge-v1",
    allow_non_commercial: bool = False,
    opset_version: int = 18,
    warmup_runs: int = 5,
    benchmark_runs: int = 25,
) -> dict:
    onnx_file, max_diff = export_fast_pass_to_onnx(
        output_path,
        backbone_id=backbone_id,
        allow_non_commercial=allow_non_commercial,
        opset_version=opset_version,
    )
    report = benchmark_onnx_cpu(
        onnx_file,
        backbone_id=backbone_id,
        opset_version=opset_version,
        max_abs_parity_diff=max_diff,
        warmup_runs=warmup_runs,
        benchmark_runs=benchmark_runs,
    )
    payload = asdict(report)
    payload["mobile_export_notes"] = {
        "ios_coreml": "Convert exported PyTorch/ONNX model via coremltools (ct.convert(..., convert_to='mlprogram', compute_precision=ct.precision.FLOAT16)) for Apple Neural Engine.",
        "android_tflite": "Convert exported PyTorch/ONNX via ai-edge-torch or onnx2tf with int8/fp16 quantization for NNAPI / GPU delegate.",
    }
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DrapeAI fast-pass model to ONNX and benchmark on CPU.")
    parser.add_argument("--output", type=Path, default=DEFAULT_ONNX_OUT)
    parser.add_argument("--backbone", default="fast-conv-edge-v1")
    parser.add_argument("--allow-non-commercial", action="store_true")
    parser.add_argument("--opset", type=int, default=18)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--runs", type=int, default=25)
    args = parser.parse_args()

    result = run_export_and_benchmark(
        output_path=args.output,
        backbone_id=args.backbone,
        allow_non_commercial=args.allow_non_commercial,
        opset_version=args.opset,
        warmup_runs=args.warmup,
        benchmark_runs=args.runs,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
