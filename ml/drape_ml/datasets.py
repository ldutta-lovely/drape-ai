"""Dataset and backbone license registry with commercial-by-default enforcement."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path


class NonCommercialLicenseError(PermissionError):
    """Raised when accessing a non-commercial dataset or backbone without explicit research opt-in."""


@dataclass(frozen=True)
class BackboneSpec:
    model_id: str
    family: str
    license_spdx: str
    commercial_allowed: bool
    embedding_dim: int
    notes: str


@dataclass(frozen=True)
class DatasetSpec:
    name: str
    license_name: str
    commercial_allowed: bool
    purpose: str
    notes: str


BACKBONE_REGISTRY: dict[str, BackboneSpec] = {
    "google/siglip-base-patch16-224": BackboneSpec(
        model_id="google/siglip-base-patch16-224",
        family="siglip",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=768,
        notes="Default commercially-licensed vision-language backbone.",
    ),
    "facebook/dinov2-base": BackboneSpec(
        model_id="facebook/dinov2-base",
        family="dinov2",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=768,
        notes="Commercially-licensed self-supervised texture & weave backbone.",
    ),
    "facebook/dinov2-small": BackboneSpec(
        model_id="facebook/dinov2-small",
        family="dinov2",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=384,
        notes="Lightweight Apache-2.0 DINOv2 (384-d). Requires matching 384-d vector index or explicit allow_dimension_mismatch=True.",
    ),
    "google/mobilenet_v2_1.0_224": BackboneSpec(
        model_id="google/mobilenet_v2_1.0_224",
        family="mobilenet_v2",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=1280,
        notes="Pretrained ImageNet-1k mobile CNN backbone (2.22M backbone params) for quantized ONNX CPU/edge fast pass.",
    ),
    "fast-conv-edge-v1": BackboneSpec(
        model_id="fast-conv-edge-v1",
        family="cnn",
        license_spdx="MIT",
        commercial_allowed=True,
        embedding_dim=768,
        notes="Legacy random-init lightweight CNN architecture (untrained before Stage B).",
    ),
    "facebook/sam-vit-base": BackboneSpec(
        model_id="facebook/sam-vit-base",
        family="sam",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=256,
        notes="Commercially-licensed Segment Anything (SAM) ViT-Base foreground garment segmenter.",
    ),
    "PekingU/rtdetr_r50vd": BackboneSpec(
        model_id="PekingU/rtdetr_r50vd",
        family="rtdetr",
        license_spdx="Apache-2.0",
        commercial_allowed=True,
        embedding_dim=256,
        notes="Apache-2.0 RT-DETR object detector for multi-garment region proposals.",
    ),
}

DATASET_REGISTRY: dict[str, DatasetSpec] = {
    "custom_indian_garments": DatasetSpec(
        name="custom_indian_garments",
        license_name="Proprietary / First-Party",
        commercial_allowed=True,
        purpose="Custom Indian silhouettes, handloom weaves, and ordinal quality rubric.",
        notes="Default commercial training & fine-tuning dataset (/ml/data/custom/).",
    ),
    "gold_eval": DatasetSpec(
        name="gold_eval",
        license_name="Proprietary / User-Provided",
        commercial_allowed=True,
        purpose="Hold-out gold evaluation set (/ml/eval/gold/).",
        notes="Never used for training.",
    ),
    "deepfashion2": DatasetSpec(
        name="deepfashion2",
        license_name="Non-Commercial Research Only (CUHK Agreement)",
        commercial_allowed=False,
        purpose="Research benchmark for garment landmarks & categories.",
        notes="FLAGGED NON-COMMERCIAL. Gated behind allow_non_commercial_research=True.",
    ),
    "polyvore_outfits": DatasetSpec(
        name="polyvore_outfits",
        license_name="Non-Commercial Research Only (Scraped E-Commerce Terms)",
        commercial_allowed=False,
        purpose="Research benchmark for outfit compatibility.",
        notes="FLAGGED NON-COMMERCIAL. Gated behind allow_non_commercial_research=True.",
    ),
    "minc": DatasetSpec(
        name="minc",
        license_name="Non-Commercial Academic (OpenSurfaces Terms)",
        commercial_allowed=False,
        purpose="Research benchmark for material/fabric classification.",
        notes="FLAGGED NON-COMMERCIAL. Gated behind allow_non_commercial_research=True.",
    ),
    "dtd": DatasetSpec(
        name="dtd",
        license_name="Academic Research (Verify Source Image Copyrights)",
        commercial_allowed=False,
        purpose="Texture attribute research probing.",
        notes="CAUTION / Gated by default for commercial safety; enable only for internal research.",
    ),
}

DEFAULT_COMMERCIAL_BACKBONE = "google/siglip-base-patch16-224"
DEFAULT_FAST_PASS_BACKBONE = "google/mobilenet_v2_1.0_224"
DEFAULT_SEGMENTER_BACKBONE = "facebook/sam-vit-base"
DEFAULT_DETECTOR_BACKBONE = "PekingU/rtdetr_r50vd"
DEFAULT_COMMERCIAL_DATASET = "custom_indian_garments"


def resolve_research_flag(explicit_flag: bool | None = None) -> bool:
    if explicit_flag is not None:
        return explicit_flag
    return os.environ.get("DRAPEAI_ALLOW_NON_COMMERCIAL_RESEARCH", "").strip().lower() in {"1", "true", "yes"}


def validate_backbone_license(model_id: str, allow_non_commercial: bool | None = None) -> BackboneSpec:
    allow = resolve_research_flag(allow_non_commercial)
    spec = BACKBONE_REGISTRY.get(model_id)
    if spec is None:
        if not allow:
            raise NonCommercialLicenseError(
                f"Backbone '{model_id}' is not in the audited commercially-licensed registry. "
                "Use an Apache-2.0 backbone (e.g., google/siglip-base-patch16-224, facebook/dinov2-base) "
                "or pass allow_non_commercial=True for research."
            )
        return BackboneSpec(
            model_id=model_id,
            family="custom",
            license_spdx="UNAUDITED",
            commercial_allowed=False,
            embedding_dim=768,
            notes="Unaudited custom model enabled via research flag.",
        )
    if not spec.commercial_allowed and not allow:
        raise NonCommercialLicenseError(
            f"Backbone '{model_id}' ({spec.license_spdx}) is non-commercial. "
            "Pass allow_non_commercial=True only for non-commercial research."
        )
    return spec


def get_dataset_spec(dataset_name: str, allow_non_commercial_research: bool | None = None) -> DatasetSpec:
    allow = resolve_research_flag(allow_non_commercial_research)
    key = dataset_name.lower().strip()
    spec = DATASET_REGISTRY.get(key)
    if spec is None:
        raise KeyError(f"Unknown dataset '{dataset_name}'. Registered: {', '.join(sorted(DATASET_REGISTRY))}")
    if not spec.commercial_allowed and not allow:
        raise NonCommercialLicenseError(
            f"Dataset '{spec.name}' carries license '{spec.license_name}' and is disabled under "
            "DrapeAI's commercial-by-default config. Pass allow_non_commercial_research=True "
            "(or set DRAPEAI_ALLOW_NON_COMMERCIAL_RESEARCH=true) for internal research only."
        )
    return spec


def load_custom_dataset_rows(dataset_dir: Path) -> list[dict[str, str]]:
    """Load annotation CSV rows from a commercial-safe custom dataset directory."""
    csv_path = dataset_dir / "annotations.csv"
    if not csv_path.is_file():
        raise FileNotFoundError(f"Missing custom dataset CSV: {csv_path}")
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))
