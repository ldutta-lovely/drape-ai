"""Tests for input quality & OOD gate, DualViewTextileQualityNet, ONNX export, and training."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import numpy as np
from drape_ml import (
    CareLabelResult,
    DualViewFabricClassifier,
    DualViewInferenceEngine,
    DualViewQualityAssessor,
    assess_input_quality,
    export_dual_view_to_onnx,
)
from drape_ml.taxonomy import QUALITY_DIMENSIONS
from PIL import Image, ImageDraw, ImageFilter
from train.dataset import load_garment_samples, split_samples_grouped_stratified
from train.quality_trainer import DualViewTrainConfig, train_dual_view_quality_model


def _sharp_garment_bytes(*, color: tuple[int, int, int] = (34, 62, 118), size: tuple[int, int] = (220, 260)) -> bytes:
    img = Image.new("RGB", size, (240, 240, 236))
    draw = ImageDraw.Draw(img)
    draw.rectangle([45, 28, size[0] - 45, size[1] - 28], fill=color)
    # Crisp weave/block grid so Laplacian sharpness is high
    for y in range(40, size[1] - 40, 14):
        for x in range(55, size[0] - 55, 14):
            draw.rectangle([x, y, x + 5, y + 5], fill=(225, 190, 95))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_input_quality_gate_pass_warn_reject_and_ood() -> None:
    sharp = _sharp_garment_bytes()
    ok = assess_input_quality(sharp)
    assert ok.passed is True
    assert ok.status == "pass"
    assert ok.blur_score >= 45.0
    assert ok.confidence_multiplier == 1.0

    # Blank solid card -> rejected as synthetic_or_blank
    blank_buf = io.BytesIO()
    Image.new("RGB", (200, 200), (120, 120, 120)).save(blank_buf, format="PNG")
    blank = assess_input_quality(blank_buf.getvalue())
    assert blank.passed is False
    assert blank.status == "reject"
    assert "synthetic_or_blank" in blank.issues
    assert blank.confidence_multiplier < 0.8

    # Heavily blurred dark photo -> flagged blurry + underexposed
    with Image.open(io.BytesIO(_sharp_garment_bytes(color=(14, 14, 18)))) as dark_img:
        dark_bg = Image.new("RGB", dark_img.size, (12, 12, 12))
        dark_bg.paste(dark_img.crop((45, 28, 175, 232)), (45, 28))
        blurred = dark_bg.filter(ImageFilter.GaussianBlur(radius=9))
        b_buf = io.BytesIO()
        blurred.save(b_buf, format="PNG")
    bad = assess_input_quality(b_buf.getvalue())
    assert bad.passed is False
    assert "underexposed" in bad.issues
    assert bad.recommendations

    # OOD cosine check against garment prototype bank
    proto = [1.0, 0.0, 0.0, 0.0]
    ood_vec = [0.0, 1.0, 0.0, 0.0]
    ood = assess_input_quality(sharp, embedding=ood_vec, garment_prototypes=[proto], ood_min_cosine=0.25)
    assert ood.passed is False
    assert "out_of_domain" in ood.issues
    assert ood.ood_score == 0.0


def test_dual_view_quality_model_onnx_parity_and_ocr_fusion(tmp_path: Path) -> None:
    onnx_path = tmp_path / "dual_view.onnx"
    exported, max_diff = export_dual_view_to_onnx(
        onnx_path,
        backbone_id="fast-conv-edge-v1",
        image_size=96,
    )
    assert exported.is_file()
    assert max_diff < 1e-4

    engine = DualViewInferenceEngine(onnx_path=exported, image_size=96)
    fab_cls = DualViewFabricClassifier(engine)
    qual_assessor = DualViewQualityAssessor(engine)

    primary = _sharp_garment_bytes()
    macro = _sharp_garment_bytes(color=(38, 66, 122), size=(160, 160))

    fab_visual = fab_cls.predict(primary, macro_image_bytes=None)
    assert fab_visual.ocr_fused is False
    assert fab_visual.is_estimated is True

    ocr_res = CareLabelResult(
        raw_text="80% KHADI 20% SILK",
        fiber_composition={"khadi": 80, "silk": 20},
        care_symbols_detected=["hand_wash_cold"],
        confidence=0.92,
        model_name="paddleocr",
    )
    fab_fused = fab_cls.predict(primary, macro_image_bytes=macro, label_result=ocr_res)
    assert fab_fused.ocr_fused is True
    assert fab_fused.primary_fabric == "khadi"
    assert fab_fused.blend[0]["percentage"] == 80

    q_no_macro = qual_assessor.assess(primary, macro_image_bytes=None, fabric=fab_visual)
    assert q_no_macro.macro_used is False
    assert q_no_macro.weave_density.confidence <= 0.68
    assert any("No macro close-up" in c for c in q_no_macro.caveats)

    q_with_macro = qual_assessor.assess(primary, macro_image_bytes=macro, fabric=fab_fused)
    assert q_with_macro.macro_used is True
    assert 1.0 <= q_with_macro.overall_score <= 5.0


def test_dual_view_quality_trainer_end_to_end(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    img_dir = data_dir / "images"
    img_dir.mkdir(parents=True)

    rows: list[dict[str, str]] = []
    for i in range(8):
        is_khadi = i % 2 == 0
        p_rel = f"images/item_{i:02d}_primary.png"
        m_rel = f"images/item_{i:02d}_macro.png"
        color = (32, 56, 112) if is_khadi else (165, 34, 48)
        (data_dir / p_rel).write_bytes(_sharp_garment_bytes(color=color, size=(96, 96)))
        (data_dir / m_rel).write_bytes(_sharp_garment_bytes(color=color, size=(96, 96)))
        q_base = 3.8 if is_khadi else 4.5
        row = {
            "item_id": f"dv_{i:02d}",
            "primary_image_path": p_rel,
            "macro_image_path": m_rel if i % 3 != 0 else "",
            "garment_type": "kurta" if is_khadi else "saree",
            "primary_fabric": "khadi" if is_khadi else "banarasi",
            "pattern": "block_print" if is_khadi else "brocade",
            "formality": "smart_casual" if is_khadi else "festive",
            "season": "summer",
            "consent_release_id": f"rel_{i}",
        }
        for axis in QUALITY_DIMENSIONS:
            row[f"{axis}_score"] = str(q_base)
        rows.append(row)

    csv_path = data_dir / "annotations.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    samples = load_garment_samples(csv_path, image_root=data_dir)
    splits = split_samples_grouped_stratified(samples, val_ratio=0.25, test_ratio=0.25, seed=42)

    out_dir = tmp_path / "quality_out"
    res = train_dual_view_quality_model(
        splits.train,
        splits.val,
        out_dir,
        config=DualViewTrainConfig(
            backbone_id="fast-conv-edge-v1",
            image_size=96,
            epochs=3,
            freeze_backbone_epochs=1,
            batch_size=4,
            seed=42,
        ),
        export_onnx=True,
    )
    assert res.checkpoint_path.is_file()
    assert res.history_path.is_file()
    assert res.onnx_path is not None and res.onnx_path.is_file()
    assert len(res.per_axis_val_metrics) == 8
    assert res.val_quality_mae >= 0.0
    assert np.isfinite(res.val_quality_mae)
