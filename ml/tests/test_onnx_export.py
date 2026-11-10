"""Tests for pretrained MobileNetV2 ONNX FP32 export, INT8 quantization, CPU benchmark, and parity."""

from __future__ import annotations

import io
import math
from pathlib import Path

import pytest
from drape_ml import (
    DEFAULT_FAST_PASS_BACKBONE,
    EMBEDDING_DIM,
    OnnxFastPassRunner,
    benchmark_onnx_cpu,
    export_fast_pass_to_onnx,
    quantize_fast_pass_onnx,
)
from eval.benchmark_onnx import run_export_and_benchmark
from eval.run_eval import DEFAULT_GOLD_DIR, evaluate_gold_set
from PIL import Image


def _sample_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (240, 320), (36, 56, 108)).save(buf, format="JPEG")
    return buf.getvalue()


def test_legacy_edge_cnn_export_and_quantization(tmp_path: Path) -> None:
    onnx_out = tmp_path / "edge_fp32.onnx"
    exported_path, max_diff = export_fast_pass_to_onnx(onnx_out, backbone_id="fast-conv-edge-v1", opset_version=18)
    assert exported_path.is_file()
    assert max_diff < 1e-4

    quant_out = tmp_path / "edge_int8.onnx"
    q_report = quantize_fast_pass_onnx(exported_path, quant_out, mode="static_per_channel")
    assert quant_out.is_file()
    assert q_report.quantized_size_mb < q_report.fp32_size_mb

    bench = benchmark_onnx_cpu(
        quant_out,
        backbone_id="fast-conv-edge-v1",
        max_abs_parity_diff=q_report.max_abs_logit_diff,
        warmup_runs=1,
        benchmark_runs=3,
    )
    assert bench.p50_latency_ms > 0.0

    attrs, fabric, emb = OnnxFastPassRunner(quant_out).predict(_sample_jpeg_bytes())
    assert 0.0 <= attrs.confidence <= 1.0
    assert fabric
    assert len(emb) == EMBEDDING_DIM == 768
    assert abs(math.sqrt(sum(v * v for v in emb)) - 1.0) < 1e-3

    eval_rep = evaluate_gold_set(DEFAULT_GOLD_DIR, backend="onnx", onnx_path=quant_out)
    assert eval_rep["backend"] == "onnx"
    assert eval_rep["evaluated_samples"] == 5


def test_pretrained_mobilenet_v2_export_quantize_and_benchmark(tmp_path: Path) -> None:
    try:
        from transformers import AutoModel

        AutoModel.from_pretrained(DEFAULT_FAST_PASS_BACKBONE, local_files_only=True)
    except Exception:
        pytest.skip("Pretrained google/mobilenet_v2_1.0_224 not cached locally offline.")

    out_onnx = tmp_path / "mobilenet_fast_pass.onnx"
    report = run_export_and_benchmark(
        output_path=out_onnx,
        backbone_id=DEFAULT_FAST_PASS_BACKBONE,
        warmup_runs=1,
        benchmark_runs=3,
        quantize=True,
        quant_mode="static_per_channel",
        gold_dir=DEFAULT_GOLD_DIR,
    )
    assert report["backbone_id"] == "google/mobilenet_v2_1.0_224"
    assert report["fp32"]["license_spdx"] == "Apache-2.0"
    assert report["fp32"]["max_abs_parity_diff"] < 1e-3
    assert "int8" in report
    q = report["int8"]["quantization"]
    assert q["quantized_size_mb"] < q["fp32_size_mb"] * 0.5
    assert q["mean_embedding_cosine"] >= 0.80
    assert report["int8_gold_accuracy"]["garment_accuracy"] == report["fp32_gold_accuracy"]["garment_accuracy"]
