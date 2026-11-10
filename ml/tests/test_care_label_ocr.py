import io

import pytest
from drape_ml import PaddleCareLabelOCR, parse_care_label_text
from PIL import Image


def _sample_label_bytes() -> bytes:
    img = Image.new("RGB", (240, 120), (245, 245, 245))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("raw_text", "expected_fibers", "expected_symbols"),
    [
        (
            "60% cotton 40% polyester\nMachine Wash Cold\nDo Not Bleach\nTumble Dry Low",
            {"cotton": 60, "polyester": 40},
            ["machine_wash_cold", "do_not_bleach", "tumble_dry_low"],
        ),
        (
            "100% Pure Khadi Cotton\nHand Wash Cold\nLine Dry in Shade\nCool Iron",
            {"khadi": 100},
            ["hand_wash_cold", "line_dry_shade", "low_iron"],
        ),
        (
            "SHELL: 70% Tussar Silk, 30% Cotton / LINING: 100% Viscose\nDry Clean Only",
            {"tussar": 70, "cotton": 30},
            ["dry_clean_only"],
        ),
        (
            "Cotton: 80%, Nylon: 17%, Elastane: 3%\nDo Not Wring\nFlat Dry",
            {"cotton": 80, "nylon": 17, "elastane": 3},
            ["flat_dry", "do_not_wring"],
        ),
        (
            "55% Linen / 42% Rayon / 3% Spandex\nWarm Iron\nDo Not Tumble Dry",
            {"linen": 55, "rayon": 42, "elastane": 3},
            ["do_not_tumble_dry", "medium_iron"],
        ),
        (
            "85% Banarasi Silk  15% Zari\nSpecialist Dry Clean\nDo Not Iron",
            {"banarasi": 85, "zari": 15},
            ["dry_clean_only", "do_not_iron"],
        ),
        (
            "1OO% Organic Cotton\nHand Wash Cold",
            {"cotton": 100},
            ["hand_wash_cold"],
        ),
    ],
)
def test_parse_care_label_realistic_samples(
    raw_text: str,
    expected_fibers: dict[str, int],
    expected_symbols: list[str],
) -> None:
    res = parse_care_label_text(raw_text, line_confidences=[0.94, 0.90])
    assert res.fiber_composition == expected_fibers
    for sym in expected_symbols:
        assert sym in res.care_symbols_detected
    assert res.confidence >= 0.85


def test_paddle_ocr_v2_engine_extraction() -> None:
    class _FakePaddleV2:
        def ocr(self, arr, cls=True):  # type: ignore[no-untyped-def]
            return [
                [
                    [[[0, 0], [100, 0], [100, 20], [0, 20]], ("60% COTTON 40% POLYESTER", 0.96)],
                    [[[0, 25], [100, 25], [100, 45], [0, 45]], ("MACHINE WASH COLD", 0.92)],
                ]
            ]

    ocr = PaddleCareLabelOCR(fallback_to_stub=False, ocr_engine=_FakePaddleV2())
    res = ocr.extract(_sample_label_bytes())
    assert res.model_name == "paddleocr"
    assert res.fiber_composition == {"cotton": 60, "polyester": 40}
    assert "machine_wash_cold" in res.care_symbols_detected


def test_paddle_ocr_v3_engine_extraction() -> None:
    class _FakePaddleV3:
        def predict(self, arr):  # type: ignore[no-untyped-def]
            return [
                {
                    "rec_texts": ["70% TUSSAR SILK", "30% COTTON", "DRY CLEAN ONLY"],
                    "rec_scores": [0.95, 0.93, 0.91],
                }
            ]

    ocr = PaddleCareLabelOCR(fallback_to_stub=False, ocr_engine=_FakePaddleV3())
    res = ocr.extract(_sample_label_bytes())
    assert res.model_name == "paddleocr"
    assert res.fiber_composition == {"tussar": 70, "cotton": 30}
    assert "dry_clean_only" in res.care_symbols_detected


def test_paddle_ocr_falls_back_to_stub_when_configured() -> None:
    class _BrokenEngine:
        def ocr(self, arr, cls=True):  # type: ignore[no-untyped-def]
            raise RuntimeError("missing native paddle runtime")

    ocr_fallback = PaddleCareLabelOCR(fallback_to_stub=True, ocr_engine=_BrokenEngine())
    res = ocr_fallback.extract(_sample_label_bytes())
    assert res.model_name == "stub-care-label-ocr-v1"
    assert res.fiber_composition == {"cotton": 100}

    ocr_strict = PaddleCareLabelOCR(fallback_to_stub=False, ocr_engine=_BrokenEngine())
    with pytest.raises(RuntimeError):
        ocr_strict.extract(_sample_label_bytes())
