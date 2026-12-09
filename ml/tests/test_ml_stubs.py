import io
import math

from drape_ml import (
    SOUTH_ASIAN_GARMENTS,
    SOUTH_ASIAN_TEXTILES,
    StubAttributeClassifier,
    StubCareLabelOCR,
    StubFabricClassifier,
    StubGarmentEmbedder,
    StubGarmentSegmenter,
    StubOutfitCompatibilityRanker,
    StubQualityAssessor,
)
from drape_ml.taxonomy import EMBEDDING_DIM
from PIL import Image


def _make_sample_image(width: int = 240, height: int = 360, color: tuple[int, int, int] = (34, 58, 112)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_taxonomy_includes_south_asian_garments_and_textiles() -> None:
    for garment in ("saree", "kurta", "lehenga", "salwar", "dhoti"):
        assert garment in SOUTH_ASIAN_GARMENTS
    for textile in ("cotton", "khadi", "muslin", "tussar", "murshidabad_silk", "handloom", "banarasi", "jamdani"):
        if textile != "cotton":
            assert textile in SOUTH_ASIAN_TEXTILES


def test_stub_pipeline_outputs_and_ocr_fusion() -> None:
    primary = _make_sample_image()
    macro = _make_sample_image(180, 180, (42, 66, 120))
    label = _make_sample_image(160, 120, (240, 240, 240))

    seg = StubGarmentSegmenter().segment(primary)
    assert len(seg.bbox_xyxy) == 4
    assert seg.mask_png_bytes is not None

    attrs = StubAttributeClassifier().predict(primary, context={"notes": "indigo kurta"})
    assert attrs.garment_type == "kurta"
    assert attrs.cultural_category == "south_asian"

    ocr = StubCareLabelOCR().extract(label)
    fabric_no_ocr = StubFabricClassifier().predict(primary)
    fabric_with_ocr = StubFabricClassifier().predict(primary, macro_image_bytes=macro, label_result=ocr)
    assert fabric_with_ocr.ocr_fused is True
    assert fabric_with_ocr.confidence > fabric_no_ocr.confidence
    assert fabric_with_ocr.is_estimated is True

    quality_no_macro = StubQualityAssessor().assess(primary, fabric=fabric_no_ocr)
    quality_with_macro = StubQualityAssessor().assess(primary, macro_image_bytes=macro, fabric=fabric_with_ocr)
    assert quality_with_macro.overall_confidence > quality_no_macro.overall_confidence
    assert quality_no_macro.macro_used is False
    assert any("No macro close-up" in c for c in quality_no_macro.caveats)

    emb = StubGarmentEmbedder().embed(primary, attributes=attrs)
    assert len(emb) == EMBEDDING_DIM
    norm = math.sqrt(sum(v * v for v in emb))
    assert abs(norm - 1.0) < 1e-3

    # Perceptual stub embeddings preserve color proximity (indigo vs navy > indigo vs red)
    e_anchor = StubGarmentEmbedder().embed(_make_sample_image(64, 64, (32, 54, 110)))
    e_close = StubGarmentEmbedder().embed(_make_sample_image(64, 64, (36, 58, 114)))
    e_far = StubGarmentEmbedder().embed(_make_sample_image(64, 64, (220, 40, 40)))
    cos_close = sum(a * b for a, b in zip(e_anchor, e_close, strict=True))
    cos_far = sum(a * b for a, b in zip(e_anchor, e_far, strict=True))
    assert cos_close > 0.95
    assert cos_close > cos_far

    score = StubOutfitCompatibilityRanker().score(
        attrs,
        fabric_with_ocr,
        {"id": "cand-1", "formality": attrs.formality, "season": "summer", "fabric": "linen"},
    )
    assert 0.0 <= score.compatibility_score <= 1.0
