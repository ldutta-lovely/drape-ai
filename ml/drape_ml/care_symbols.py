"""Visual ISO/ASTM care-symbol icon extraction, shape/CNN classification, and ONNX export."""

from __future__ import annotations

import io
from collections import deque
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field

CARE_SYMBOL_CLASSES: tuple[str, ...] = (
    "machine_wash_cold",
    "hand_wash_cold",
    "do_not_wash",
    "do_not_bleach",
    "bleach_allowed",
    "tumble_dry_low",
    "do_not_tumble_dry",
    "line_dry_shade",
    "flat_dry",
    "low_iron",
    "medium_iron",
    "do_not_iron",
    "dry_clean",
    "do_not_dry_clean",
)


class DetectedCareSymbol(BaseModel):
    symbol: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox_xyxy: list[float] = Field(min_length=4, max_length=4)
    source: Literal["cnn", "onnx", "shape_heuristic"]


def _otsu_threshold(gray: np.ndarray) -> float:
    hist, _ = np.histogram(gray.ravel(), bins=256, range=(0, 256))
    total = float(gray.size)
    if total <= 0:
        return 128.0
    sum_all = float(np.dot(np.arange(256), hist))
    sum_b = 0.0
    w_b = 0.0
    variances = np.zeros(256, dtype=np.float64)
    for t in range(256):
        w_b += float(hist[t])
        if w_b == 0.0:
            continue
        w_f = total - w_b
        if w_f == 0.0:
            break
        sum_b += float(t * hist[t])
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        variances[t] = w_b * w_f * ((m_b - m_f) ** 2)
    max_var = float(np.max(variances))
    if max_var <= 0.0:
        return 128.0
    # Center of optimal plateau avoids picking the lower boundary on clean bimodal icons.
    best_indices = np.where(variances >= max_var - 1e-6)[0]
    return float((int(best_indices[0]) + int(best_indices[-1])) / 2.0)


