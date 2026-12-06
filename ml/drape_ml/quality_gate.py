"""Pre-scan image quality & out-of-domain (OOD) garment presence gate."""

from __future__ import annotations

import io
import math
from typing import Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel, Field

from drape_ml.interfaces import GarmentSegmenter
from drape_ml.segmentation import SalientGarmentSegmenter


class InputQualityReport(BaseModel):
    passed: bool
    status: Literal["pass", "warn", "reject"]
    width: int
    height: int
    blur_score: float = Field(ge=0.0)
    mean_brightness: float = Field(ge=0.0, le=255.0)
    foreground_ratio: float = Field(ge=0.0, le=1.0)
    texture_std: float = Field(ge=0.0)
    ood_score: float | None = Field(default=None, ge=-1.0, le=1.0)
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    confidence_multiplier: float = Field(ge=0.1, le=1.0)


def _laplacian_variance(gray_2d: np.ndarray) -> float:
    """Compute variance of the 3x3 discrete Laplacian as a focus/sharpness metric."""
    if gray_2d.shape[0] < 3 or gray_2d.shape[1] < 3:
        return 0.0
    lap = (
        gray_2d[:-2, 1:-1]
        + gray_2d[2:, 1:-1]
        + gray_2d[1:-1, :-2]
        + gray_2d[1:-1, 2:]
        - 4.0 * gray_2d[1:-1, 1:-1]
    )
    return float(np.var(lap))


def _max_cosine_to_prototypes(embedding: list[float], prototypes: list[list[float]]) -> float:
    if not embedding or not prototypes:
        return 0.0
    e = np.asarray(embedding, dtype=np.float32)
    e_norm = float(np.linalg.norm(e))
    if e_norm < 1e-9:
        return 0.0
    e_unit = e / e_norm
    best = -1.0
    for proto in prototypes:
        p = np.asarray(proto, dtype=np.float32)
        if p.shape != e_unit.shape:
            continue
        p_norm = float(np.linalg.norm(p))
        if p_norm < 1e-9:
            continue
        sim = float(np.dot(e_unit, p / p_norm))
        best = max(best, sim)
    return round(best, 4)


def assess_input_quality(
    image_bytes: bytes,
    *,
    min_dimension_px: int = 128,
    blur_warn_threshold: float = 45.0,
    blur_reject_threshold: float = 12.0,
    min_brightness: float = 35.0,
    max_brightness: float = 238.0,
    min_foreground_ratio: float = 0.06,
    max_foreground_ratio: float = 0.96,
    segmenter: GarmentSegmenter | None = None,
    embedding: list[float] | None = None,
    garment_prototypes: list[list[float]] | None = None,
    ood_min_cosine: float = 0.20,
) -> InputQualityReport:
    """Check resolution, sharpness, exposure, garment foreground, and optional embedding OOD."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        orig_w, orig_h = rgb.size
        work = rgb.resize((256, 256), Image.Resampling.BILINEAR)
        arr = np.asarray(work, dtype=np.float32)

    gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    center_gray = gray[48:208, 48:208]
    blur_score = round(_laplacian_variance(center_gray), 2)
    mean_brightness = round(float(np.mean(gray)), 2)
    texture_std = round(float(np.std(center_gray)), 2)

    seg = (segmenter or SalientGarmentSegmenter()).segment(image_bytes)
    fg_ratio = float(seg.foreground_ratio)

    issues: list[str] = []
    recommendations: list[str] = []
    severe = False

    if min(orig_w, orig_h) < min_dimension_px:
        issues.append("too_small")
        recommendations.append(
            f"Image resolution ({orig_w}x{orig_h}) is low; capture at least {min_dimension_px}px on the shortest side."
        )
        if min(orig_w, orig_h) < 64:
            severe = True

    if texture_std < 2.5:
        issues.append("synthetic_or_blank")
        recommendations.append("Image lacks surface detail; ensure the garment fills the frame under even light.")
        severe = True
    elif blur_score < blur_reject_threshold:
        issues.append("blurry")
        recommendations.append("Photo is severely blurry; hold steady and tap the garment to focus before shooting.")
        severe = True
    elif blur_score < blur_warn_threshold:
        issues.append("slightly_blurry")
        recommendations.append("Photo appears slightly soft; sharper focus will improve weave and quality accuracy.")

    if mean_brightness < min_brightness:
        issues.append("underexposed")
        recommendations.append("Photo is too dark; move near indirect daylight or turn on overhead lighting.")
        if mean_brightness < 16.0:
            severe = True
    elif mean_brightness > max_brightness:
        issues.append("overexposed")
        recommendations.append("Photo is overexposed/washed out; avoid direct flash or harsh glare on the fabric.")
        if mean_brightness > 249.0:
            severe = True

    if fg_ratio < min_foreground_ratio or fg_ratio > max_foreground_ratio:
        issues.append("no_clear_garment")
        recommendations.append("Center a single garment cleanly against a contrasting flat or neutral background.")
        if fg_ratio < 0.02:
            severe = True

    ood_score: float | None = None
    if embedding is not None and garment_prototypes:
        ood_score = _max_cosine_to_prototypes(embedding, garment_prototypes)
        if ood_score < ood_min_cosine:
            issues.append("out_of_domain")
            recommendations.append("Upload appears outside garment categories; ensure the garment is clearly visible.")
            severe = True

    if severe:
        status: Literal["pass", "warn", "reject"] = "reject"
    elif issues:
        status = "warn"
    else:
        status = "pass"

    penalty = 0.0
    if "blurry" in issues or "synthetic_or_blank" in issues:
        penalty += 0.25
    elif "slightly_blurry" in issues:
        penalty += 0.10
    if "underexposed" in issues or "overexposed" in issues:
        penalty += 0.12
    if "no_clear_garment" in issues:
        penalty += 0.12
    if "out_of_domain" in issues:
        penalty += 0.30

    conf_mult = round(max(0.45, min(1.0, 1.0 - penalty)), 3)
    if math.isnan(conf_mult):
        conf_mult = 1.0

    return InputQualityReport(
        passed=(status != "reject"),
        status=status,
        width=orig_w,
        height=orig_h,
        blur_score=blur_score,
        mean_brightness=mean_brightness,
        foreground_ratio=round(fg_ratio, 4),
        texture_std=texture_std,
        ood_score=ood_score,
        issues=issues,
        recommendations=recommendations,
        confidence_multiplier=conf_mult,
    )
