"""Care-label OCR (PaddleOCR implementation) and fiber-percentage parser."""

from __future__ import annotations

import io
import logging
import re
from typing import Any

import numpy as np
from PIL import Image

from drape_ml.care_symbols import VisualCareSymbolClassifier
from drape_ml.interfaces import CareLabelOCR, CareLabelResult
from drape_ml.stubs import StubCareLabelOCR

logger = logging.getLogger(__name__)

# Ordered longest/most-specific aliases first for clean normalization.
FIBER_ALIASES: tuple[tuple[str, str], ...] = (
    ("murshidabad silk", "murshidabad_silk"),
    ("tussar silk", "tussar"),
    ("tasar silk", "tussar"),
    ("banarasi silk", "banarasi"),
    ("khadi cotton", "khadi"),
    ("handspun khadi", "khadi"),
    ("handloom cotton", "handloom"),
    ("mulberry silk", "silk"),
    ("raw silk", "silk"),
    ("organic cotton", "cotton"),
    ("combed cotton", "cotton"),
    ("supima cotton", "cotton"),
    ("recycled polyester", "polyester"),
    ("merino wool", "wool"),
    ("khadi", "khadi"),
    ("muslin", "muslin"),
    ("mulmul", "muslin"),
    ("tussar", "tussar"),
    ("tasar", "tussar"),
    ("banarasi", "banarasi"),
    ("banaras", "banarasi"),
    ("jamdani", "jamdani"),
    ("chanderi", "chanderi"),
    ("kanjeevaram", "kanjeevaram"),
    ("handloom", "handloom"),
    ("cotton", "cotton"),
    ("coton", "cotton"),
    ("baumwolle", "cotton"),
    ("polyester", "polyester"),
    ("poly", "polyester"),
    ("silk", "silk"),
    ("soie", "silk"),
    ("linen", "linen"),
    ("flax", "linen"),
    ("lin", "linen"),
    ("wool", "wool"),
    ("merino", "wool"),
    ("cashmere", "cashmere"),
    ("pashmina", "cashmere"),
    ("viscose", "viscose"),
    ("rayon", "rayon"),
    ("modal", "viscose"),
    ("lyocell", "viscose"),
    ("tencel", "viscose"),
    ("nylon", "nylon"),
    ("polyamide", "nylon"),
    ("elastane", "elastane"),
    ("spandex", "elastane"),
    ("lycra", "elastane"),
    ("acrylic", "acrylic"),
    ("zari", "zari"),
    ("metallic", "zari"),
)

CARE_INSTRUCTION_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bhand\s*wash\s*cold\b|\bcold\s*hand\s*wash\b", "hand_wash_cold"),
    (r"\bmachine\s*wash\s*cold\b|\bwash\s*at\s*30\b|\b30\s*°?\s*c\b", "machine_wash_cold"),
    (r"\bmachine\s*wash\s*warm\b|\b40\s*°?\s*c\b", "machine_wash_warm"),
    (r"\bdry\s*clean\s*only\b|\bspecialist\s*dry\s*clean\b", "dry_clean_only"),
    (r"\bdry\s*clean\b", "dry_clean"),
    (r"\bdo\s*not\s*bleach\b|\bno\s*bleach\b", "do_not_bleach"),
    (r"\bdo\s*not\s*tumble\s*dry\b|\bno\s*tumble\s*dry\b", "do_not_tumble_dry"),
    (r"\btumble\s*dry\s*low\b", "tumble_dry_low"),
    (r"\bline\s*dry\s*(?:in\s*)?shade\b|\bdry\s*in\s*shade\b", "line_dry_shade"),
    (r"\bflat\s*dry\b|\bdry\s*flat\b", "flat_dry"),
    (r"\bcool\s*iron\b|\blow\s*iron\b|\biron\s*low\b", "low_iron"),
    (r"\bmedium\s*iron\b|\bwarm\s*iron\b", "medium_iron"),
    (r"\bdo\s*not\s*iron\b", "do_not_iron"),
    (r"\bdo\s*not\s*wring\b", "do_not_wring"),
)

_ALIAS_PATTERN = "|".join(re.escape(alias) for alias, _ in FIBER_ALIASES)
_ALIAS_MAP = dict(FIBER_ALIASES)

