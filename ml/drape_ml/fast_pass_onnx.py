"""ONNX fast-pass multi-head architecture, pretrained mobile backbone export, INT8 quantization, and CPU benchmark."""

from __future__ import annotations

import io
import json
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image

from drape_ml.color import extract_dominant_colors
from drape_ml.datasets import DEFAULT_FAST_PASS_BACKBONE, validate_backbone_license
from drape_ml.interfaces import AttributePrediction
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


def _cosine_sim(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    return float(np.dot(vec_a, vec_b) / denom) if denom > 1e-12 else 0.0


def build_fast_pass_torch_model(
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
    allow_non_commercial: bool = False,
    head_seed: int = 42,
) -> Any:
    """Build PyTorch multi-head fast-pass model using a commercially-licensed pretrained mobile backbone."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    spec = validate_backbone_license(backbone_id, allow_non_commercial=allow_non_commercial)
    torch.manual_seed(head_seed)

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
            hidden = (
                getattr(self.encoder.config, "hidden_size", None)
                or getattr(self.encoder.config, "num_features", None)
                or spec.embedding_dim
            )
            self.proj = nn.Identity() if hidden == out_dim else nn.Linear(int(hidden), out_dim)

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


@dataclass(frozen=True)
class OnnxQuantizationReport:
    fp32_path: str
    quantized_path: str
    quantization_mode: str
    fp32_size_mb: float
    quantized_size_mb: float
    size_reduction_pct: float
    mean_embedding_cosine: float
    min_embedding_cosine: float
    garment_top1_agreement: float
    fabric_top1_agreement: float
    max_abs_logit_diff: float


def load_fast_pass_checkpoint(
    checkpoint_path: Path,
    *,
    allow_non_commercial: bool = False,
    device: str = "cpu",
) -> tuple[Any, dict[str, Any]]:
    """Load a Stage B FastPassMultiHeadNet checkpoint onto the matching backbone."""
    import torch

    payload = torch.load(checkpoint_path, map_location=device, weights_only=True)
    backbone_id = str(payload.get("backbone_id", DEFAULT_FAST_PASS_BACKBONE))
    allow_nc = allow_non_commercial or bool(payload.get("allow_non_commercial", False))
    model = build_fast_pass_torch_model(backbone_id=backbone_id, allow_non_commercial=allow_nc)
    model.load_state_dict(payload["model_state_dict"])
    model.to(device)
    model.eval()
    return model, payload


def export_fast_pass_to_onnx(
    output_path: Path,
    *,
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
    allow_non_commercial: bool = False,
    opset_version: int = 18,
    image_size: int = 224,
    model: Any | None = None,
    checkpoint_path: Path | None = None,
) -> tuple[Path, float]:
    """Export FastPassMultiHeadNet (fresh, in-memory, or checkpoint) to ONNX and verify parity."""
    import onnxruntime as ort
    import torch

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if model is not None:
        export_model = model
        export_model.eval()
    elif checkpoint_path is not None:
        export_model, _ = load_fast_pass_checkpoint(
            checkpoint_path,
            allow_non_commercial=allow_non_commercial,
            device="cpu",
        )
    else:
        export_model = build_fast_pass_torch_model(backbone_id=backbone_id, allow_non_commercial=allow_non_commercial)

    dummy = torch.randn(1, 3, image_size, image_size, dtype=torch.float32)

    with torch.no_grad():
        torch_outs = [o.cpu().numpy() for o in export_model(dummy)]

    output_names = ["garment_logits", "pattern_logits", "formality_logits", "season_logits", "fabric_logits", "embedding"]
    export_dummy = torch.randn(2, 3, image_size, image_size, dtype=torch.float32)
    torch.onnx.export(
        export_model,
        (export_dummy,),
        str(output_path),
        input_names=["pixel_values"],
        output_names=output_names,
        dynamic_shapes=({0: torch.export.Dim.AUTO},),
        opset_version=max(18, opset_version),
        dynamo=True,
        external_data=False,
    )

    sess = ort.InferenceSession(str(output_path), providers=["CPUExecutionProvider"])
    ort_outs = sess.run(None, {"pixel_values": dummy.numpy()})
    max_diff = max(float(np.max(np.abs(t - o))) for t, o in zip(torch_outs, ort_outs, strict=True))
    return output_path, max_diff


def _build_calibration_batches(
    calibration_images: list[bytes] | None,
    *,
    image_size: int = 224,
    num_synthetic: int = 12,
) -> list[np.ndarray]:
    batches: list[np.ndarray] = []
    if calibration_images:
        for img_bytes in calibration_images:
            batches.append(_preprocess_image_nchw(img_bytes, image_size=image_size))
    rng = np.random.default_rng(7)
    base_len = len(batches)
    for idx in range(num_synthetic):
        if base_len > 0:
            perturbed = batches[idx % base_len] + rng.normal(0.0, 0.30, size=(1, 3, image_size, image_size)).astype(
                np.float32
            )
            batches.append(np.clip(perturbed, -2.5, 2.5))
        else:
            batches.append(
                np.clip(rng.normal(0.0, 0.9, size=(1, 3, image_size, image_size)).astype(np.float32), -2.5, 2.5)
            )
    return batches


def quantize_fast_pass_onnx(
    fp32_onnx_path: Path,
    quantized_output_path: Path,
    *,
    mode: Literal["static_per_channel", "dynamic"] = "static_per_channel",
    calibration_images: list[bytes] | None = None,
    image_size: int = 224,
) -> OnnxQuantizationReport:
    """Quantize FP32 fast-pass ONNX graph to INT8 and measure fidelity vs FP32."""
    import onnxruntime as ort
    from onnxruntime.quantization import (
        CalibrationDataReader,
        QuantFormat,
        QuantType,
        quant_pre_process,
        quantize_dynamic,
        quantize_static,
    )

    quantized_output_path.parent.mkdir(parents=True, exist_ok=True)
    batches = _build_calibration_batches(calibration_images, image_size=image_size)

    class _ArrayCalibrationReader(CalibrationDataReader):
        def __init__(self, arrays: list[np.ndarray]) -> None:
            self._arrays = arrays
            self._idx = 0

        def get_next(self) -> dict[str, np.ndarray] | None:
            if self._idx >= len(self._arrays):
                return None
            arr = self._arrays[self._idx]
            self._idx += 1
            return {"pixel_values": arr}

    with tempfile.TemporaryDirectory() as tmpdir:
        prep_path = Path(tmpdir) / "preprocessed.onnx"
        quant_pre_process(str(fp32_onnx_path), str(prep_path), skip_symbolic_shape=True)
        model_for_quant = prep_path if prep_path.is_file() else fp32_onnx_path

        if mode == "dynamic":
            quantize_dynamic(
                str(model_for_quant),
                str(quantized_output_path),
                weight_type=QuantType.QInt8,
                op_types_to_quantize=["MatMul", "Gemm"],
            )
        else:
            quantize_static(
                str(model_for_quant),
                str(quantized_output_path),
                _ArrayCalibrationReader(batches),
                quant_format=QuantFormat.QDQ,
                activation_type=QuantType.QUInt8,
                weight_type=QuantType.QInt8,
                per_channel=True,
            )

    eval_batches = batches[: max(5, min(len(batches), 12))]
    fp32_sess = ort.InferenceSession(str(fp32_onnx_path), providers=["CPUExecutionProvider"])
    int8_sess = ort.InferenceSession(str(quantized_output_path), providers=["CPUExecutionProvider"])

    cos_vals: list[float] = []
    g_agree = 0
    f_agree = 0
    max_logit_diff = 0.0
    for batch in eval_batches:
        fp_outs = fp32_sess.run(None, {"pixel_values": batch})
        q_outs = int8_sess.run(None, {"pixel_values": batch})
        cos_vals.append(_cosine_sim(fp_outs[5][0], q_outs[5][0]))
        if int(np.argmax(fp_outs[0][0])) == int(np.argmax(q_outs[0][0])):
            g_agree += 1
        if int(np.argmax(fp_outs[4][0])) == int(np.argmax(q_outs[4][0])):
            f_agree += 1
        max_logit_diff = max(
            max_logit_diff,
            *(float(np.max(np.abs(a - b))) for a, b in zip(fp_outs[:5], q_outs[:5], strict=True)),
        )

    fp_mb = fp32_onnx_path.stat().st_size / (1024 * 1024)
    q_mb = quantized_output_path.stat().st_size / (1024 * 1024)
    reduction_pct = ((fp_mb - q_mb) / fp_mb * 100.0) if fp_mb > 0 else 0.0

    return OnnxQuantizationReport(
        fp32_path=str(fp32_onnx_path),
        quantized_path=str(quantized_output_path),
        quantization_mode=mode,
        fp32_size_mb=round(fp_mb, 3),
        quantized_size_mb=round(q_mb, 3),
        size_reduction_pct=round(reduction_pct, 2),
        mean_embedding_cosine=round(float(np.mean(cos_vals)), 4),
        min_embedding_cosine=round(float(np.min(cos_vals)), 4),
        garment_top1_agreement=round(g_agree / len(eval_batches), 4),
        fabric_top1_agreement=round(f_agree / len(eval_batches), 4),
        max_abs_logit_diff=round(max_logit_diff, 5),
    )


def benchmark_onnx_cpu(
    onnx_path: Path,
    *,
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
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
    """CPU ONNX Runtime fast-pass predictor returning calibrated attributes + embedding."""

    def __init__(
        self,
        onnx_path: Path,
        image_size: int = 224,
        *,
        temperatures: dict[str, float] | None = None,
        calibration_path: Path | None = None,
    ) -> None:
        import onnxruntime as ort

        self.onnx_path = onnx_path
        self.image_size = image_size
        self.session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        if temperatures is not None:
            self.temperatures = {k: float(v) for k, v in temperatures.items()}
        elif calibration_path is not None:
            cal_data = json.loads(calibration_path.read_text(encoding="utf-8"))
            raw_temps = cal_data.get("temperatures", cal_data)
            self.temperatures = {k: float(v) for k, v in raw_temps.items()}
        else:
            self.temperatures = {}

    def _scaled_probs(self, logits: np.ndarray, head_name: str) -> np.ndarray:
        temp = max(float(self.temperatures.get(head_name, 1.0)), 1e-4)
        return _softmax(logits / temp)

    def predict(
        self,
        image_bytes: bytes,
        *,
        mask_png_bytes: bytes | None = None,
    ) -> tuple[AttributePrediction, str, list[float]]:
        nchw = _preprocess_image_nchw(image_bytes, image_size=self.image_size)
        g_logits, p_logits, form_logits, s_logits, fab_logits, emb = self.session.run(
            None, {"pixel_values": nchw}
        )
        g_probs = self._scaled_probs(g_logits[0], "garment")
        g_idx = int(np.argmax(g_probs))
        garment_type = GARMENT_TYPES[g_idx]

        p_probs = self._scaled_probs(p_logits[0], "pattern")
        form_probs = self._scaled_probs(form_logits[0], "formality")
        s_probs = self._scaled_probs(s_logits[0], "season")
        fab_probs = self._scaled_probs(fab_logits[0], "fabric")

        p_idx = int(np.argmax(p_probs))
        f_idx = int(np.argmax(form_probs))
        s_idx = int(np.argmax(s_probs))
        fab_idx = int(np.argmax(fab_probs))
        colors = extract_dominant_colors(image_bytes, mask_png_bytes=mask_png_bytes)

        attrs = AttributePrediction(
            garment_type=garment_type,
            cultural_category=classify_cultural_category(garment_type),
            colors=colors,
            pattern=PATTERNS[p_idx],
            style="artisanal_heritage" if classify_cultural_category(garment_type) == "south_asian" else "classic_tailored",
            formality=FORMALITY_LEVELS[f_idx],
            season=SEASONS[s_idx],
            confidence=round(float(g_probs[g_idx]), 4),
        )
        embedding = [round(float(x), 6) for x in emb[0].tolist()]
        return attrs, FABRIC_TYPES[fab_idx], embedding
