"""Garment foreground segmentation (border-saliency CPU segmenter + Apache-2.0 HF SAM) and masking."""

from __future__ import annotations

import io
import logging
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from drape_ml.datasets import DEFAULT_SEGMENTER_BACKBONE, validate_backbone_license
from drape_ml.interfaces import GarmentSegmenter, SegmentationResult

logger = logging.getLogger(__name__)
_SAM_MODEL_CACHE: dict[tuple[str, str], tuple[Any, Any]] = {}


def _encode_mask_png(mask_u8: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(mask_u8, mode="L").save(buf, format="PNG")
    return buf.getvalue()


def _bbox_from_mask(mask_bool: np.ndarray, orig_w: int, orig_h: int) -> list[float]:
    ys, xs = np.where(mask_bool)
    if len(xs) == 0 or len(ys) == 0:
        return [round(orig_w * 0.12, 1), round(orig_h * 0.08, 1), round(orig_w * 0.88, 1), round(orig_h * 0.92, 1)]
    mh, mw = mask_bool.shape
    x1 = round(float(xs.min()) / mw * orig_w, 1)
    y1 = round(float(ys.min()) / mh * orig_h, 1)
    x2 = round(float(xs.max() + 1) / mw * orig_w, 1)
    y2 = round(float(ys.max() + 1) / mh * orig_h, 1)
    return [max(0.0, x1), max(0.0, y1), min(float(orig_w), x2), min(float(orig_h), y2)]


def apply_foreground_mask(
    image_bytes: bytes,
    mask_png_bytes: bytes,
    *,
    background_rgb: tuple[int, int, int] = (255, 255, 255),
) -> bytes:
    """Composite garment foreground onto a clean neutral background using the segmentation mask."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
    with Image.open(io.BytesIO(mask_png_bytes)) as m_img:
        alpha = m_img.convert("L").resize((w, h), Image.Resampling.BILINEAR)
    bg = Image.new("RGB", (w, h), background_rgb)
    composited = Image.composite(rgb, bg, alpha)
    out = io.BytesIO()
    composited.save(out, format="PNG")
    return out.getvalue()


class SalientGarmentSegmenter(GarmentSegmenter):
    """Fast CPU border-contrast + center-prior foreground garment segmenter (zero external weights)."""

    def __init__(self, work_size: int = 160) -> None:
        self.work_size = work_size

    def segment(self, image_bytes: bytes) -> SegmentationResult:
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            orig_w, orig_h = rgb.size
            small = rgb.resize((self.work_size, self.work_size), Image.Resampling.BILINEAR)
            arr = np.asarray(small, dtype=np.float32)

        h, w, _ = arr.shape
        border_px = max(4, min(h, w) // 12)
        border_samples = np.concatenate(
            [
                arr[:border_px, :, :].reshape(-1, 3),
                arr[-border_px:, :, :].reshape(-1, 3),
                arr[:, :border_px, :].reshape(-1, 3),
                arr[:, -border_px:, :].reshape(-1, 3),
            ],
            axis=0,
        )
        bg_med = np.median(border_samples, axis=0)
        bg_mad = np.maximum(np.median(np.abs(border_samples - bg_med), axis=0), 8.0)

        # Normalized color distance from border background + gentle Gaussian center prior
        dist = np.sqrt(np.mean(((arr - bg_med) / bg_mad) ** 2, axis=2))
        yy, xx = np.mgrid[0:h, 0:w]
        cy, cx = (h - 1) / 2.0, (w - 1) / 2.0
        radial = ((yy - cy) / (h * 0.45)) ** 2 + ((xx - cx) / (w * 0.45)) ** 2
        center_prior = np.exp(-0.5 * radial)

        # If border and center are nearly identical (e.g. solid placeholder card), fall back to center prior.
        if float(np.percentile(dist, 90)) < 1.2:
            mask_bool = center_prior >= 0.45
            confidence = 0.58
        else:
            score = dist * (0.65 + 0.55 * center_prior)
            thresh = max(1.35, float(np.percentile(score, 42)))
            mask_bool = score >= thresh

            # Morphological open/close via Pillow filters to remove isolated speckles
            mask_img = Image.fromarray((mask_bool.astype(np.uint8) * 255), mode="L")
            mask_img = mask_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
            mask_img = mask_img.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
            mask_bool = np.asarray(mask_img, dtype=np.uint8) >= 128

            fg_ratio_raw = float(np.mean(mask_bool))
            if fg_ratio_raw < 0.05 or fg_ratio_raw > 0.94:
                mask_bool = center_prior >= 0.45
                confidence = 0.62
            else:
                border_leak = float(np.mean(mask_bool[:2, :])) + float(np.mean(mask_bool[-2:, :]))
                confidence = round(max(0.55, min(0.92, 0.88 - 0.15 * border_leak)), 3)

        fg_ratio = round(float(np.mean(mask_bool)), 4)
        bbox = _bbox_from_mask(mask_bool, orig_w, orig_h)
        mask_png = _encode_mask_png(mask_bool.astype(np.uint8) * 255)
        return SegmentationResult(
            bbox_xyxy=bbox,
            mask_png_bytes=mask_png,
            foreground_ratio=fg_ratio,
            confidence=confidence,
            model_name="salient-garment-segmenter-v1",
        )


class HFGarmentSegmenter(GarmentSegmenter):
    """Commercially-licensed SAM foreground segmenter with automatic salient fallback."""

    def __init__(
        self,
        model_id: str = DEFAULT_SEGMENTER_BACKBONE,
        *,
        allow_non_commercial: bool = False,
        fallback_to_salient: bool = True,
        local_files_only: bool | None = None,
        device: str = "cpu",
        processor: Any | None = None,
        model: Any | None = None,
    ) -> None:
        self.backbone_spec = validate_backbone_license(model_id, allow_non_commercial=allow_non_commercial)
        self.model_id = model_id
        self.fallback_to_salient = fallback_to_salient
        # In auto-fallback mode, avoid blocking live scans/tests on large network downloads.
        self.local_files_only = fallback_to_salient if local_files_only is None else local_files_only
        self.device = device
        self._processor = processor
        self._model = model
        self._salient = SalientGarmentSegmenter()

    def _load_model(self) -> tuple[Any, Any]:
        if self._processor is not None and self._model is not None:
            return self._processor, self._model

        cache_key = (self.model_id, self.device)
        if cache_key in _SAM_MODEL_CACHE:
            self._processor, self._model = _SAM_MODEL_CACHE[cache_key]
            return self._processor, self._model

        from transformers import SamModel, SamProcessor

        self._processor = SamProcessor.from_pretrained(self.model_id, local_files_only=self.local_files_only)
        self._model = SamModel.from_pretrained(self.model_id, local_files_only=self.local_files_only)
        self._model.to(self.device)
        self._model.eval()
        _SAM_MODEL_CACHE[cache_key] = (self._processor, self._model)
        return self._processor, self._model

    def segment(self, image_bytes: bytes) -> SegmentationResult:
        try:
            import torch

            processor, model = self._load_model()
            with Image.open(io.BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                orig_w, orig_h = rgb.size

            # Central garment box prompt covering inner 80% of the frame
            input_boxes = [[[orig_w * 0.10, orig_h * 0.06, orig_w * 0.90, orig_h * 0.94]]]
            inputs = processor(rgb, input_boxes=input_boxes, return_tensors="pt")
            if hasattr(inputs, "to"):
                inputs = inputs.to(self.device)
            elif isinstance(inputs, dict):
                inputs = {k: (v.to(self.device) if hasattr(v, "to") else v) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = model(**inputs)

            if hasattr(processor, "image_processor") and hasattr(processor.image_processor, "post_process_masks"):
                masks = processor.image_processor.post_process_masks(
                    outputs.pred_masks.cpu(),
                    inputs["original_sizes"].cpu(),
                    inputs["reshaped_input_sizes"].cpu(),
                )
                mask_tensor = masks[0][0]
                iou_scores = outputs.iou_scores[0][0].detach().cpu().numpy()
                best_idx = int(np.argmax(iou_scores))
                best_mask = mask_tensor[best_idx].numpy() > 0.0
                conf = round(float(np.clip(iou_scores[best_idx], 0.0, 1.0)), 3)
            else:
                pred = outputs.pred_masks[0, 0, 0].detach().cpu().numpy()
                best_mask = pred > 0.0
                conf = 0.85

            fg_ratio = round(float(np.mean(best_mask)), 4)
            if fg_ratio < 0.02 or fg_ratio > 0.98:
                raise RuntimeError(f"Degenerate SAM mask foreground_ratio={fg_ratio}")

            mask_u8 = (best_mask.astype(np.uint8) * 255)
            resized_mask = np.asarray(
                Image.fromarray(mask_u8, mode="L").resize((min(orig_w, 256), min(orig_h, 256)), Image.Resampling.NEAREST),
                dtype=np.uint8,
            )
            return SegmentationResult(
                bbox_xyxy=_bbox_from_mask(best_mask, orig_w, orig_h),
                mask_png_bytes=_encode_mask_png(resized_mask),
                foreground_ratio=fg_ratio,
                confidence=conf,
                model_name=self.model_id,
            )
        except Exception as exc:
            if self.fallback_to_salient:
                logger.warning("HFGarmentSegmenter (%s) unavailable (%s); falling back to SalientGarmentSegmenter", self.model_id, exc)
                return self._salient.segment(image_bytes)
            raise RuntimeError(f"HFGarmentSegmenter failed for {self.model_id}: {exc}") from exc
