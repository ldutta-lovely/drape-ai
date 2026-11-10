"""ONNX fast-pass multi-head garment architecture, exporter, and CPU runtime wrapper."""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from drape_ml.datasets import validate_backbone_license
from drape_ml.interfaces import AttributePrediction, ColorPrediction
from drape_ml.taxonomy import (
    EMBEDDING_DIM,
    FABRIC_TYPES,
    FORMALITY_LEVELS,
    GARMENT_TYPES,
    PATTERNS,
    SEASONS,
    classify_cultural_category,
)


def _preprocess_image_nchw(image_bytes: bytes, image_size: int = 224) -> np.ndarray:
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB").resize((image_size, image_size), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb, dtype=np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    normed = (arr - mean) / std
    nchw = np.transpose(normed, (2, 0, 1))[None, ...]
    return np.ascontiguousarray(nchw, dtype=np.float32)


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exps = np.exp(shifted)
    return exps / np.sum(exps)


def build_fast_pass_torch_model(
    backbone_id: str = "fast-conv-edge-v1",
    allow_non_commercial: bool = False,
) -> Any:
    """Build PyTorch multi-head fast-pass model using a commercially-licensed backbone."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    spec = validate_backbone_license(backbone_id, allow_non_commercial=allow_non_commercial)

    class _DepthwiseSepBlock(nn.Module):
        def __init__(self, in_c: int, out_c: int, stride: int = 1) -> None:
            super().__init__()
            self.dw = nn.Conv2d(in_c, in_c, kernel_size=3, stride=stride, padding=1, groups=in_c, bias=False)
            self.bn1 = nn.BatchNorm2d(in_c)
            self.pw = nn.Conv2d(in_c, out_c, kernel_size=1, bias=False)
            self.bn2 = nn.BatchNorm2d(out_c)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            x = F.relu6(self.bn1(self.dw(x)))
            x = F.relu6(self.bn2(self.pw(x)))
            return x

    class FastEdgeBackbone(nn.Module):
        def __init__(self, out_dim: int = EMBEDDING_DIM) -> None:
            super().__init__()
            self.stem = nn.Sequential(
                nn.Conv2d(3, 32, kernel_size=3, stride=2, padding=1, bias=False),
                nn.BatchNorm2d(32),
                nn.ReLU6(),
                _DepthwiseSepBlock(32, 64, stride=2),
                _DepthwiseSepBlock(64, 128, stride=2),
                _DepthwiseSepBlock(128, 192, stride=2),
                _DepthwiseSepBlock(192, 256, stride=2),
                nn.AdaptiveAvgPool2d(1),
            )
            self.proj = nn.Linear(256, out_dim)

        def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
            feat = self.stem(pixel_values).flatten(1)
            return self.proj(feat)

    class HFVisionBackboneAdapter(nn.Module):
        def __init__(self, hf_id: str, out_dim: int = EMBEDDING_DIM) -> None:
            super().__init__()
            from transformers import AutoModel, SiglipVisionModel

            if "siglip" in hf_id.lower():
                self.encoder = SiglipVisionModel.from_pretrained(hf_id)
            else:
                self.encoder = AutoModel.from_pretrained(hf_id)
            hidden = getattr(self.encoder.config, "hidden_size", spec.embedding_dim)
            self.proj = nn.Identity() if hidden == out_dim else nn.Linear(hidden, out_dim)

        def forward(self, pixel_values: torch.Tensor) -> torch.Tensor:
            out = self.encoder(pixel_values=pixel_values)
            if hasattr(out, "pooler_output") and out.pooler_output is not None:
                pooled = out.pooler_output
            else:
                pooled = out.last_hidden_state[:, 0]
            return self.proj(pooled)

    class FastPassMultiHeadNet(nn.Module):
        def __init__(self, encoder: nn.Module) -> None:
            super().__init__()
            self.encoder = encoder
            self.garment_head = nn.Linear(EMBEDDING_DIM, len(GARMENT_TYPES))
            self.pattern_head = nn.Linear(EMBEDDING_DIM, len(PATTERNS))
            self.formality_head = nn.Linear(EMBEDDING_DIM, len(FORMALITY_LEVELS))
            self.season_head = nn.Linear(EMBEDDING_DIM, len(SEASONS))
            self.fabric_head = nn.Linear(EMBEDDING_DIM, len(FABRIC_TYPES))

        def forward(self, pixel_values: torch.Tensor) -> tuple[torch.Tensor, ...]:
            emb = F.normalize(self.encoder(pixel_values), p=2, dim=-1)
            return (
                self.garment_head(emb),
                self.pattern_head(emb),
                self.formality_head(emb),
                self.season_head(emb),
                self.fabric_head(emb),
                emb,
            )

    if spec.family == "cnn":
        encoder: nn.Module = FastEdgeBackbone(EMBEDDING_DIM)
    else:
        encoder = HFVisionBackboneAdapter(backbone_id, EMBEDDING_DIM)

    net = FastPassMultiHeadNet(encoder)
    net.eval()
    return net


@dataclass(frozen=True)
class OnnxExportReport:
    onnx_path: str
    backbone_id: str
    license_spdx: str
    opset_version: int
    file_size_mb: float
    max_abs_parity_diff: float
    warmup_runs: int
    benchmark_runs: int
    mean_latency_ms: float
    p50_latency_ms: float
    p95_latency_ms: float
    min_latency_ms: float


def export_fast_pass_to_onnx(
    output_path: Path,
    *,
    backbone_id: str = "fast-conv-edge-v1",
    allow_non_commercial: bool = False,
    opset_version: int = 18,
    image_size: int = 224,
) -> tuple[Path, float]:
    """Export FastPassMultiHeadNet to ONNX and verify PyTorch vs ONNXRuntime parity."""
    import onnxruntime as ort
    import torch

    output_path.parent.mkdir(parents=True, exist_ok=True)
    model = build_fast_pass_torch_model(backbone_id=backbone_id, allow_non_commercial=allow_non_commercial)
    dummy = torch.randn(1, 3, image_size, image_size, dtype=torch.float32)

    with torch.no_grad():
        torch_outs = [o.cpu().numpy() for o in model(dummy)]

    output_names = ["garment_logits", "pattern_logits", "formality_logits", "season_logits", "fabric_logits", "embedding"]
    torch.onnx.export(
        model,
        (dummy,),
        str(output_path),
        input_names=["pixel_values"],
        output_names=output_names,
        dynamic_axes={"pixel_values": {0: "batch"}, **{name: {0: "batch"} for name in output_names}},
        opset_version=opset_version,
        do_constant_folding=True,
        dynamo=False,
    )

    sess = ort.InferenceSession(str(output_path), providers=["CPUExecutionProvider"])
    ort_outs = sess.run(None, {"pixel_values": dummy.numpy()})
    max_diff = max(float(np.max(np.abs(t - o))) for t, o in zip(torch_outs, ort_outs, strict=True))
    return output_path, max_diff


def benchmark_onnx_cpu(
    onnx_path: Path,
    *,
    backbone_id: str = "fast-conv-edge-v1",
    opset_version: int = 18,
    max_abs_parity_diff: float = 0.0,
    warmup_runs: int = 5,
    benchmark_runs: int = 25,
    image_size: int = 224,
) -> OnnxExportReport:
    """Measure CPU inference latency on ONNX Runtime."""
    import onnxruntime as ort

    spec = validate_backbone_license(backbone_id)
    sess_opts = ort.SessionOptions()
    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    sess = ort.InferenceSession(str(onnx_path), sess_options=sess_opts, providers=["CPUExecutionProvider"])
    sample_input = np.random.default_rng(42).normal(size=(1, 3, image_size, image_size)).astype(np.float32)

    for _ in range(warmup_runs):
        sess.run(None, {"pixel_values": sample_input})

    latencies_ms: list[float] = []
    for _ in range(benchmark_runs):
        t0 = time.perf_counter()
        sess.run(None, {"pixel_values": sample_input})
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    arr = np.asarray(latencies_ms, dtype=np.float64)
    size_mb = round(onnx_path.stat().st_size / (1024 * 1024), 3)
    return OnnxExportReport(
        onnx_path=str(onnx_path),
        backbone_id=backbone_id,
        license_spdx=spec.license_spdx,
        opset_version=opset_version,
        file_size_mb=size_mb,
        max_abs_parity_diff=round(max_abs_parity_diff, 7),
        warmup_runs=warmup_runs,
        benchmark_runs=benchmark_runs,
        mean_latency_ms=round(float(np.mean(arr)), 2),
        p50_latency_ms=round(float(np.percentile(arr, 50)), 2),
        p95_latency_ms=round(float(np.percentile(arr, 95)), 2),
        min_latency_ms=round(float(np.min(arr)), 2),
    )


class OnnxFastPassRunner:
    """CPU ONNX Runtime fast-pass predictor returning attributes + embedding."""

    def __init__(self, onnx_path: Path, image_size: int = 224) -> None:
        import onnxruntime as ort

        self.onnx_path = onnx_path
        self.image_size = image_size
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])

    def predict(self, image_bytes: bytes) -> tuple[AttributePrediction, str, list[float]]:
        nchw = _preprocess_image_nchw(image_bytes, image_size=self.image_size)
        g_logits, p_logits, form_logits, s_logits, fab_logits, emb = self.session.run(
            None, {"pixel_values": nchw}
        )
        g_probs = _softmax(g_logits[0])
        g_idx = int(np.argmax(g_probs))
        garment_type = GARMENT_TYPES[g_idx]

        p_idx = int(np.argmax(p_logits[0]))
        f_idx = int(np.argmax(form_logits[0]))
        s_idx = int(np.argmax(s_logits[0]))
        fab_idx = int(np.argmax(fab_logits[0]))

        attrs = AttributePrediction(
            garment_type=garment_type,
            cultural_category=classify_cultural_category(garment_type),
            colors=[ColorPrediction(name="Estimated Tone", hex="#6B7280", role="primary", confidence=0.5)],
            pattern=PATTERNS[p_idx],
            style="artisanal_heritage" if classify_cultural_category(garment_type) == "south_asian" else "classic_tailored",
            formality=FORMALITY_LEVELS[f_idx],
            season=SEASONS[s_idx],
            confidence=round(float(g_probs[g_idx]), 4),
        )
        embedding = [round(float(x), 6) for x in emb[0].tolist()]
        return attrs, FABRIC_TYPES[fab_idx], embedding
