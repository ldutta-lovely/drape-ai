"""Custom Indian & global garment dataset loader, schema validation, and leakage-free splitting."""

from __future__ import annotations

import csv
import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from drape_ml.datasets import DEFAULT_COMMERCIAL_DATASET, get_dataset_spec
from drape_ml.taxonomy import (
    FABRIC_TYPES,
    FORMALITY_LEVELS,
    GARMENT_TYPES,
    PATTERNS,
    QUALITY_DIMENSIONS,
    SEASONS,
    classify_cultural_category,
)
from PIL import Image, ImageEnhance

IGNORE_INDEX: int = -100

HEAD_TAXONOMIES: dict[str, tuple[str, ...]] = {
    "garment": GARMENT_TYPES,
    "pattern": PATTERNS,
    "formality": FORMALITY_LEVELS,
    "season": SEASONS,
    "fabric": FABRIC_TYPES,
}

_LABEL_INDEX_MAPS: dict[str, dict[str, int]] = {
    head: {label: idx for idx, label in enumerate(labels)}
    for head, labels in HEAD_TAXONOMIES.items()
}

_IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass(frozen=True)
class GarmentSample:
    item_id: str
    group_id: str
    image_path: Path
    macro_image_path: Path | None
    targets: dict[str, int]
    raw_labels: dict[str, str]
    slices: dict[str, str]
    split: str | None = None
    quality_scores: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class GarmentDatasetSplit:
    train: list[GarmentSample]
    val: list[GarmentSample]
    test: list[GarmentSample]
    split_source: str


def _resolve_label_index(
    head: str,
    raw_value: str | None,
    *,
    allow_unknown_labels: bool = False,
) -> tuple[int, str]:
    cleaned = (raw_value or "").strip().lower()
    if not cleaned:
        return IGNORE_INDEX, ""
    idx = _LABEL_INDEX_MAPS[head].get(cleaned)
    if idx is None:
        if allow_unknown_labels:
            return IGNORE_INDEX, cleaned
        raise ValueError(
            f"Unknown {head} label '{cleaned}'. Expected one of: {HEAD_TAXONOMIES[head]}"
        )
    return idx, cleaned


def _resolve_image_path(raw_path: str, base_dir: Path) -> Path:
    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return candidate
    return (base_dir / candidate).resolve()


def load_garment_samples(
    csv_path: Path,
    *,
    image_root: Path | None = None,
    dataset_name: str = DEFAULT_COMMERCIAL_DATASET,
    allow_non_commercial: bool = False,
    allow_unknown_labels: bool = False,
    skip_missing_images: bool = False,
) -> list[GarmentSample]:
    """Load garment annotations matching CUSTOM_INDIAN_GARMENT_SCHEMA.md or gold labels.csv."""
    get_dataset_spec(dataset_name, allow_non_commercial_research=allow_non_commercial)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Annotation CSV not found: {csv_path}")

    base_dir = (image_root or csv_path.parent).resolve()
    samples: list[GarmentSample] = []

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row_idx, row in enumerate(reader):
            item_id = (row.get("item_id") or f"row_{row_idx:05d}").strip()
            raw_img = row.get("primary_image_path") or row.get("image_path") or ""
            if not raw_img.strip():
                raise ValueError(f"Row {item_id} is missing 'primary_image_path' / 'image_path'.")

            img_path = _resolve_image_path(raw_img, base_dir)
            if not img_path.is_file():
                if skip_missing_images:
                    continue
                raise FileNotFoundError(f"Image for item '{item_id}' not found: {img_path}")

            raw_macro = (row.get("macro_image_path") or "").strip()
            macro_path = _resolve_image_path(raw_macro, base_dir) if raw_macro else None

            g_idx, g_raw = _resolve_label_index("garment", row.get("garment_type"), allow_unknown_labels=allow_unknown_labels)
            p_idx, p_raw = _resolve_label_index("pattern", row.get("pattern"), allow_unknown_labels=allow_unknown_labels)
            form_idx, form_raw = _resolve_label_index("formality", row.get("formality"), allow_unknown_labels=allow_unknown_labels)
            s_idx, s_raw = _resolve_label_index("season", row.get("season"), allow_unknown_labels=allow_unknown_labels)
            fab_val = row.get("primary_fabric") if row.get("primary_fabric") is not None else row.get("fabric")
            fab_idx, fab_raw = _resolve_label_index("fabric", fab_val, allow_unknown_labels=allow_unknown_labels)

            cultural = (row.get("cultural_category") or "").strip().lower()
            if not cultural and g_raw:
                cultural = classify_cultural_category(g_raw)

            raw_split = (row.get("split") or "").strip().lower() or None
            if raw_split is not None and raw_split not in {"train", "val", "test"}:
                raise ValueError(f"Row {item_id} has invalid split '{raw_split}'; expected 'train', 'val', or 'test'.")

            group_id = (row.get("group_id") or row.get("consent_release_id") or item_id).strip()
            q_scores: dict[str, float] = {}
            for axis in QUALITY_DIMENSIONS:
                raw_q = (row.get(f"{axis}_score") or "").strip()
                if raw_q:
                    q_scores[axis] = float(raw_q)

            samples.append(
                GarmentSample(
                    item_id=item_id,
                    group_id=group_id,
                    image_path=img_path,
                    macro_image_path=macro_path if macro_path and macro_path.is_file() else None,
                    targets={
                        "garment": g_idx,
                        "pattern": p_idx,
                        "formality": form_idx,
                        "season": s_idx,
                        "fabric": fab_idx,
                    },
                    raw_labels={
                        "garment": g_raw,
                        "pattern": p_raw,
                        "formality": form_raw,
                        "season": s_raw,
                        "fabric": fab_raw,
                    },
                    slices={
                        "cultural_category": cultural or "unknown",
                        "lighting_condition": (row.get("lighting_condition") or "unknown").strip().lower(),
                        "garment_region": (row.get("garment_region") or "unknown").strip().lower(),
                        "monk_skin_tone_bin": (row.get("monk_skin_tone_bin") or "unknown").strip().lower(),
                        "background_type": (row.get("background_type") or "unknown").strip().lower(),
                    },
                    split=raw_split,
                    quality_scores=q_scores,
                )
            )

    if not samples:
        raise ValueError(f"No valid garment samples loaded from {csv_path}")
    return samples


