"""Multi-garment region detection for full-body & multi-piece outfit photos."""

from __future__ import annotations

import io
import logging
from typing import Any

import numpy as np
from PIL import Image
from pydantic import BaseModel, Field

from drape_ml.color import extract_dominant_colors
from drape_ml.datasets import DEFAULT_DETECTOR_BACKBONE, validate_backbone_license
from drape_ml.interfaces import ColorPrediction
from drape_ml.segmentation import SalientGarmentSegmenter

logger = logging.getLogger(__name__)


class DetectedGarmentRegion(BaseModel):
    region_id: str
    slot: str
    bbox_xyxy: list[float] = Field(min_length=4, max_length=4)
    foreground_ratio: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    dominant_colors: list[ColorPrediction] = Field(default_factory=list)
    suggested_label: str | None = None
    crop_bytes: bytes | None = Field(default=None, exclude=True)


class MultiGarmentDetectionResult(BaseModel):
    regions: list[DetectedGarmentRegion]
    is_multi_garment: bool
    detector_name: str

    def to_metadata_list(self) -> list[dict[str, Any]]:
        """Return JSON-serializable summaries for API scan.context without binary crops."""
        return [
            {
                "region_id": r.region_id,
                "slot": r.slot,
                "bbox_xyxy": r.bbox_xyxy,
                "foreground_ratio": r.foreground_ratio,
                "confidence": r.confidence,
                "suggested_label": r.suggested_label,
                "dominant_colors": [c.model_dump() for c in r.dominant_colors],
            }
            for r in self.regions
        ]


def _crop_and_extract_region(
    rgb_img: Image.Image,
    mask_full: np.ndarray,
    box_px: tuple[int, int, int, int],
    *,
    region_id: str,
    slot: str,
    confidence: float,
    suggested_label: str | None = None,
) -> DetectedGarmentRegion:
    x1, y1, x2, y2 = box_px
    orig_w, orig_h = rgb_img.size
    cx1 = max(0, min(orig_w - 1, x1))
    cy1 = max(0, min(orig_h - 1, y1))
    cx2 = max(cx1 + 1, min(orig_w, x2))
    cy2 = max(cy1 + 1, min(orig_h, y2))

    crop_img = rgb_img.crop((cx1, cy1, cx2, cy2))
    c_buf = io.BytesIO()
    crop_img.save(c_buf, format="PNG")
    crop_bytes = c_buf.getvalue()

    sub_mask = mask_full[cy1:cy2, cx1:cx2]
    m_buf = io.BytesIO()
    Image.fromarray((sub_mask.astype(np.uint8) * 255), mode="L").save(m_buf, format="PNG")
    colors = extract_dominant_colors(crop_bytes, mask_png_bytes=m_buf.getvalue(), max_colors=2)

    fg_area = float(np.sum(sub_mask)) / float(max(orig_w * orig_h, 1))
    return DetectedGarmentRegion(
        region_id=region_id,
        slot=slot,
        bbox_xyxy=[round(float(cx1), 1), round(float(cy1), 1), round(float(cx2), 1), round(float(cy2), 1)],
        foreground_ratio=round(max(0.0, min(1.0, fg_area)), 4),
        confidence=round(confidence, 3),
        dominant_colors=colors,
        suggested_label=suggested_label,
        crop_bytes=crop_bytes,
    )


