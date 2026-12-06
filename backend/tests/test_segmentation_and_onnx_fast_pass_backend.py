"""Backend tests for garment segmentation, masked embeddings, and ONNX fast-pass orchestration."""

from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
import pytest
from drape_ml import (
    HFGarmentSegmenter,
    NonCommercialLicenseError,
    SalientGarmentSegmenter,
    StubGarmentSegmenter,
    export_fast_pass_to_onnx,
)
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.providers.llm.mock import MockLLMProvider
from app.providers.storage.local import LocalSignedStorageBackend
from app.services.ml_pipeline import (
    MLPipelineOrchestrator,
    _build_fast_pass_runner,
    _build_segmenter_backend,
)


def _garment_photo_bytes() -> bytes:
    img = Image.new("RGB", (200, 240), (242, 242, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle([45, 30, 155, 210], fill=(150, 28, 42))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_segmenter_and_fast_pass_backend_builders(tmp_path: Path) -> None:
    assert isinstance(_build_segmenter_backend(Settings(segmenter_backend="stub")), StubGarmentSegmenter)
    assert isinstance(_build_segmenter_backend(Settings(segmenter_backend="salient")), SalientGarmentSegmenter)

    auto_seg = _build_segmenter_backend(Settings(segmenter_backend="auto"))
    assert isinstance(auto_seg, HFGarmentSegmenter)
    assert auto_seg.fallback_to_salient is True

    strict_seg = _build_segmenter_backend(Settings(segmenter_backend="hf"))
    assert isinstance(strict_seg, HFGarmentSegmenter)
    assert strict_seg.fallback_to_salient is False

    with pytest.raises(NonCommercialLicenseError):
        _build_segmenter_backend(Settings(segmenter_backend="hf", segmenter_model_id="unaudited/seg"))

    assert _build_fast_pass_runner(Settings(fast_pass_backend="vlm")) is None
    assert _build_fast_pass_runner(Settings(fast_pass_backend="auto", fast_pass_onnx_path="")) is None
    with pytest.raises(ValueError, match="FAST_PASS_ONNX_PATH"):
        _build_fast_pass_runner(Settings(fast_pass_backend="onnx", fast_pass_onnx_path=""))


async def test_onnx_fast_pass_and_masked_deep_embeddings_end_to_end(tmp_path: Path) -> None:
    onnx_path = tmp_path / "edge_fast_pass.onnx"
    export_fast_pass_to_onnx(onnx_path, backbone_id="fast-conv-edge-v1", opset_version=18)
    cal_path = tmp_path / "calibration.json"
    cal_path.write_text(json.dumps({"temperatures": {"garment": 1.2, "fabric": 1.1}}), encoding="utf-8")

    captured_embed_images: list[bytes] = []

    class _SpyEmbedder:
        def embed(self, image_bytes: bytes, attributes=None) -> list[float]:  # type: ignore[no-untyped-def]
            captured_embed_images.append(image_bytes)
            vec = [0.0] * 768
            vec[0] = 1.0
            return vec

    cfg = Settings(
        local_storage_dir=str(tmp_path / "storage"),
        ocr_backend="stub",
        segmenter_backend="salient",
        fast_pass_backend="onnx",
        fast_pass_onnx_path=str(onnx_path),
        fast_pass_calibration_path=str(cal_path),
        mask_embeddings=True,
    )
    storage = LocalSignedStorageBackend(cfg)
    orch = MLPipelineOrchestrator(
        llm_provider=MockLLMProvider(),
        storage=storage,
        settings=cfg,
        embedder=_SpyEmbedder(),  # type: ignore[arg-type]
    )

    primary = _garment_photo_bytes()
    fast = await orch.run_fast_pass(primary, "image/jpeg")
    assert fast.provider == "onnx-fast-pass"
    assert fast.colors[0].name in {"Crimson Maroon", "Vermilion Red"}
    assert fast.colors[0].hex != "#6B7280"

    deep, emb, _label_data, mask_key = await orch.run_deep_pass(
        user_id="u1",
        scan_id="s1",
        garment_id="g1",
        primary_bytes=primary,
        mime_type="image/jpeg",
        macro_bytes=None,
        label_bytes=None,
        fast_result=fast,
    )
    assert len(emb) == 768
    assert mask_key is not None
    assert deep.segmentation_bbox[0] >= 20.0
    # Embedder should receive the masked PNG (white background) rather than raw JPEG bytes
    assert len(captured_embed_images) == 1
    assert captured_embed_images[0] != primary
    with Image.open(io.BytesIO(captured_embed_images[0])) as masked_img:
        corner = np.asarray(masked_img)[2, 2]
        assert tuple(int(c) for c in corner) == (255, 255, 255)
