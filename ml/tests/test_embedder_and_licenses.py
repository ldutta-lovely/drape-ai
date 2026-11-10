"""Tests for HFGarmentEmbedder (SigLIP/DINOv2), stub fallback, and commercial license gates."""

from __future__ import annotations

import io
import math

import pytest
import torch
from drape_ml import (
    EMBEDDING_DIM,
    HFGarmentEmbedder,
    NonCommercialLicenseError,
    get_dataset_spec,
    validate_backbone_license,
)
from PIL import Image


def _img_bytes(color: tuple[int, int, int] = (34, 58, 112)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (224, 224), color).save(buf, format="JPEG")
    return buf.getvalue()


def test_commercial_only_license_enforcement() -> None:
    siglip = validate_backbone_license("google/siglip-base-patch16-224")
    assert siglip.license_spdx == "Apache-2.0"
    assert siglip.commercial_allowed is True

    custom_ds = get_dataset_spec("custom_indian_garments")
    assert custom_ds.commercial_allowed is True

    # Non-commercial datasets must raise by default
    for nc_ds in ("deepfashion2", "polyvore_outfits", "minc", "dtd"):
        with pytest.raises(NonCommercialLicenseError):
            get_dataset_spec(nc_ds)

        # Explicitly allowed only when research flag is passed
        spec = get_dataset_spec(nc_ds, allow_non_commercial_research=True)
        assert spec.commercial_allowed is False

    with pytest.raises(NonCommercialLicenseError):
        validate_backbone_license("some/non-commercial-model")


def test_hf_embedder_pooler_and_cls_outputs() -> None:
    class _FakeProc:
        def __call__(self, images, return_tensors="pt"):  # type: ignore[no-untyped-def]
            return {"pixel_values": torch.zeros((1, 3, 224, 224), dtype=torch.float32)}

    class _FakeSiglip:
        def __call__(self, **kwargs):  # type: ignore[no-untyped-def]
            class _Out:
                pooler_output = torch.arange(1, 769, dtype=torch.float32).unsqueeze(0)

            return _Out()

    class _FakeDinov2Small:
        def __call__(self, **kwargs):  # type: ignore[no-untyped-def]
            class _Out:
                pooler_output = None
                last_hidden_state = torch.ones((1, 5, 384), dtype=torch.float32)

            return _Out()

    siglip_emb = HFGarmentEmbedder(
        model_id="google/siglip-base-patch16-224",
        fallback_to_stub=False,
        processor=_FakeProc(),
        model=_FakeSiglip(),
    ).embed(_img_bytes())
    assert len(siglip_emb) == EMBEDDING_DIM == 768
    assert abs(math.sqrt(sum(v * v for v in siglip_emb)) - 1.0) < 1e-3

    dino_emb = HFGarmentEmbedder(
        model_id="facebook/dinov2-small",
        fallback_to_stub=False,
        processor=_FakeProc(),
        model=_FakeDinov2Small(),
    ).embed(_img_bytes())
    assert len(dino_emb) == 768
    assert abs(math.sqrt(sum(v * v for v in dino_emb)) - 1.0) < 1e-3


def test_hf_embedder_falls_back_to_stub_when_configured() -> None:
    class _BrokenProc:
        def __call__(self, images, return_tensors="pt"):  # type: ignore[no-untyped-def]
            raise RuntimeError("offline cache miss")

    fallback = HFGarmentEmbedder(fallback_to_stub=True, processor=_BrokenProc(), model=object())
    vec = fallback.embed(_img_bytes())
    assert len(vec) == 768
    assert abs(math.sqrt(sum(v * v for v in vec)) - 1.0) < 1e-3

    strict = HFGarmentEmbedder(fallback_to_stub=False, processor=_BrokenProc(), model=object())
    with pytest.raises(RuntimeError):
        strict.embed(_img_bytes())