class SalientMultiGarmentDetector:
    """CPU silhouette + vertical color/texture boundary splitter for upper + bottom outfit photos."""

    def __init__(self, *, min_split_color_delta: float = 36.0) -> None:
        self.min_split_color_delta = min_split_color_delta
        self._segmenter = SalientGarmentSegmenter()

    def detect(self, image_bytes: bytes) -> MultiGarmentDetectionResult:
        seg = self._segmenter.segment(image_bytes)
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            orig_w, orig_h = rgb.size
            arr = np.asarray(rgb, dtype=np.float32)

        if seg.mask_png_bytes is not None:
            with Image.open(io.BytesIO(seg.mask_png_bytes)) as m_img:
                mask_full = np.asarray(m_img.convert("L").resize((orig_w, orig_h), Image.Resampling.NEAREST)) >= 128
        else:
            mask_full = np.ones((orig_h, orig_w), dtype=bool)

        bx1, by1, bx2, by2 = (round(v) for v in seg.bbox_xyxy)
        bw = max(1, bx2 - bx1)
        bh = max(1, by2 - by1)
        aspect = bh / float(bw)

        # Look for a clear horizontal boundary separating upper & bottom pieces in tall full-body shots
        best_split_y: int | None = None
        best_delta = 0.0
        if aspect >= 1.10 and bh >= 64:
            row_means = np.zeros((orig_h, 3), dtype=np.float32)
            row_valid = np.zeros(orig_h, dtype=bool)
            for y in range(by1, by2):
                fg_row = arr[y, bx1:bx2][mask_full[y, bx1:bx2]]
                if len(fg_row) >= max(4, bw // 10):
                    row_means[y] = np.mean(fg_row, axis=0)
                    row_valid[y] = True

            y_start = by1 + int(bh * 0.30)
            y_end = by1 + int(bh * 0.72)
            win = max(6, bh // 18)
            for y in range(y_start, y_end):
                up_mask = row_valid[max(by1, y - win) : y]
                lo_mask = row_valid[y : min(by2, y + win)]
                if not np.any(up_mask) or not np.any(lo_mask):
                    continue
                up_rgb = np.mean(row_means[max(by1, y - win) : y][up_mask], axis=0)
                lo_rgb = np.mean(row_means[y : min(by2, y + win)][lo_mask], axis=0)
                delta = float(np.linalg.norm(up_rgb - lo_rgb))
                if delta > best_delta:
                    best_delta = delta
                    best_split_y = y

        if best_split_y is not None and best_delta >= self.min_split_color_delta:
            conf_split = min(0.92, 0.65 + (best_delta - self.min_split_color_delta) / 160.0)
            upper = _crop_and_extract_region(
                rgb,
                mask_full,
                (bx1, by1, bx2, best_split_y),
                region_id="region_1_upper",
                slot="upper",
                confidence=conf_split,
            )
            bottom = _crop_and_extract_region(
                rgb,
                mask_full,
                (bx1, best_split_y, bx2, by2),
                region_id="region_2_bottom",
                slot="bottom",
                confidence=conf_split,
            )
            return MultiGarmentDetectionResult(
                regions=[upper, bottom],
                is_multi_garment=True,
                detector_name="salient-multi-garment-v1",
            )

        single_slot = "full_body" if aspect >= 1.5 else "upper"
        primary = _crop_and_extract_region(
            rgb,
            mask_full,
            (bx1, by1, bx2, by2),
            region_id="region_1_primary",
            slot=single_slot,
            confidence=seg.confidence,
        )
        return MultiGarmentDetectionResult(
            regions=[primary],
            is_multi_garment=False,
            detector_name="salient-multi-garment-v1",
        )


class HFMultiGarmentDetector:
    """Apache-2.0 RT-DETR multi-garment detector with offline salient multi-region fallback."""

    def __init__(
        self,
        model_id: str = DEFAULT_DETECTOR_BACKBONE,
        *,
        allow_non_commercial: bool = False,
        fallback_to_salient: bool = True,
        local_files_only: bool | None = None,
        score_threshold: float = 0.45,
        device: str = "cpu",
        processor: Any | None = None,
        model: Any | None = None,
    ) -> None:
        self.backbone_spec = validate_backbone_license(model_id, allow_non_commercial=allow_non_commercial)
        self.model_id = model_id
        self.fallback_to_salient = fallback_to_salient
        self.local_files_only = fallback_to_salient if local_files_only is None else local_files_only
        self.score_threshold = score_threshold
        self.device = device
        self._processor = processor
        self._model = model
        self._salient = SalientMultiGarmentDetector()

    def _load_model(self) -> tuple[Any, Any]:
        if self._processor is not None and self._model is not None:
            return self._processor, self._model

        from transformers import AutoImageProcessor, AutoModelForObjectDetection

        self._processor = AutoImageProcessor.from_pretrained(self.model_id, local_files_only=self.local_files_only)
        self._model = AutoModelForObjectDetection.from_pretrained(self.model_id, local_files_only=self.local_files_only)
        self._model.to(self.device)
        self._model.eval()
        return self._processor, self._model

    def detect(self, image_bytes: bytes) -> MultiGarmentDetectionResult:
        try:
            import torch

            processor, model = self._load_model()
            with Image.open(io.BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                orig_w, orig_h = rgb.size

            inputs = processor(images=rgb, return_tensors="pt")
            if hasattr(inputs, "to"):
                inputs = inputs.to(self.device)
            elif isinstance(inputs, dict):
                inputs = {k: (v.to(self.device) if hasattr(v, "to") else v) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = model(**inputs)

            target_sizes = torch.tensor([[orig_h, orig_w]])
            processed = processor.post_process_object_detection(
                outputs, threshold=self.score_threshold, target_sizes=target_sizes
            )[0]
            boxes = processed["boxes"].detach().cpu().numpy()
            scores = processed["scores"].detach().cpu().numpy()
            labels = processed["labels"].detach().cpu().numpy()
            if len(boxes) == 0:
                raise RuntimeError("No object detection boxes exceeded threshold.")

            id2label = getattr(getattr(model, "config", None), "id2label", {}) or {}
            mask_all = np.ones((orig_h, orig_w), dtype=bool)
            regions: list[DetectedGarmentRegion] = []
            for idx, (box, sc, lbl_idx) in enumerate(zip(boxes, scores, labels, strict=True)):
                x1, y1, x2, y2 = (round(v) for v in box.tolist())
                cy_norm = ((y1 + y2) * 0.5) / max(orig_h, 1)
                slot = "upper" if cy_norm < 0.52 else "bottom"
                lbl_name = str(id2label.get(int(lbl_idx), "garment"))
                regions.append(
                    _crop_and_extract_region(
                        rgb,
                        mask_all,
                        (x1, y1, x2, y2),
                        region_id=f"det_{idx + 1}_{slot}",
                        slot=slot,
                        confidence=float(sc),
                        suggested_label=lbl_name,
                    )
                )

            return MultiGarmentDetectionResult(
                regions=regions,
                is_multi_garment=len(regions) > 1,
                detector_name=self.model_id,
            )
        except Exception as exc:
            if self.fallback_to_salient:
                logger.warning(
                    "HFMultiGarmentDetector (%s) unavailable (%s); falling back to SalientMultiGarmentDetector",
                    self.model_id,
                    exc,
                )
                return self._salient.detect(image_bytes)
            raise RuntimeError(f"HFMultiGarmentDetector failed for {self.model_id}: {exc}") from exc
