"""Tests for visual ISO/ASTM care-symbol classifier, OCR fusion, and multi-garment detection."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from drape_ml import (
    CARE_SYMBOL_CLASSES,
    HFMultiGarmentDetector,
    NonCommercialLicenseError,
    PaddleCareLabelOCR,
    SalientMultiGarmentDetector,
    VisualCareSymbolClassifier,
    build_care_symbol_cnn,
    export_care_symbol_to_onnx,
    extract_care_icon_crops,
)
from drape_ml.care_symbols import render_iso_care_symbol
from PIL import Image, ImageDraw


def _compose_icon_only_care_tag(symbols: list[str]) -> bytes:
    w = 30 + len(symbols) * 74
    canvas = Image.new("L", (w, 96), 250)
    for idx, sym in enumerate(symbols):
        icon = render_iso_care_symbol(sym, size=60)
        canvas.paste(icon, (16 + idx * 74, 18))
    buf = io.BytesIO()
    canvas.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def _full_body_outfit_bytes(*, multi: bool) -> bytes:
    img = Image.new("RGB", (240, 360), (242, 240, 236))
    draw = ImageDraw.Draw(img)
    if multi:
        # Upper indigo kurta + lower ivory churidar/trousers
        draw.rectangle([62, 30, 178, 185], fill=(32, 54, 108))
        draw.rectangle([66, 186, 174, 330], fill=(210, 178, 122))
    else:
        # Single crimson kurta/dress
        draw.rectangle([55, 35, 185, 310], fill=(158, 30, 44))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_visual_care_symbol_cropper_heuristics_and_onnx_export(tmp_path: Path) -> None:
    tag_bytes = _compose_icon_only_care_tag(["do_not_bleach", "machine_wash_cold", "do_not_iron", "dry_clean"])
    crops = extract_care_icon_crops(tag_bytes)
    assert len(crops) == 4

    clf = VisualCareSymbolClassifier()
    detected = clf.detect(tag_bytes)
    found_syms = [d.symbol for d in detected]
    assert "do_not_bleach" in found_syms
    assert "machine_wash_cold" in found_syms
    assert "do_not_iron" in found_syms
    assert "dry_clean" in found_syms

    # CNN + ONNX export parity + ONNX runtime detection
    cnn = build_care_symbol_cnn(len(CARE_SYMBOL_CLASSES))
    onnx_out, max_diff = export_care_symbol_to_onnx(tmp_path / "care_sym.onnx", model=cnn)
    assert onnx_out.is_file()
    assert max_diff < 1e-4

    ort_clf = VisualCareSymbolClassifier(onnx_path=onnx_out, min_confidence=0.0)
    ort_det = ort_clf.detect(tag_bytes)
    assert len(ort_det) == 4
    assert all(d.source == "onnx" for d in ort_det)


def test_paddle_ocr_fuses_visual_care_symbols_on_icon_only_tag() -> None:
    class _EmptyTextPaddle:
        def predict(self, arr):  # type: ignore[no-untyped-def]
            return [{"rec_texts": [], "rec_scores": []}]

    tag_bytes = _compose_icon_only_care_tag(["do_not_bleach", "do_not_iron"])
    ocr = PaddleCareLabelOCR(fallback_to_stub=False, ocr_engine=_EmptyTextPaddle())
    res = ocr.extract(tag_bytes)
    assert res.model_name == "visual_care_symbols"
    assert "do_not_bleach" in res.care_symbols_detected
    assert "do_not_iron" in res.care_symbols_detected
    assert res.confidence >= 0.65


def test_multi_garment_detector_splits_full_body_outfit_and_license_guard() -> None:
    with pytest.raises(NonCommercialLicenseError):
        HFMultiGarmentDetector(model_id="ultralytics/yolov8n-unaudited", allow_non_commercial=False)

    multi_res = SalientMultiGarmentDetector().detect(_full_body_outfit_bytes(multi=True))
    assert multi_res.is_multi_garment is True
    assert len(multi_res.regions) == 2
    assert multi_res.regions[0].slot == "upper"
    assert multi_res.regions[1].slot == "bottom"
    assert multi_res.regions[0].dominant_colors[0].name in {"Indigo Navy", "Cobalt Blue"}
    assert multi_res.regions[1].dominant_colors[0].name in {"Camel Beige", "Marigold Gold", "Mustard Ochre"}
    assert multi_res.regions[0].crop_bytes is not None
    assert len(multi_res.to_metadata_list()) == 2

    single_res = SalientMultiGarmentDetector().detect(_full_body_outfit_bytes(multi=False))
    assert single_res.is_multi_garment is False
    assert len(single_res.regions) == 1

    hf_auto = HFMultiGarmentDetector(fallback_to_salient=True)
    hf_auto._load_model = lambda: (_ for _ in ()).throw(RuntimeError("offline"))  # type: ignore[method-assign]
    fallback_res = hf_auto.detect(_full_body_outfit_bytes(multi=True))
    assert fallback_res.is_multi_garment is True
