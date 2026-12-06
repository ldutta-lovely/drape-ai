"""Hugging Face SigLIP / DINOv2 garment embedder with license check, dim guard, and stub fallback."""

from __future__ import annotations

import io
import logging
import math
from typing import Any

import numpy as np
from PIL import Image

from drape_ml.datasets import DEFAULT_COMMERCIAL_BACKBONE, validate_backbone_license
from drape_ml.interfaces import AttributePrediction, GarmentEmbedder
from drape_ml.stubs import StubGarmentEmbedder
from drape_ml.taxonomy import EMBEDDING_DIM

logger = logging.getLogger(__name__)
_HF_EMBEDDER_CACHE: dict[tuple[str, str], tuple[Any, Any]] = {}


def is_synthetic_solid_placeholder(image_bytes: bytes, *, std_threshold: float = 3.0) -> bool:
    """Return True when the central crop has near-zero pixel texture (e.g. solid dummy card)."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        box = (int(w * 0.30), int(h * 0.30), max(int(w * 0.30) + 1, int(w * 0.70)), max(int(h * 0.30) + 1, int(h * 0.70)))
        crop = rgb.crop(box) if w >= 16 and h >= 16 else rgb
        std_rgb = np.asarray(crop, dtype=np.float32).std(axis=(0, 1))
    return float(std_rgb.mean()) < std_threshold


def _l2_normalize(
    vec: list[float],
    target_dim: int = EMBEDDING_DIM,
    *,
    allow_dimension_mismatch: bool = False,
) -> list[float]:
    if len(vec) != target_dim and not allow_dimension_mismatch:
        raise ValueError(
            f"Embedding dimension mismatch: got {len(vec)}-d vector, expected {target_dim}-d. "
            "Use a native 768-d backbone ('facebook/dinov2-base' or 'google/siglip-base-patch16-224'), "
            "align DB vector dimension, or pass allow_dimension_mismatch=True explicitly."
        )
    if len(vec) < target_dim:
        vec = [*vec, *([0.0] * (target_dim - len(vec)))]
    elif len(vec) > target_dim:
        vec = vec[:target_dim]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(float(v) / norm, 6) for v in vec]


class HFGarmentEmbedder(GarmentEmbedder):
    """Real GarmentEmbedder backed by commercially-licensed Hugging Face SigLIP or DINOv2."""

    def __init__(
        self,
        model_id: str = DEFAULT_COMMERCIAL_BACKBONE,
        *,
        expected_dim: int = EMBEDDING_DIM,
        allow_dimension_mismatch: bool = False,
        fallback_to_stub: bool = True,
        allow_non_commercial: bool = False,
        device: str = "cpu",
        processor: Any | None = None,
        model: Any | None = None,
    ) -> None:
        self.backbone_spec = validate_backbone_license(model_id, allow_non_commercial=allow_non_commercial)
        self.expected_dim = expected_dim
        self.allow_dimension_mismatch = allow_dimension_mismatch
        if (
            self.backbone_spec.family != "custom"
            and self.backbone_spec.embedding_dim != self.expected_dim
            and not self.allow_dimension_mismatch
        ):
            raise ValueError(
                f"Embedder backbone '{model_id}' natively outputs {self.backbone_spec.embedding_dim}-d embeddings, "
                f"which mismatches configured expected_dim={self.expected_dim}. "
                "Zero-padding preserves intra-model cosine similarity but breaks cross-model comparability "
                "and wastes pgvector HNSW index dimensions. Use a native 768-d backbone ('facebook/dinov2-base' or "
                "'google/siglip-base-patch16-224'), reduce DB vector dimension to match, or pass "
                "allow_dimension_mismatch=True explicitly."
            )

        self.model_id = model_id
        self.fallback_to_stub = fallback_to_stub
        self.device = device
        self._processor = processor
        self._model = model
        self._stub = StubGarmentEmbedder()

    def _load_model(self) -> tuple[Any, Any]:
        if self._processor is not None and self._model is not None:
            return self._processor, self._model

        cache_key = (self.model_id, self.device)
        if cache_key in _HF_EMBEDDER_CACHE:
            self._processor, self._model = _HF_EMBEDDER_CACHE[cache_key]
            return self._processor, self._model

        from transformers import AutoImageProcessor, AutoModel, SiglipVisionModel

        self._processor = AutoImageProcessor.from_pretrained(self.model_id)
        if "siglip" in self.model_id.lower():
            self._model = SiglipVisionModel.from_pretrained(self.model_id)
        else:
            self._model = AutoModel.from_pretrained(self.model_id)
        self._model.to(self.device)
        self._model.eval()
        _HF_EMBEDDER_CACHE[cache_key] = (self._processor, self._model)
        return self._processor, self._model

    def embed(self, image_bytes: bytes, attributes: AttributePrediction | None = None) -> list[float]:
        _ = attributes  # Pure visual representation; attributes are stored separately.
        try:
            import torch

            processor, model = self._load_model()
            with Image.open(io.BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")

            inputs = processor(images=rgb, return_tensors="pt")
            if hasattr(inputs, "to"):
                inputs = inputs.to(self.device)
            elif isinstance(inputs, dict):
                inputs = {k: (v.to(self.device) if hasattr(v, "to") else v) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = model(**inputs)

            if hasattr(outputs, "pooler_output") and outputs.pooler_output is not None:
                tensor = outputs.pooler_output[0]
            elif hasattr(outputs, "last_hidden_state"):
                tensor = outputs.last_hidden_state[0, 0]
            else:
                raise RuntimeError(f"Unsupported model output structure from {self.model_id}")

            raw_vec = [float(x) for x in tensor.detach().cpu().tolist()]
        except Exception as exc:
            if self.fallback_to_stub:
                logger.warning("HFGarmentEmbedder (%s) unavailable (%s); falling back to StubGarmentEmbedder", self.model_id, exc)
                return self._stub.embed(image_bytes, attributes=attributes)
            raise RuntimeError(f"HFGarmentEmbedder failed for {self.model_id}: {exc}") from exc

        return _l2_normalize(
            raw_vec,
            target_dim=self.expected_dim,
            allow_dimension_mismatch=self.allow_dimension_mismatch,
        )