# Matches "60% cotton" or "60 % tussar silk"
_PCT_BEFORE_FIBER_RE = re.compile(
    rf"(?<!\d)(\d{{1,3}})\s*%\s*(?:pure\s+)?({_ALIAS_PATTERN})\b",
    flags=re.IGNORECASE,
)

# Matches "cotton 60%" or "cotton: 60%"
_FIBER_BEFORE_PCT_RE = re.compile(
    rf"\b({_ALIAS_PATTERN})\s*[:\-]?\s*(\d{{1,3}})\s*%",
    flags=re.IGNORECASE,
)


def _normalize_ocr_text(raw_text: str) -> str:
    """Repair common OCR numeric-vs-letter confusions near percentages."""
    text = raw_text.replace("\n", " ").replace("\r", " ")
    # e.g., "1OO% Cotton" or "6O% Polyester" -> "100% Cotton", "60% Polyester"
    text = re.sub(r"(?<=\d)[Oo]{1,2}(?=\s*%)", lambda m: "0" * len(m.group(0)), text)
    text = re.sub(r"\b[Il](?=\d{1,2}\s*%)", "1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _select_primary_section(normalized_text: str) -> str:
    """When both SHELL/BODY and LINING appear, extract the main shell text for fiber blend."""
    lower = normalized_text.lower()
    lining_match = re.search(r"\b(?:lining|trim|contrast)\s*[:\-]", lower)
    if lining_match and lining_match.start() > 5:
        shell_part = normalized_text[: lining_match.start()].strip()
        if re.search(r"\d{1,3}\s*%", shell_part):
            return shell_part
    return normalized_text


def parse_care_label_text(
    raw_text: str,
    line_confidences: list[float] | None = None,
    model_name: str = "paddleocr",
) -> CareLabelResult:
    """Parse fiber percentages and care symbols from OCR-extracted label text."""
    normalized = _normalize_ocr_text(raw_text)
    primary_section = _select_primary_section(normalized)

    composition: dict[str, int] = {}

    for match in _PCT_BEFORE_FIBER_RE.finditer(primary_section):
        pct = int(match.group(1))
        alias = match.group(2).lower()
        canonical = _ALIAS_MAP.get(alias, alias)
        if 1 <= pct <= 100:
            composition[canonical] = min(100, composition.get(canonical, 0) + pct)

    # Also parse fiber-before-percentage when not already captured
    if not composition or sum(composition.values()) < 100:
        for match in _FIBER_BEFORE_PCT_RE.finditer(primary_section):
            alias = match.group(1).lower()
            pct = int(match.group(2))
            canonical = _ALIAS_MAP.get(alias, alias)
            if 1 <= pct <= 100 and canonical not in composition:
                composition[canonical] = min(100, pct)

    # Fallback: if text names a single canonical textile without numeric % (e.g., "100% Pure Khadi")
    if not composition:
        lower_sec = primary_section.lower()
        for alias, canonical in FIBER_ALIASES:
            if re.search(rf"\b{re.escape(alias)}\b", lower_sec):
                if "100%" in lower_sec:
                    composition[canonical] = 100
                break

    # Detect care symbols across the full label text
    care_symbols: list[str] = []
    lower_full = normalized.lower()
    for pattern, symbol in CARE_INSTRUCTION_PATTERNS:
        if re.search(pattern, lower_full) and symbol not in care_symbols:
            care_symbols.append(symbol)

    if line_confidences:
        avg_ocr_conf = sum(line_confidences) / len(line_confidences)
    else:
        avg_ocr_conf = 0.85 if composition else 0.55

    # Penalize confidence slightly if percentages are present but don't sum close to 100
    total_pct = sum(composition.values())
    if composition and abs(total_pct - 100) <= 2:
        final_conf = min(0.98, round(avg_ocr_conf, 2))
    elif composition:
        final_conf = min(0.82, round(avg_ocr_conf * 0.85, 2))
    else:
        final_conf = round(min(0.60, avg_ocr_conf * 0.65), 2)

    return CareLabelResult(
        raw_text=normalized,
        fiber_composition=composition,
        care_symbols_detected=care_symbols,
        confidence=max(0.0, min(1.0, final_conf)),
        model_name=model_name,
    )


class PaddleCareLabelOCR(CareLabelOCR):
    """CareLabelOCR backed by PaddleOCR with configurable stub fallback."""

    def __init__(
        self,
        lang: str = "en",
        fallback_to_stub: bool = True,
        ocr_engine: Any | None = None,
        symbol_detector: VisualCareSymbolClassifier | None = None,
    ) -> None:
        self.lang = lang
        self.fallback_to_stub = fallback_to_stub
        self._engine = ocr_engine
        self._symbol_detector = symbol_detector if symbol_detector is not None else VisualCareSymbolClassifier()
        self._stub = StubCareLabelOCR()

    def _get_engine(self) -> Any:
        if self._engine is not None:
            return self._engine
        from paddleocr import PaddleOCR

        try:
            self._engine = PaddleOCR(use_angle_cls=True, lang=self.lang, show_log=False)
        except TypeError:
            # PaddleOCR >= 3.x signature uses use_textline_orientation without show_log
            self._engine = PaddleOCR(use_textline_orientation=True, lang=self.lang)
        return self._engine

    @staticmethod
    def _extract_lines(raw_result: Any) -> tuple[list[str], list[float]]:
        texts: list[str] = []
        confs: list[float] = []
        if not raw_result:
            return texts, confs

        # PaddleOCR 3.x dict / result objects containing rec_texts & rec_scores
        if isinstance(raw_result, list) and raw_result and isinstance(raw_result[0], dict):
            for page in raw_result:
                rec_texts = page.get("rec_texts") or []
                rec_scores = page.get("rec_scores") or []
                for idx, txt in enumerate(rec_texts):
                    if txt:
                        texts.append(str(txt))
                        if idx < len(rec_scores):
                            confs.append(float(rec_scores[idx]))
            return texts, confs

        # PaddleOCR 2.x list of pages: [[[box, (text, conf)], ...]]
        for page in raw_result:
            if not page:
                continue
            for item in page:
                if isinstance(item, (list, tuple)) and len(item) >= 2 and isinstance(item[1], (list, tuple)):
                    txt, score = item[1][0], item[1][1]
                    if txt:
                        texts.append(str(txt))
                        confs.append(float(score))
        return texts, confs

    def _merge_visual_symbols(self, label_image_bytes: bytes, res: CareLabelResult) -> CareLabelResult:
        visual = self._symbol_detector.detect(label_image_bytes)
        if not visual:
            return res
        merged = list(res.care_symbols_detected)
        for item in visual:
            if item.symbol not in merged:
                merged.append(item.symbol)
        best_vis_conf = max(item.confidence for item in visual)
        model_name = res.model_name
        if not res.raw_text and not res.fiber_composition:
            model_name = "visual_care_symbols"
        return CareLabelResult(
            raw_text=res.raw_text,
            fiber_composition=res.fiber_composition,
            care_symbols_detected=merged,
            confidence=max(res.confidence, round(best_vis_conf * 0.85, 2)),
            model_name=model_name,
        )

    def extract(self, label_image_bytes: bytes) -> CareLabelResult:
        try:
            engine = self._get_engine()
            with Image.open(io.BytesIO(label_image_bytes)) as img:
                rgb_arr = np.asarray(img.convert("RGB"))

            if hasattr(engine, "predict"):
                raw_result = engine.predict(rgb_arr)
            else:
                raw_result = engine.ocr(rgb_arr, cls=True)

            lines, confs = self._extract_lines(raw_result)
            joined = " ".join(lines).strip()
            if not joined:
                empty_res = CareLabelResult(
                    raw_text="",
                    fiber_composition={},
                    care_symbols_detected=[],
                    confidence=0.25,
                    model_name="paddleocr",
                )
                return self._merge_visual_symbols(label_image_bytes, empty_res)
            parsed = parse_care_label_text(joined, line_confidences=confs, model_name="paddleocr")
            return self._merge_visual_symbols(label_image_bytes, parsed)
        except Exception as exc:
            if self.fallback_to_stub:
                logger.warning("PaddleOCR unavailable or failed (%s); falling back to StubCareLabelOCR", exc)
                stub_res = self._stub.extract(label_image_bytes)
                # Preserve stub model_name, but attach any visually detected icons when present
                visual = self._symbol_detector.detect(label_image_bytes)
                if visual:
                    merged = list(stub_res.care_symbols_detected)
                    for item in visual:
                        if item.symbol not in merged:
                            merged.append(item.symbol)
                    return stub_res.model_copy(update={"care_symbols_detected": merged})
                return stub_res
            raise RuntimeError(f"PaddleOCR failed: {exc}") from exc
