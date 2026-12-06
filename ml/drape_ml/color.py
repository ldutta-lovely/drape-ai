"""Foreground-masked dominant garment color extraction with gentle white-balance correction."""

from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image

from drape_ml.interfaces import ColorPrediction

_NAMED_PALETTE: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("Charcoal Black", (28, 28, 32)),
    ("Ivory White", (240, 236, 226)),
    ("Slate Grey", (112, 118, 128)),
    ("Crimson Maroon", (128, 28, 42)),
    ("Vermilion Red", (200, 46, 42)),
    ("Blush Rose", (210, 145, 155)),
    ("Terracotta Rust", (176, 86, 52)),
    ("Marigold Gold", (222, 166, 44)),
    ("Mustard Ochre", (184, 142, 46)),
    ("Emerald Green", (32, 118, 72)),
    ("Olive Sage", (108, 124, 82)),
    ("Peacock Teal", (24, 116, 128)),
    ("Indigo Navy", (34, 52, 102)),
    ("Cobalt Blue", (46, 92, 186)),
    ("Plum Violet", (112, 54, 116)),
    ("Camel Beige", (186, 156, 118)),
    ("Espresso Brown", (92, 62, 44)),
)


def nearest_fashion_color_name(r: int, g: int, b: int) -> str:
    """Map an RGB triplet to the nearest human-readable garment color name."""
    best_name = "Slate Grey"
    best_dist = float("inf")
    for name, (pr, pg, pb) in _NAMED_PALETTE:
        # Weighted perceptual RGB distance (green weighted slightly higher)
        dist = 2.0 * (r - pr) ** 2 + 4.0 * (g - pg) ** 2 + 3.0 * (b - pb) ** 2
        if dist < best_dist:
            best_dist = dist
            best_name = name
    return best_name


def _gentle_gray_world(pixels: np.ndarray) -> np.ndarray:
    """Apply capped gray-world white-balance correction to reduce warm/cool lighting casts."""
    if len(pixels) == 0:
        return pixels
    means = np.maximum(np.mean(pixels, axis=0), 12.0)
    gray = float(np.mean(means))
    gains = np.clip(gray / means, 0.85, 1.18)
    return np.clip(pixels * gains, 0.0, 255.0)


def _kmeans_rgb(pixels: np.ndarray, k: int = 2, n_iter: int = 8) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic lightweight k-means on RGB pixels returning (centers, fractions)."""
    if len(pixels) < k:
        center = np.mean(pixels, axis=0, keepdims=True)
        return center, np.array([1.0], dtype=np.float32)

    # Deterministic initialization using brightness quantiles so results are reproducible
    lum = 0.299 * pixels[:, 0] + 0.587 * pixels[:, 1] + 0.114 * pixels[:, 2]
    order = np.argsort(lum)
    q_indices = [int(order[min(len(order) - 1, int((i + 0.5) * len(order) / k))]) for i in range(k)]
    centers = pixels[q_indices].copy()

    labels = np.zeros(len(pixels), dtype=np.int64)
    for _ in range(n_iter):
        dists = np.sum((pixels[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        labels = np.argmin(dists, axis=1)
        new_centers = centers.copy()
        for c in range(k):
            members = pixels[labels == c]
            if len(members) > 0:
                new_centers[c] = np.mean(members, axis=0)
        if np.allclose(new_centers, centers, atol=0.5):
            centers = new_centers
            break
        centers = new_centers

    counts = np.bincount(labels, minlength=k).astype(np.float32)
    fractions = counts / max(float(np.sum(counts)), 1.0)
    sort_idx = np.argsort(-fractions)
    return centers[sort_idx], fractions[sort_idx]


def extract_dominant_colors(
    image_bytes: bytes,
    *,
    mask_png_bytes: bytes | None = None,
    max_colors: int = 2,
    apply_white_balance: bool = True,
) -> list[ColorPrediction]:
    """Extract primary (and optional secondary) garment colors from foreground pixels."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        small = img.convert("RGB").resize((96, 96), Image.Resampling.BILINEAR)
        arr = np.asarray(small, dtype=np.float32)

    if mask_png_bytes is not None:
        with Image.open(io.BytesIO(mask_png_bytes)) as m_img:
            m_small = m_img.convert("L").resize((96, 96), Image.Resampling.NEAREST)
            fg_mask = np.asarray(m_small, dtype=np.uint8) >= 128
    else:
        fg_mask = np.zeros((96, 96), dtype=bool)
        fg_mask[18:78, 24:72] = True

    fg_pixels = arr[fg_mask]
    if len(fg_pixels) < 16:
        fg_pixels = arr.reshape(-1, 3)

    if apply_white_balance:
        fg_pixels = _gentle_gray_world(fg_pixels)

    k = max(1, min(max_colors, 3))
    centers, fractions = _kmeans_rgb(fg_pixels, k=k)

    results: list[ColorPrediction] = []
    primary_rgb = centers[0]
    for idx in range(len(centers)):
        frac = float(fractions[idx])
        if idx > 0:
            if len(results) >= max_colors or frac < 0.18:
                continue
            dist = math.sqrt(float(np.sum((centers[idx] - primary_rgb) ** 2)))
            if dist < 38.0:
                continue
        r, g, b = (int(np.clip(round(v), 0, 255)) for v in centers[idx])
        role = "primary" if idx == 0 else "secondary"
        conf = round(float(np.clip(0.55 + 0.40 * frac, 0.50, 0.95)), 2)
        results.append(
            ColorPrediction(
                name=nearest_fashion_color_name(r, g, b),
                hex=f"#{r:02X}{g:02X}{b:02X}",
                role=role,
                confidence=conf,
            )
        )

    return results