def split_samples_grouped_stratified(
    samples: list[GarmentSample],
    *,
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> GarmentDatasetSplit:
    """Split samples into train/val/test without group_id leakage across splits."""
    if not samples:
        raise ValueError("Cannot split empty sample list.")
    if val_ratio <= 0.0 or test_ratio <= 0.0 or (val_ratio + test_ratio) >= 1.0:
        raise ValueError("val_ratio and test_ratio must be > 0 and sum to < 1.0.")

    explicit = {s.split for s in samples if s.split is not None}
    if explicit:
        if any(s.split is None for s in samples):
            raise ValueError("Partial 'split' column found; either populate all rows or omit 'split'.")
        train_s = [s for s in samples if s.split == "train"]
        val_s = [s for s in samples if s.split == "val"]
        test_s = [s for s in samples if s.split == "test"]
        if not train_s or not val_s or not test_s:
            raise ValueError("Explicit 'split' column must contain non-empty 'train', 'val', and 'test' rows.")
        _assert_no_group_leakage(train_s, val_s, test_s)
        return GarmentDatasetSplit(train=train_s, val=val_s, test=test_s, split_source="explicit_csv_split")

    groups: dict[str, list[GarmentSample]] = defaultdict(list)
    for sample in samples:
        groups[sample.group_id].append(sample)

    if len(groups) < 3:
        raise ValueError("Need at least 3 distinct group_ids to build non-empty train, val, and test splits.")

    by_stratum: dict[str, list[list[GarmentSample]]] = defaultdict(list)
    for group_id in sorted(groups):
        grp = groups[group_id]
        stratum = grp[0].raw_labels.get("garment") or grp[0].raw_labels.get("fabric") or "unknown"
        by_stratum[stratum].append(grp)

    rng = random.Random(seed)
    train_groups: list[list[GarmentSample]] = []
    val_groups: list[list[GarmentSample]] = []
    test_groups: list[list[GarmentSample]] = []
    leftover_groups: list[list[GarmentSample]] = []

    for stratum in sorted(by_stratum):
        stratum_groups = list(by_stratum[stratum])
        rng.shuffle(stratum_groups)
        n = len(stratum_groups)
        if n >= 3:
            n_val = max(1, round(n * val_ratio))
            n_test = max(1, round(n * test_ratio))
            while n_val + n_test >= n:
                if n_val >= n_test and n_val > 1:
                    n_val -= 1
                elif n_test > 1:
                    n_test -= 1
                else:
                    break
            val_groups.extend(stratum_groups[:n_val])
            test_groups.extend(stratum_groups[n_val : n_val + n_test])
            train_groups.extend(stratum_groups[n_val + n_test :])
        else:
            leftover_groups.extend(stratum_groups)

    rng.shuffle(leftover_groups)
    for grp in leftover_groups:
        total_g = len(train_groups) + len(val_groups) + len(test_groups) + 1
        if not val_groups or len(val_groups) / total_g < val_ratio:
            val_groups.append(grp)
        elif not test_groups or len(test_groups) / total_g < test_ratio:
            test_groups.append(grp)
        else:
            train_groups.append(grp)

    # Guarantee all three splits are non-empty when >= 3 groups exist.
    for bucket in (val_groups, test_groups):
        if not bucket and len(train_groups) > 1:
            bucket.append(train_groups.pop())
    if not train_groups:
        donor = val_groups if len(val_groups) > len(test_groups) else test_groups
        train_groups.append(donor.pop())

    train_s = [s for grp in train_groups for s in grp]
    val_s = [s for grp in val_groups for s in grp]
    test_s = [s for grp in test_groups for s in grp]
    _assert_no_group_leakage(train_s, val_s, test_s)
    return GarmentDatasetSplit(
        train=train_s,
        val=val_s,
        test=test_s,
        split_source=f"grouped_stratified_seed_{seed}",
    )


def _assert_no_group_leakage(
    train_s: list[GarmentSample],
    val_s: list[GarmentSample],
    test_s: list[GarmentSample],
) -> None:
    g_tr = {s.group_id for s in train_s}
    g_va = {s.group_id for s in val_s}
    g_te = {s.group_id for s in test_s}
    overlap = (g_tr & g_va) | (g_tr & g_te) | (g_va & g_te)
    if overlap:
        raise ValueError(f"Group leakage detected across train/val/test splits for group_ids: {sorted(overlap)[:5]}")


def compute_head_class_weights(
    samples: list[GarmentSample],
    head_name: str,
    *,
    smoothing_power: float = 0.5,
) -> list[float]:
    """Compute smoothed inverse-frequency class weights for imbalanced textile/garment classes."""
    n_classes = len(HEAD_TAXONOMIES[head_name])
    counts = np.zeros(n_classes, dtype=np.float64)
    for sample in samples:
        idx = sample.targets.get(head_name, IGNORE_INDEX)
        if 0 <= idx < n_classes:
            counts[idx] += 1.0

    observed = counts > 0
    if not np.any(observed):
        return [1.0] * n_classes

    total = float(np.sum(counts))
    weights = np.ones(n_classes, dtype=np.float64)
    raw = (total / counts[observed]) ** smoothing_power
    raw /= float(np.mean(raw))
    weights[observed] = raw
    return [round(float(w), 6) for w in weights]


def preprocess_pil_image(
    image: Image.Image,
    *,
    image_size: int = 224,
    augment: bool = False,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Preprocess PIL image to NCHW float32 CHW tensor matching ONNX fast-pass normalization."""
    rgb = image.convert("RGB")
    if augment:
        gen = rng or np.random.default_rng()
        if float(gen.random()) < 0.5:
            rgb = rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        w, h = rgb.size
        scale = float(gen.uniform(0.85, 1.0))
        cw, ch = max(1, round(w * scale)), max(1, round(h * scale))
        if cw < w or ch < h:
            left = int(gen.integers(0, max(1, w - cw + 1)))
            top = int(gen.integers(0, max(1, h - ch + 1)))
            rgb = rgb.crop((left, top, left + cw, top + ch))
        # Mild brightness & contrast jitter only (preserve true textile hue).
        rgb = ImageEnhance.Brightness(rgb).enhance(float(gen.uniform(0.88, 1.12)))
        rgb = ImageEnhance.Contrast(rgb).enhance(float(gen.uniform(0.88, 1.12)))

    resized = rgb.resize((image_size, image_size), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    normed = (arr - _IMAGENET_MEAN) / _IMAGENET_STD
    chw = np.transpose(normed, (2, 0, 1))
    return np.ascontiguousarray(chw, dtype=np.float32)


def create_torch_dataset(
    samples: list[GarmentSample],
    *,
    image_size: int = 224,
    augment: bool = False,
    seed: int = 42,
) -> Any:
    """Create a PyTorch Dataset yielding (pixel_values, targets_dict, index)."""
    import torch
    from torch.utils.data import Dataset

    class _GarmentDataset(Dataset):
        def __init__(self) -> None:
            self.samples = samples
            self.rng = np.random.default_rng(seed)

        def __len__(self) -> int:
            return len(self.samples)

        def __getitem__(self, idx: int) -> tuple[torch.Tensor, dict[str, torch.Tensor], int]:
            sample = self.samples[idx]
            with Image.open(sample.image_path) as img:
                chw = preprocess_pil_image(img, image_size=image_size, augment=augment, rng=self.rng)
            tensor_x = torch.from_numpy(chw)
            tensor_y = {head: torch.tensor(val, dtype=torch.long) for head, val in sample.targets.items()}
            return tensor_x, tensor_y, idx

    return _GarmentDataset()
