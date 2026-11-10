"""Tests for fast-pass ONNX export, parity check, CPU latency benchmark, and inference."""

from __future__ import annotations

import io
import math
from pathlib import Path

from drape_ml import EMBEDDING_DIM, OnnxFastPassRunner, benchmark_onnx_cpu, export_fast_pass_to_onnx
from eval.run_eval import DEFAULT_GOLD_DIR, evaluate_gold_set
from PIL import Image


def test_onnx_export_parity_benchmark_and_eval(tmp_path: Path) -> None:
    onnx_out = tmp_path / "fast_pass.onnx"
    exported_path, max_diff = export_fast_pass_to_onnx(onnx_out, backbone_id="fast-conv-edge-v1", opset_version=18)
    assert exported_path.is_file()
    assert max_diff < 1e-4

    bench = benchmark_onnx_cpu(
        exported_path,
        backbone_id="fast-conv-edge-v1",
        max_abs_parity_diff=max_diff,
        warmup_runs=2,
        benchmark_runs=5,
    )
    assert bench.file_size_mb > 0.1
    assert bench.p50_latency_ms > 0.0
    assert bench.p95_latency_ms >= bench.p50_latency_ms
    assert bench.license_spdx == "MIT"

    buf = io.BytesIO()
    Image.new("RGB", (240, 320), (36, 56, 108)).save(buf, format="JPEG")
    attrs, fabric, emb = OnnxFastPassRunner(exported_path).predict(buf.getvalue())
    assert 0.0 <= attrs.confidence <= 1.0
    assert fabric
    assert len(emb) == EMBEDDING_DIM == 768
    assert abs(math.sqrt(sum(v * v for v in emb)) - 1.0) < 1e-3

    # Also verify eval harness supports backend="onnx"
    eval_rep = evaluate_gold_set(DEFAULT_GOLD_DIR, backend="onnx", onnx_path=exported_path)
    assert eval_rep["backend"] == "onnx"
    assert eval_rep["evaluated_samples"] == 5