def _connected_boxes(binary: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Find connected component bounding boxes (x1, y1, x2, y2) with mild gap dilation."""
    h, w = binary.shape
    # Dilate 1px so disconnected strokes within one icon (e.g. X cross + tub) merge cleanly
    padded = np.pad(binary, 1, mode="constant", constant_values=False)
    dilated = (
        padded[1:-1, 1:-1]
        | padded[:-2, 1:-1]
        | padded[2:, 1:-1]
        | padded[1:-1, :-2]
        | padded[1:-1, 2:]
        | padded[:-2, :-2]
        | padded[:-2, 2:]
        | padded[2:, :-2]
        | padded[2:, 2:]
    )

    visited = np.zeros((h, w), dtype=bool)
    boxes: list[tuple[int, int, int, int]] = []
    for y in range(h):
        for x in range(w):
            if not dilated[y, x] or visited[y, x]:
                continue
            q: deque[tuple[int, int]] = deque([(y, x)])
            visited[y, x] = True
            min_x = max_x = x
            min_y = max_y = y
            while q:
                cy, cx = q.popleft()
                min_x = min(min_x, cx)
                max_x = max(max_x, cx)
                min_y = min(min_y, cy)
                max_y = max(max_y, cy)
                for ny in range(max(0, cy - 1), min(h, cy + 2)):
                    for nx in range(max(0, cx - 1), min(w, cx + 2)):
                        if dilated[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            q.append((ny, nx))
            boxes.append((min_x, min_y, max_x + 1, max_y + 1))
    return boxes


def extract_care_icon_crops(
    label_image_bytes: bytes,
    *,
    patch_size: int = 32,
) -> list[tuple[list[float], np.ndarray]]:
    """Propose square-ish ink icon crops (bbox_xyxy, float32 [patch_size, patch_size]) from a care tag."""
    with Image.open(io.BytesIO(label_image_bytes)) as img:
        gray_img = img.convert("L")
        orig_w, orig_h = gray_img.size
        scale = min(1.0, 280.0 / max(orig_w, orig_h, 1))
        work_w = max(32, round(orig_w * scale))
        work_h = max(32, round(orig_h * scale))
        work_gray = np.asarray(gray_img.resize((work_w, work_h), Image.Resampling.BILINEAR), dtype=np.float32)

    if float(np.std(work_gray)) < 5.0:
        return []

    bg_med = float(np.median(work_gray))
    otsu = _otsu_threshold(work_gray)
    # Dark ink on light tag (or invert if light ink on dark tag)
    if bg_med >= 128.0:
        thresh = min(otsu, bg_med - 24.0)
        ink_mask = work_gray < thresh
    else:
        thresh = max(otsu, bg_med + 24.0)
        ink_mask = work_gray > thresh

    raw_boxes = _connected_boxes(ink_mask)
    crops: list[tuple[list[float], np.ndarray]] = []
    min_dim = max(12, min(work_w, work_h) // 16)

    for x1, y1, x2, y2 in raw_boxes:
        bw = x2 - x1
        bh = y2 - y1
        if bw < min_dim or bh < min_dim:
            continue
        aspect = bw / max(bh, 1)
        if aspect < 0.58 or aspect > 1.75:
            continue
        area_frac = (bw * bh) / float(work_w * work_h)
        if area_frac < 0.006 or area_frac > 0.35:
            continue

        patch_bin = ink_mask[y1:y2, x1:x2]
        ink_ratio = float(np.mean(patch_bin))
        if ink_ratio < 0.06 or ink_ratio > 0.65:
            continue

        pad_x1 = max(0, x1 - 2)
        pad_y1 = max(0, y1 - 2)
        pad_x2 = min(work_w, x2 + 2)
        pad_y2 = min(work_h, y2 + 2)
        sub = ink_mask[pad_y1:pad_y2, pad_x1:pad_x2].astype(np.uint8) * 255
        resized = Image.fromarray(sub, mode="L").resize((patch_size, patch_size), Image.Resampling.BILINEAR)
        patch_arr = (np.asarray(resized, dtype=np.float32) / 255.0)
        orig_box = [
            round(x1 / work_w * orig_w, 1),
            round(y1 / work_h * orig_h, 1),
            round(x2 / work_w * orig_w, 1),
            round(y2 / work_h * orig_h, 1),
        ]
        crops.append((orig_box, patch_arr))

    crops.sort(key=lambda item: (item[0][1] // 40, item[0][0]))
    return crops


_ISO_TEMPLATE_BANK: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None


def _dilate_binary_3x3(arr: np.ndarray) -> np.ndarray:
    p = np.pad(arr, 1, mode="constant", constant_values=0.0)
    return np.maximum.reduce(
        [
            p[1:-1, 1:-1],
            p[:-2, 1:-1],
            p[2:, 1:-1],
            p[1:-1, :-2],
            p[1:-1, 2:],
            p[:-2, :-2],
            p[:-2, 2:],
            p[2:, :-2],
            p[2:, 2:],
        ]
    )


def _get_iso_template_bank() -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    global _ISO_TEMPLATE_BANK
    if _ISO_TEMPLATE_BANK is not None:
        return _ISO_TEMPLATE_BANK
    bank: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for sym in CARE_SYMBOL_CLASSES:
        tmpl_img = render_iso_care_symbol(sym, size=64)
        arr = np.asarray(tmpl_img, dtype=np.float32)
        ink = (arr < 140.0).astype(np.float32)
        ys, xs = np.where(ink > 0.5)
        if len(xs) > 0:
            y1 = max(0, int(ys.min()) - 2)
            y2 = min(64, int(ys.max()) + 3)
            x1 = max(0, int(xs.min()) - 2)
            x2 = min(64, int(xs.max()) + 3)
            crop = ink[y1:y2, x1:x2]
        else:
            crop = ink
        patch = (
            np.asarray(
                Image.fromarray((crop * 255).astype(np.uint8), mode="L").resize((32, 32), Image.Resampling.BILINEAR),
                dtype=np.float32,
            )
            / 255.0
        )
        t_bin = (patch > 0.25).astype(np.float32)
        soft = _dilate_binary_3x3(t_bin)
        centered = patch - float(np.mean(patch))
        c_norm = float(np.linalg.norm(centered)) or 1.0
        bank[sym] = (centered / c_norm, t_bin, soft)
    _ISO_TEMPLATE_BANK = bank
    return bank


def _classify_icon_heuristic(patch: np.ndarray) -> tuple[str, float]:
    """Classify a normalized 32x32 ink-foreground ISO care-symbol patch via zero-mean template correlation."""
    ink = (patch > 0.25).astype(np.float32)
    ink_sum = float(np.sum(ink))
    if ink_sum < 6.0:
        return "machine_wash_cold", 0.30

    p_centered = patch - float(np.mean(patch))
    p_norm = float(np.linalg.norm(p_centered)) or 1.0
    p_unit = p_centered / p_norm
    p_soft = _dilate_binary_3x3(ink)

    bank = _get_iso_template_bank()
    best_sym = "machine_wash_cold"
    best_score = -1.0
    for sym, (tmpl_unit, tmpl_bin, tmpl_soft) in bank.items():
        corr = float(np.sum(p_unit * tmpl_unit))
        prec = float(np.sum(ink * tmpl_soft)) / max(ink_sum, 1.0)
        rec = float(np.sum(tmpl_bin * p_soft)) / max(float(np.sum(tmpl_bin)), 1.0)
        f1_soft = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0.0 else 0.0
        score = 0.55 * corr + 0.45 * f1_soft
        if score > best_score:
            best_score = score
            best_sym = sym

    conf = round(float(np.clip(best_score, 0.35, 0.95)), 3)
    return best_sym, conf


def build_care_symbol_cnn(num_classes: int = len(CARE_SYMBOL_CLASSES), seed: int = 42) -> Any:
    """Build lightweight 32x32 grayscale CareSymbolCNN."""
    import torch
    from torch import nn

    torch.manual_seed(seed)

    class CareSymbolCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.features = nn.Sequential(
                nn.Conv2d(1, 16, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.MaxPool2d(2),
                nn.Conv2d(16, 32, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.MaxPool2d(2),
                nn.Conv2d(32, 48, kernel_size=3, padding=1),
                nn.ReLU(),
                nn.AdaptiveAvgPool2d(1),
            )
            self.head = nn.Linear(48, num_classes)

        def forward(self, icon_patches: torch.Tensor) -> torch.Tensor:
            feat = self.features(icon_patches).flatten(1)
            return self.head(feat)

    net = CareSymbolCNN()
    net.eval()
    return net


def export_care_symbol_to_onnx(
    output_path: Path,
    *,
    model: Any | None = None,
    opset_version: int = 18,
) -> tuple[Path, float]:
    """Export CareSymbolCNN to ONNX and verify PyTorch vs ONNXRuntime parity."""
    import onnxruntime as ort
    import torch

    net = model if model is not None else build_care_symbol_cnn()
    net.eval()
    dummy = torch.randn(1, 1, 32, 32, dtype=torch.float32)
    with torch.no_grad():
        t_out = net(dummy).cpu().numpy()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    export_dummy = torch.randn(2, 1, 32, 32, dtype=torch.float32)
    torch.onnx.export(
        net,
        (export_dummy,),
        str(output_path),
        input_names=["icon_patches"],
        output_names=["symbol_logits"],
        dynamic_shapes=({0: torch.export.Dim.AUTO},),
        opset_version=max(18, opset_version),
        dynamo=True,
        external_data=False,
    )
    sess = ort.InferenceSession(str(output_path), providers=["CPUExecutionProvider"])
    o_out = sess.run(None, {"icon_patches": dummy.numpy()})[0]
    max_diff = float(np.max(np.abs(t_out - o_out)))
    return output_path, max_diff


def render_iso_care_symbol(symbol: str, *, size: int = 64) -> Image.Image:
    """Render a clean synthetic ISO-3758 care symbol icon for testing and baseline probes."""
    img = Image.new("L", (size, size), 250)
    draw = ImageDraw.Draw(img)
    ink = 15
    w = max(2, size // 16)
    m = size // 6
    s2 = size - m

    if symbol in {"bleach_allowed", "do_not_bleach"}:
        draw.polygon([(size // 2, m), (s2, s2), (m, s2)], outline=ink, width=w)
    elif symbol in {"dry_clean", "do_not_dry_clean"}:
        draw.ellipse([m, m, s2, s2], outline=ink, width=w)
    elif symbol in {"machine_wash_cold", "hand_wash_cold", "do_not_wash"}:
        draw.line([(m, m + 4), (m + 4, s2), (s2 - 4, s2), (s2, m + 4)], fill=ink, width=w)
        draw.line([(m + 3, size // 2 - 2), (s2 - 3, size // 2 - 2)], fill=ink, width=max(1, w - 1))
        if symbol == "hand_wash_cold":
            draw.rectangle([size // 2 - 3, m, size // 2 + 3, size // 2], fill=ink)
    elif symbol in {"low_iron", "medium_iron", "do_not_iron"}:
        draw.line([(m, s2), (s2, s2), (s2 - 4, size // 2), (m + 8, size // 2), (m, s2)], fill=ink, width=w)
        draw.line([(m + 10, size // 2), (m + 14, m + 6), (s2 - 10, m + 6)], fill=ink, width=w)
        if symbol == "medium_iron":
            r = max(2, size // 22)
            draw.ellipse([size // 2 - 5 - r, size * 3 // 4 - r, size // 2 - 5 + r, size * 3 // 4 + r], fill=ink)
            draw.ellipse([size // 2 + 5 - r, size * 3 // 4 - r, size // 2 + 5 + r, size * 3 // 4 + r], fill=ink)
    else:
        draw.rectangle([m, m, s2, s2], outline=ink, width=w)
        if symbol in {"tumble_dry_low", "do_not_tumble_dry"}:
            draw.ellipse([m + 4, m + 4, s2 - 4, s2 - 4], outline=ink, width=max(1, w - 1))
        elif symbol == "flat_dry":
            draw.line([(m + 6, size // 2), (s2 - 6, size // 2)], fill=ink, width=w)
        elif symbol == "line_dry_shade":
            draw.line([(size // 2, m + 4), (size // 2, s2 - 4)], fill=ink, width=w)

    if symbol.startswith("do_not_"):
        draw.line([(m - 2, m - 2), (s2 + 2, s2 + 2)], fill=ink, width=w)
        draw.line([(s2 + 2, m - 2), (m - 2, s2 + 2)], fill=ink, width=w)
    return img


class VisualCareSymbolClassifier:
    """Detects ISO/ASTM care symbols in label photos using ONNX/CNN or shape heuristics."""

    def __init__(
        self,
        *,
        onnx_path: Path | None = None,
        model: Any | None = None,
        min_confidence: float = 0.60,
    ) -> None:
        self.min_confidence = min_confidence
        self._ort_session: Any | None = None
        self._torch_model: Any | None = model
        if onnx_path is not None:
            import onnxruntime as ort

            self._ort_session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        elif self._torch_model is not None:
            self._torch_model.eval()

    def detect(self, label_image_bytes: bytes) -> list[DetectedCareSymbol]:
        crops = extract_care_icon_crops(label_image_bytes, patch_size=32)
        if not crops:
            return []

        results: list[DetectedCareSymbol] = []
        if self._ort_session is not None or self._torch_model is not None:
            batch = np.stack([c[1][None, ...] for c in crops], axis=0).astype(np.float32)
            if self._ort_session is not None:
                logits = self._ort_session.run(None, {"icon_patches": batch})[0]
                src: Literal["cnn", "onnx"] = "onnx"
            else:
                import torch

                with torch.no_grad():
                    logits = self._torch_model(torch.from_numpy(batch)).cpu().numpy()
                src = "cnn"
            for (bbox, _), row_log in zip(crops, logits, strict=True):
                shifted = row_log - np.max(row_log)
                probs = np.exp(shifted) / np.sum(np.exp(shifted))
                idx = int(np.argmax(probs))
                conf = round(float(probs[idx]), 3)
                if conf >= self.min_confidence:
                    results.append(
                        DetectedCareSymbol(
                            symbol=CARE_SYMBOL_CLASSES[idx],
                            confidence=conf,
                            bbox_xyxy=bbox,
                            source=src,
                        )
                    )
            return results

        for bbox, patch in crops:
            sym, conf = _classify_icon_heuristic(patch)
            if conf >= self.min_confidence:
                results.append(
                    DetectedCareSymbol(
                        symbol=sym,
                        confidence=round(conf, 3),
                        bbox_xyxy=bbox,
                        source="shape_heuristic",
                    )
                )
        return results
