"""Dual-view (primary + macro) fabric & 8-axis ordinal quality model, OCR fusion, and ONNX export."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from drape_ml.datasets import DEFAULT_FAST_PASS_BACKBONE, validate_backbone_license
from drape_ml.fast_pass_onnx import (
    _preprocess_image_nchw,
    _softmax,
    build_fast_pass_torch_model,
)
from drape_ml.interfaces import (
    CareLabelResult,
    FabricClassifier,
    FabricPrediction,
    QualityAssessor,
    QualityMetricScore,
    QualityPrediction,
)
from drape_ml.taxonomy import EMBEDDING_DIM, FABRIC_TYPES, QUALITY_DIMENSIONS

_AXIS_LABELS: dict[str, tuple[str, str, str]] = {
    "weave_density": ("Loose open weave", "Balanced uniform weave", "Tight high-count weave"),
    "pilling": ("Visible surface pilling", "Minimal surface fuzz", "Crisp low-pill finish"),
    "stitching": ("Irregular seam tension", "Clean seam alignment", "Precision reinforced stitching"),
    "drape": ("Stiff structured fall", "Balanced natural fall", "Fluid graceful drape"),
    "sheen": ("Matte natural finish", "Subtle soft luster", "Rich balanced luster"),
    "wrinkle_tendency": ("Creases easily", "Moderate crease recovery", "High crease resistance"),
    "durability": ("Delicate light-wear", "Everyday resilient", "Heirloom-grade longevity"),
    "expected_wash_life": ("10–25 delicate cycles (est.)", "40–65 gentle cycles (est.)", "80+ proper care cycles (est.)"),
}


def extract_center_macro_crop_bytes(primary_image_bytes: bytes) -> bytes:
    """Create a pseudo-macro center crop from the primary garment photo when macro is omitted."""
    with Image.open(io.BytesIO(primary_image_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        box = (
            int(w * 0.25),
            int(h * 0.25),
            max(int(w * 0.25) + 1, int(w * 0.75)),
            max(int(h * 0.25) + 1, int(h * 0.75)),
        )
        crop = rgb.crop(box) if w >= 32 and h >= 32 else rgb
        out = io.BytesIO()
        crop.save(out, format="PNG")
        return out.getvalue()


def compute_micro_texture_stats(image_bytes: bytes) -> np.ndarray:
    """Compute a 6-d scale-invariant micro-texture & luster feature vector (float32)."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB").resize((128, 128), Image.Resampling.BILINEAR)
        arr = np.asarray(rgb, dtype=np.float32) / 255.0

    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    lap = gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:] - 4.0 * gray[1:-1, 1:-1]
    lap_energy = float(np.clip(np.mean(np.abs(lap)) * 6.0, 0.0, 2.0))

    dx = float(np.mean(np.abs(np.diff(gray, axis=1))))
    dy = float(np.mean(np.abs(np.diff(gray, axis=0))))
    anisotropy = float(np.clip((dx - dy) / max(dx + dy, 1e-5), -1.0, 1.0))

    q25, q75 = np.percentile(gray, [25, 75])
    luma_iqr = float(np.clip((q75 - q25) * 2.5, 0.0, 2.0))
    luma_std = float(np.clip(np.std(gray) * 3.0, 0.0, 2.0))

    max_c = np.max(arr, axis=2)
    min_c = np.min(arr, axis=2)
    sat = np.where(max_c > 1e-5, (max_c - min_c) / np.maximum(max_c, 1e-5), 0.0)
    sat_mean = float(np.mean(sat))
    sat_std = float(np.std(sat) * 2.0)

    return np.array([lap_energy, anisotropy, luma_iqr, luma_std, sat_mean, sat_std], dtype=np.float32)


