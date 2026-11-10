"""Backend embedder config selection, commercial license gate, and 768-d deep pipeline test."""

from __future__ import annotations

from pathlib import Path

import pytest
from drape_ml.datasets import NonCommercialLicenseError
from drape_ml.embedder import HFGarmentEmbedder
from drape_ml.stubs import StubGarmentEmbedder

from app.core.config import Settings
from app.providers.llm.mock import MockLLMProvider
from app.providers.storage.local import LocalSignedStorageBackend
from app.services.ml_pipeline import MLPipelineOrchestrator, _build_embedder_backend
from tests.conftest import make_jpeg_with_gps_exif


def test_embedder_backend_selection_and_license_gate() -> None:
    stub = _build_embedder_backend(Settings(embedder_backend="stub"))
    assert isinstance(stub, StubGarmentEmbedder)

    hf_auto = _build_embedder_backend(Settings(embedder_backend="auto"))
    assert isinstance(hf_auto, HFGarmentEmbedder)
    assert hf_auto.fallback_to_stub is True
    assert hf_auto.backbone_spec.license_spdx == "Apache-2.0"

    hf_strict = _build_embedder_backend(Settings(embedder_backend="hf"))
    assert isinstance(hf_strict, HFGarmentEmbedder)
    assert hf_strict.fallback_to_stub is False

    with pytest.raises(NonCommercialLicenseError):
        _build_embedder_backend(
            Settings(embedder_backend="hf", embedder_model_id="openai/clip-vit-base-patch32-unaudited")
        )

    # Rejects silent 384->768 padding when configuring dinov2-small against 768-d DB
    with pytest.raises(ValueError, match="mismatches configured expected_dim"):
        _build_embedder_backend(Settings(embedder_backend="hf", embedder_model_id="facebook/dinov2-small"))


async def test_deep_pass_generates_768d_embedding_with_injected_embedder(tmp_path: Path) -> None:
    class _FakeHFModel:
        def __call__(self, **kwargs):  # type: ignore[no-untyped-def]
            import torch

            class _Out:
                pooler_output = torch.ones((1, 768), dtype=torch.float32)

            return _Out()

    class _FakeProcessor:
        def __call__(self, images, return_tensors="pt"):  # type: ignore[no-untyped-def]
            import torch

            return {"pixel_values": torch.zeros((1, 3, 224, 224), dtype=torch.float32)}

    cfg = Settings(local_storage_dir=str(tmp_path / "storage"), ocr_backend="stub", embedder_backend="hf")
    storage = LocalSignedStorageBackend(cfg)
    embedder = HFGarmentEmbedder(
        fallback_to_stub=False,
        processor=_FakeProcessor(),
        model=_FakeHFModel(),
    )
    orch = MLPipelineOrchestrator(
        llm_provider=MockLLMProvider(),
        storage=storage,
        settings=cfg,
        embedder=embedder,
    )
    primary = make_jpeg_with_gps_exif(color=(36, 56, 108), size=(240, 320))
    fast = await orch.run_fast_pass(primary, "image/jpeg", context={"notes": "kurta"})
    _deep, embedding, _label, _mask = await orch.run_deep_pass(
        user_id="u1",
        scan_id="s1",
        garment_id="g1",
        primary_bytes=primary,
        mime_type="image/jpeg",
        macro_bytes=None,
        label_bytes=None,
        fast_result=fast,
    )
    assert len(embedding) == 768
    norm_sq = sum(v * v for v in embedding)
    assert abs(norm_sq - 1.0) < 1e-3
