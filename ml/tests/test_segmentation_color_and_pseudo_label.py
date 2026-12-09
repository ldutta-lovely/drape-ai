"""Tests for garment segmentation, masked color extraction, and VLM pseudo-labeling."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from drape_ml import (
    HFGarmentSegmenter,
    NonCommercialLicenseError,
    SalientGarmentSegmenter,
    apply_foreground_mask,
    extract_dominant_colors,
)
from PIL import Image, ImageDraw
from train.dataset import load_garment_samples
from train.pseudo_label import discover_garment_items, pseudo_label_directory


def _garment_on_studio_bg_bytes(
    *,
    garment_rgb: tuple[int, int, int] = (150, 28, 42),
    accent_rgb: tuple[int, int, int] | None = (220, 175, 50),
    bg_rgb: tuple[int, int, int] = (242, 242, 240),
) -> bytes:
    img = Image.new("RGB", (200, 240), bg_rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle([45, 30, 155, 210], fill=garment_rgb)
    if accent_rgb is not None:
        draw.rectangle([45, 165, 155, 210], fill=accent_rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_salient_segmenter_and_masked_color_extraction() -> None:
    img_bytes = _garment_on_studio_bg_bytes(
        garment_rgb=(150, 28, 42),
        accent_rgb=(220, 175, 50),
        bg_rgb=(242, 242, 240),
    )
    seg = SalientGarmentSegmenter().segment(img_bytes)
    assert seg.model_name == "salient-garment-segmenter-v1"
    assert seg.mask_png_bytes is not None
    assert 0.25 <= seg.foreground_ratio <= 0.70
    # Tight bbox should exclude the outer studio margin
    x1, y1, x2, y2 = seg.bbox_xyxy
    assert x1 >= 25.0 and y1 >= 15.0 and x2 <= 175.0 and y2 <= 225.0

    colors = extract_dominant_colors(img_bytes, mask_png_bytes=seg.mask_png_bytes, max_colors=2)
    assert len(colors) == 2
    assert colors[0].role == "primary"
    assert colors[0].name in {"Crimson Maroon", "Vermilion Red"}
    assert colors[1].role == "secondary"
    assert colors[1].name in {"Marigold Gold", "Mustard Ochre"}

    masked_png = apply_foreground_mask(img_bytes, seg.mask_png_bytes, background_rgb=(0, 0, 0))
    with Image.open(io.BytesIO(masked_png)) as m_img:
        arr = np.asarray(m_img)
    assert tuple(int(c) for c in arr[2, 2]) == (0, 0, 0)


def test_hf_segmenter_license_guard_and_fallback() -> None:
    with pytest.raises(NonCommercialLicenseError):
        HFGarmentSegmenter(model_id="briaai/RMBG-1.4-unaudited", allow_non_commercial=False)

    seg_auto = HFGarmentSegmenter(fallback_to_salient=True)
    # Trigger fallback cleanly when local SAM cache is absent by simulating broken loader
    seg_auto._load_model = lambda: (_ for _ in ()).throw(RuntimeError("offline"))  # type: ignore[method-assign]
    res = seg_auto.segment(_garment_on_studio_bg_bytes())
    assert res.model_name == "salient-garment-segmenter-v1"


def test_pseudo_label_directory_and_resume_loads_into_stage_b(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True)

    (raw_dir / "kurta_01_primary.png").write_bytes(_garment_on_studio_bg_bytes(garment_rgb=(32, 54, 112), accent_rgb=None))
    (raw_dir / "kurta_01_macro.png").write_bytes(_garment_on_studio_bg_bytes(garment_rgb=(32, 54, 112), accent_rgb=None))
    (raw_dir / "kurta_01_label.png").write_bytes(_garment_on_studio_bg_bytes(garment_rgb=(245, 245, 245), accent_rgb=None))
    (raw_dir / "saree_02.png").write_bytes(_garment_on_studio_bg_bytes(garment_rgb=(160, 28, 44)))

    discovered = discover_garment_items(raw_dir)
    assert len(discovered) == 2
    assert discovered[0]["macro"] is not None and discovered[0]["label"] is not None
    assert discovered[1]["macro"] is None

    out_csv = tmp_path / "annotations_draft.csv"
    summary1 = pseudo_label_directory(
        input_dir=raw_dir,
        output_csv=out_csv,
        vlm_provider="mock",
    )
    assert out_csv.is_file()
    assert out_csv.with_suffix(".summary.json").is_file()
    assert summary1["total_rows"] == 2
    assert summary1["newly_labeled"] == 2

    # Resuming should skip already-labeled rows
    summary2 = pseudo_label_directory(
        input_dir=raw_dir,
        output_csv=out_csv,
        vlm_provider="mock",
        resume=True,
    )
    assert summary2["total_rows"] == 2
    assert summary2["newly_labeled"] == 0
    assert summary2["skipped_existing"] == 2

    # Draft CSV is directly readable by Stage B dataset loader
    samples = load_garment_samples(out_csv, image_root=raw_dir)
    assert len(samples) == 2


def test_pseudo_label_runs_without_backend_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins

    real_import = builtins.__import__

    def _block_backend_import(name, globals=None, locals=None, fromlist=(), level=0):  # type: ignore[no-untyped-def]
        if name == "app" or name.startswith("app."):
            raise ImportError("Simulated standalone ML environment without backend")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", _block_backend_import)
    raw_dir = tmp_path / "raw_standalone"
    raw_dir.mkdir(parents=True)
    (raw_dir / "kurta_01.png").write_bytes(_garment_on_studio_bg_bytes(garment_rgb=(32, 54, 112), accent_rgb=None))

    out_csv = tmp_path / "standalone.csv"
    summary = pseudo_label_directory(input_dir=raw_dir, output_csv=out_csv, vlm_provider="mock")
    assert summary["total_rows"] == 1
    assert summary["newly_labeled"] == 1