def build_dual_view_torch_model(
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
    *,
    allow_non_commercial: bool = False,
    seed: int = 42,
) -> Any:
    """Build DualViewTextileQualityNet sharing a licensed vision backbone across primary & macro views."""
    import torch
    import torch.nn.functional as F
    from torch import nn

    validate_backbone_license(backbone_id, allow_non_commercial=allow_non_commercial)
    base_fast = build_fast_pass_torch_model(
        backbone_id=backbone_id,
        allow_non_commercial=allow_non_commercial,
        head_seed=seed,
    )
    torch.manual_seed(seed)

    class DualViewTextileQualityNet(nn.Module):
        def __init__(self, encoder: nn.Module) -> None:
            super().__init__()
            self.encoder = encoder
            self.primary_proj = nn.Linear(EMBEDDING_DIM, 256)
            self.macro_proj = nn.Linear(EMBEDDING_DIM, 256)
            self.fusion = nn.Sequential(
                nn.LayerNorm(519),
                nn.Linear(519, 256),
                nn.GELU(),
                nn.Dropout(0.15),
            )
            self.fabric_head = nn.Linear(256, len(FABRIC_TYPES))
            self.quality_head = nn.Linear(256, len(QUALITY_DIMENSIONS))
            self.quality_conf_head = nn.Linear(256, len(QUALITY_DIMENSIONS))

        def forward(
            self,
            primary_pixels: torch.Tensor,
            macro_pixels: torch.Tensor,
            has_macro: torch.Tensor,
            micro_stats: torch.Tensor,
        ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            p_emb = F.normalize(self.encoder(primary_pixels), p=2, dim=-1)
            m_emb = F.normalize(self.encoder(macro_pixels), p=2, dim=-1)
            p_feat = F.gelu(self.primary_proj(p_emb))
            m_feat = F.gelu(self.macro_proj(m_emb))
            joined = torch.cat([p_feat, m_feat, has_macro, micro_stats], dim=-1)
            fused = self.fusion(joined)
            fabric_logits = self.fabric_head(fused)
            quality_scores = 1.0 + 4.0 * torch.sigmoid(self.quality_head(fused))
            quality_confs = 0.45 + 0.50 * torch.sigmoid(self.quality_conf_head(fused))
            return fabric_logits, quality_scores, quality_confs

    net = DualViewTextileQualityNet(base_fast.encoder)
    net.eval()
    return net


def load_dual_view_checkpoint(
    checkpoint_path: Path,
    *,
    allow_non_commercial: bool = False,
    device: str = "cpu",
) -> tuple[Any, dict[str, Any]]:
    """Load a trained DualViewTextileQualityNet checkpoint."""
    import torch

    payload = torch.load(checkpoint_path, map_location=device, weights_only=True)
    backbone_id = str(payload.get("backbone_id", DEFAULT_FAST_PASS_BACKBONE))
    allow_nc = allow_non_commercial or bool(payload.get("allow_non_commercial", False))
    net = build_dual_view_torch_model(backbone_id=backbone_id, allow_non_commercial=allow_nc)
    net.load_state_dict(payload["model_state_dict"])
    net.to(device)
    net.eval()
    return net, payload


def export_dual_view_to_onnx(
    output_path: Path,
    *,
    backbone_id: str = DEFAULT_FAST_PASS_BACKBONE,
    allow_non_commercial: bool = False,
    opset_version: int = 18,
    image_size: int = 224,
    model: Any | None = None,
    checkpoint_path: Path | None = None,
) -> tuple[Path, float]:
    """Export DualViewTextileQualityNet to ONNX and verify PyTorch vs ONNXRuntime parity."""
    import onnxruntime as ort
    import torch

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if model is not None:
        export_model = model
        export_model.eval()
    elif checkpoint_path is not None:
        export_model, _ = load_dual_view_checkpoint(checkpoint_path, allow_non_commercial=allow_non_commercial)
    else:
        export_model = build_dual_view_torch_model(backbone_id=backbone_id, allow_non_commercial=allow_non_commercial)

    d_prim = torch.randn(1, 3, image_size, image_size, dtype=torch.float32)
    d_mac = torch.randn(1, 3, image_size, image_size, dtype=torch.float32)
    d_has = torch.ones(1, 1, dtype=torch.float32)
    d_stats = torch.zeros(1, 6, dtype=torch.float32)

    with torch.no_grad():
        torch_outs = [o.cpu().numpy() for o in export_model(d_prim, d_mac, d_has, d_stats)]

    input_names = ["primary_pixels", "macro_pixels", "has_macro", "micro_stats"]
    output_names = ["fabric_logits", "quality_scores", "quality_confs"]
    batch_dim = torch.export.Dim.AUTO
    export_args = (
        torch.randn(2, 3, image_size, image_size, dtype=torch.float32),
        torch.randn(2, 3, image_size, image_size, dtype=torch.float32),
        torch.ones(2, 1, dtype=torch.float32),
        torch.zeros(2, 6, dtype=torch.float32),
    )
    torch.onnx.export(
        export_model,
        export_args,
        str(output_path),
        input_names=input_names,
        output_names=output_names,
        dynamic_shapes=({0: batch_dim}, {0: batch_dim}, {0: batch_dim}, {0: batch_dim}),
        opset_version=max(18, opset_version),
        dynamo=True,
        external_data=False,
    )

    sess = ort.InferenceSession(str(output_path), providers=["CPUExecutionProvider"])
    ort_outs = sess.run(
        None,
        {
            "primary_pixels": d_prim.numpy(),
            "macro_pixels": d_mac.numpy(),
            "has_macro": d_has.numpy(),
            "micro_stats": d_stats.numpy(),
        },
    )
    max_diff = max(float(np.max(np.abs(t - o))) for t, o in zip(torch_outs, ort_outs, strict=True))
    return output_path, max_diff


class DualViewInferenceEngine:
    """Shared inference wrapper supporting either PyTorch (.pt) or ONNX (.onnx) dual-view models."""

    def __init__(
        self,
        *,
        checkpoint_path: Path | None = None,
        onnx_path: Path | None = None,
        calibration_path: Path | None = None,
        model: Any | None = None,
        image_size: int = 224,
        allow_non_commercial: bool = False,
    ) -> None:
        self.image_size = image_size
        self.fabric_temperature = 1.0
        if calibration_path is not None and calibration_path.is_file():
            cal = json.loads(calibration_path.read_text(encoding="utf-8"))
            temps = cal.get("temperatures", cal)
            self.fabric_temperature = max(float(temps.get("fabric", 1.0)), 1e-4)

        self._ort_session: Any | None = None
        self._torch_model: Any | None = None

        if onnx_path is not None:
            import onnxruntime as ort

            self._ort_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        elif model is not None:
            self._torch_model = model
            self._torch_model.eval()
        elif checkpoint_path is not None:
            self._torch_model, _ = load_dual_view_checkpoint(
                checkpoint_path,
                allow_non_commercial=allow_non_commercial,
            )
        else:
            raise ValueError("Provide one of onnx_path, checkpoint_path, or model to DualViewInferenceEngine.")

    def run(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
        macro_used = macro_image_bytes is not None
        macro_source = macro_image_bytes if macro_image_bytes is not None else extract_center_macro_crop_bytes(primary_image_bytes)

        prim_nchw = _preprocess_image_nchw(primary_image_bytes, image_size=self.image_size)
        mac_nchw = _preprocess_image_nchw(macro_source, image_size=self.image_size)
        has_macro = np.array([[1.0 if macro_used else 0.0]], dtype=np.float32)
        micro = compute_micro_texture_stats(macro_source)[None, :]

        if self._ort_session is not None:
            fab_log, q_scores, q_confs = self._ort_session.run(
                None,
                {
                    "primary_pixels": prim_nchw,
                    "macro_pixels": mac_nchw,
                    "has_macro": has_macro,
                    "micro_stats": micro,
                },
            )
        else:
            import torch

            assert self._torch_model is not None
            with torch.no_grad():
                f_t, q_t, c_t = self._torch_model(
                    torch.from_numpy(prim_nchw),
                    torch.from_numpy(mac_nchw),
                    torch.from_numpy(has_macro),
                    torch.from_numpy(micro),
                )
            fab_log = f_t.cpu().numpy()
            q_scores = q_t.cpu().numpy()
            q_confs = c_t.cpu().numpy()

        probs = _softmax(fab_log[0] / self.fabric_temperature)
        return probs, q_scores[0], q_confs[0], macro_used


class DualViewFabricClassifier(FabricClassifier):
    """Dual-view visual fabric classifier with optional care-label OCR fiber fusion."""

    def __init__(self, engine: DualViewInferenceEngine) -> None:
        self.engine = engine

    def predict(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        label_result: CareLabelResult | None = None,
    ) -> FabricPrediction:
        probs, _, _, macro_used = self.engine.run(primary_image_bytes, macro_image_bytes=macro_image_bytes)
        top_idx = int(np.argmax(probs))
        visual_fabric = FABRIC_TYPES[top_idx]
        visual_conf = float(probs[top_idx])

        ocr_fused = bool(label_result and label_result.fiber_composition)
        if ocr_fused and label_result is not None:
            sorted_fibers = sorted(label_result.fiber_composition.items(), key=lambda kv: kv[1], reverse=True)
            primary_fabric = sorted_fibers[0][0]
            blend = [{"material": k, "percentage": int(v), "source": "ocr_fused"} for k, v in sorted_fibers]
            conf = round(min(0.95, 0.72 + 0.16 * float(label_result.confidence) + 0.08 * visual_conf), 3)
            agreement_note = (
                "Care-label OCR fiber percentages agree with visual weave cues."
                if primary_fabric == visual_fabric
                else f"Care-label OCR ({primary_fabric}) fused with visual weave signal ({visual_fabric})."
            )
            texture_notes = agreement_note
        else:
            primary_fabric = visual_fabric
            order = np.argsort(-probs)
            sec_idx = int(order[1])
            sec_prob = float(probs[sec_idx])
            if sec_prob >= 0.22:
                p1 = max(55, min(85, round(visual_conf / (visual_conf + sec_prob) * 100)))
                blend = [
                    {"material": visual_fabric, "percentage": p1, "source": "visual_estimate"},
                    {"material": FABRIC_TYPES[sec_idx], "percentage": 100 - p1, "source": "visual_estimate"},
                ]
            else:
                blend = [{"material": visual_fabric, "percentage": 100, "source": "visual_estimate"}]
            conf = round(min(0.92, visual_conf * (1.0 if macro_used else 0.90)), 3)
            texture_notes = (
                f"Dual-view weave estimate ({'primary + macro' if macro_used else 'primary only'}) "
                f"pointing to {primary_fabric}."
            )

        return FabricPrediction(
            primary_fabric=primary_fabric,
            blend=blend,
            texture_notes=texture_notes,
            confidence=conf,
            ocr_fused=ocr_fused,
            is_estimated=True,
        )


def _label_for_axis(axis: str, score: float) -> str:
    low, mid, high = _AXIS_LABELS[axis]
    if score < 2.6:
        return low
    if score < 3.8:
        return mid
    return high


class DualViewQualityAssessor(QualityAssessor):
    """8-axis ordinal quality estimator backed by DualViewTextileQualityNet."""

    def __init__(self, engine: DualViewInferenceEngine) -> None:
        self.engine = engine

    def assess(
        self,
        primary_image_bytes: bytes,
        macro_image_bytes: bytes | None = None,
        fabric: FabricPrediction | None = None,
    ) -> QualityPrediction:
        _, q_scores, q_confs, macro_used = self.engine.run(primary_image_bytes, macro_image_bytes=macro_image_bytes)

        metric_objs: dict[str, QualityMetricScore] = {}
        scores_list: list[float] = []
        confs_list: list[float] = []

        for idx, axis in enumerate(QUALITY_DIMENSIONS):
            score = round(float(np.clip(q_scores[idx], 1.0, 5.0)), 1)
            raw_conf = float(np.clip(q_confs[idx], 0.35, 0.95))
            if not macro_used and axis in {"weave_density", "pilling", "stitching"}:
                raw_conf = min(raw_conf, 0.68)
            conf = round(raw_conf, 2)
            scores_list.append(score)
            confs_list.append(conf)
            fabric_ctx = f" ({fabric.primary_fabric})" if fabric else ""
            metric_objs[axis] = QualityMetricScore(
                score=score,
                label=_label_for_axis(axis, score),
                confidence=conf,
                notes=f"Estimated from {'dual primary+macro' if macro_used else 'primary'} garment surface cues{fabric_ctx}.",
            )

        caveats = [
            "All quality metrics are visually estimated and do not replace physical tensile, GSM, or lab fiber testing."
        ]
        if not macro_used:
            caveats.append(
                "No macro close-up photo was provided; weave density, pilling, and stitching confidence are lower."
            )

        overall_score = round(sum(scores_list) / len(scores_list), 1)
        overall_conf = round(sum(confs_list) / len(confs_list), 2)

        return QualityPrediction(
            weave_density=metric_objs["weave_density"],
            pilling=metric_objs["pilling"],
            stitching=metric_objs["stitching"],
            drape=metric_objs["drape"],
            sheen=metric_objs["sheen"],
            wrinkle_tendency=metric_objs["wrinkle_tendency"],
            durability=metric_objs["durability"],
            expected_wash_life=metric_objs["expected_wash_life"],
            overall_score=overall_score,
            overall_confidence=overall_conf,
            macro_used=macro_used,
            caveats=caveats,
            is_estimated=True,
        )
