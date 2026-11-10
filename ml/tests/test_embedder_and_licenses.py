"""Tests for HFGarmentEmbedder, dimension mismatch guard, commercial licenses, and garment discrimination."""

from __future__ import annotations

import csv
import io
import math
import os
from pathlib import Path

import pytest
import torch
from drape_ml import (
    DEFAULT_FAST_PASS_BACKBONE,
    EMBEDDING_DIM,
    HFGarmentEmbedder,
    NonCommercialLicenseError,
    get_dataset_spec,
    is_synthetic_solid_placeholder,
    validate_backbone_license,
)
from PIL import Image, ImageDraw

GOLD_DIR = Path(__file__).resolve().parents[1] / "eval" / "gold"


def _img_bytes(color: tuple[int, int, int] = (34, 58, 112)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (224, 224), color).save(buf, format="JPEG")
    return buf.getvalue()


def _textured_garment_bytes(pattern: str, bg: tuple[int, int, int], fg: tuple[int, int, int]) -> bytes:
    """Render high-contrast structured garment imagery (stripes vs floral/pleats vs checks)."""
    img = Image.new("RGB", (224, 224), (242, 238, 230))
    draw = ImageDraw.Draw(img)
    if pattern == "stripes_kurta":
        draw.rectangle([58, 24, 166, 206], fill=bg)
        for y in range(32, 200, 12):
            draw.line([(58, y), (166, y)], fill=fg, width=3)
    elif pattern == "grid_shirt":
        draw.rectangle([48, 36, 176, 176], fill=bg)
        for x in range(52, 176, 16):
            draw.line([(x, 36), (x, 176)], fill=fg, width=2)
        for y in range(40, 176, 16):
            draw.line([(48, y), (176, y)], fill=fg, width=2)
    else:  # wide_pleated_saree
        draw.polygon([(20, 44), (204, 30), (196, 198), (28, 190)], fill=bg)
        for x in range(36, 190, 18):
            draw.line([(x, 36), (x - 8, 194)], fill=fg, width=4)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _cosine(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def test_commercial_only_license_enforcement() -> None:
    siglip = validate_backbone_license("google/siglip-base-patch16-224")
    assert siglip.license_spdx == "Apache-2.0"
    assert siglip.commercial_allowed is True

    mobilenet = validate_backbone_license(DEFAULT_FAST_PASS_BACKBONE)
    assert mobilenet.license_spdx == "Apache-2.0"
    assert mobilenet.commercial_allowed is True

    custom_ds = get_dataset_spec("custom_indian_garments")
    assert custom_ds.commercial_allowed is True

    for nc_ds in ("deepfashion2", "polyvore_outfits", "minc", "dtd"):
        with pytest.raises(NonCommercialLicenseError):
            get_dataset_spec(nc_ds)
        spec = get_dataset_spec(nc_ds, allow_non_commercial_research=True)
        assert spec.commercial_allowed is False

    with pytest.raises(NonCommercialLicenseError):
        validate_backbone_license("some/non-commercial-model")


def test_hf_embedder_enforces_dimension_alignment_by_default() -> None:
    class _FakeProc:
        def __call__(self, images, return_tensors="pt"):  # type: ignore[no-untyped-def]
            return {"pixel_values": torch.zeros((1, 3, 224, 224), dtype=torch.float32)}

    class _FakeSiglip:
        def __call__(self, **kwargs):  # type: ignore[no-untyped-def]
            class _Out:
                pooler_output = torch.arange(1, 769, dtype=torch.float32).unsqueeze(0)

            return _Out()

    class _FakeDinov2Small:
        def __call__(self, **kwargs):  # type: ignore[no-untyped-def]
            class _Out:
                pooler_output = None
                last_hidden_state = torch.ones((1, 5, 384), dtype=torch.float32)

            return _Out()

    siglip_emb = HFGarmentEmbedder(
        model_id="google/siglip-base-patch16-224",
        fallback_to_stub=False,
        processor=_FakeProc(),
        model=_FakeSiglip(),
    ).embed(_img_bytes())
    assert len(siglip_emb) == EMBEDDING_DIM == 768
    assert abs(math.sqrt(sum(v * v for v in siglip_emb)) - 1.0) < 1e-3

    # Rejecting silent 384->768 zero-padding by default prevents HNSW distortion across models.
    with pytest.raises(ValueError, match="mismatches configured expected_dim"):
        HFGarmentEmbedder(model_id="facebook/dinov2-small", fallback_to_stub=False)

    # Works cleanly when DB dimension matches model natively (expected_dim=384) or explicitly opted in.
    dino_native = HFGarmentEmbedder(
        model_id="facebook/dinov2-small",
        expected_dim=384,
        fallback_to_stub=False,
        processor=_FakeProc(),
        model=_FakeDinov2Small(),
    ).embed(_img_bytes())
    assert len(dino_native) == 384

    dino_padded = HFGarmentEmbedder(
        model_id="facebook/dinov2-small",
        allow_dimension_mismatch=True,
        fallback_to_stub=False,
        processor=_FakeProc(),
        model=_FakeDinov2Small(),
    ).embed(_img_bytes())
    assert len(dino_padded) == 768
    # Intra-model cosine invariance under zero-padding: padded tail carries zeros.
    assert all(v == 0.0 for v in dino_padded[384:])


def test_hf_embedder_falls_back_to_stub_when_configured() -> None:
    class _BrokenProc:
        def __call__(self, images, return_tensors="pt"):  # type: ignore[no-untyped-def]
            raise RuntimeError("offline cache miss")

    fallback = HFGarmentEmbedder(fallback_to_stub=True, processor=_BrokenProc(), model=object())
    vec = fallback.embed(_img_bytes())
    assert len(vec) == 768
    assert abs(math.sqrt(sum(v * v for v in vec)) - 1.0) < 1e-3

    strict = HFGarmentEmbedder(fallback_to_stub=False, processor=_BrokenProc(), model=object())
    with pytest.raises(RuntimeError):
        strict.embed(_img_bytes())


def test_placeholder_detector_flags_dummy_gold_rectangles() -> None:
    img_dir = GOLD_DIR / "images"
    dummy_files = sorted(img_dir.glob("sample_*.jpg"))
    assert len(dummy_files) == 5
    for p in dummy_files:
        assert is_synthetic_solid_placeholder(p.read_bytes()) is True
    assert is_synthetic_solid_placeholder(_textured_garment_bytes("stripes_kurta", (35, 55, 110), (220, 180, 70))) is False


def test_cached_dinov2_discriminates_textured_garment_structures() -> None:
    """Verify real HF DINOv2 features separate distinct silhouettes/textures when model weights are cached."""
    from transformers import AutoImageProcessor, AutoModel

    try:
        proc = AutoImageProcessor.from_pretrained("facebook/dinov2-small", local_files_only=True)
        model = AutoModel.from_pretrained("facebook/dinov2-small", local_files_only=True)
    except Exception:
        pytest.skip("facebook/dinov2-small not cached locally offline.")

    embedder = HFGarmentEmbedder(
        model_id="facebook/dinov2-small",
        expected_dim=384,
        fallback_to_stub=False,
        processor=proc,
        model=model,
    )
    kurta_a = _textured_garment_bytes("stripes_kurta", (35, 55, 110), (215, 215, 225))
    kurta_b = _textured_garment_bytes("stripes_kurta", (40, 62, 118), (225, 225, 232))
    saree_diff = _textured_garment_bytes("wide_pleated_saree", (160, 26, 40), (225, 180, 65))

    emb_ka = embedder.embed(kurta_a)
    emb_kb = embedder.embed(kurta_b)
    emb_saree = embedder.embed(saree_diff)

    sim_same_style = _cosine(emb_ka, emb_kb)
    sim_diff_style = _cosine(emb_ka, emb_saree)
    assert sim_same_style > sim_diff_style + 0.15


def test_gold_images_real_garment_similarity_separation() -> None:
    """Assert clearly different real garments in /ml/eval/gold/images/ have lower similarity than similar ones.

    Automatically activates as soon as non-placeholder photographic garment images
    are placed in /ml/eval/gold/images/ (or fails if DRAPEAI_REQUIRE_REAL_GOLD_IMAGES=true).
    """
    labels_csv = GOLD_DIR / "labels.csv"
    with labels_csv.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    real_items: list[tuple[str, bytes]] = []
    for row in rows:
        p = GOLD_DIR / row["image_path"]
        if p.is_file():
            raw = p.read_bytes()
            if not is_synthetic_solid_placeholder(raw):
                real_items.append((row["garment_type"].strip().lower(), raw))

    # Also inspect any standalone real garment photos dropped into images/ even before labels.csv update
    known_paths = {GOLD_DIR / r["image_path"] for r in rows}
    for p in sorted((GOLD_DIR / "images").iterdir()):
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and p not in known_paths:
            raw = p.read_bytes()
            if not is_synthetic_solid_placeholder(raw):
                real_items.append((p.stem.lower(), raw))

    distinct_types = {gtype for gtype, _ in real_items}
    if len(distinct_types) < 2:
        msg = (
            "/ml/eval/gold/images/ still contains only synthetic solid-color placeholders; "
            "place real garment photos from >=2 categories there to run real-image similarity assertions."
        )
        if os.environ.get("DRAPEAI_REQUIRE_REAL_GOLD_IMAGES", "").strip().lower() in {"1", "true"}:
            pytest.fail(msg)
        pytest.skip(msg)

    model_id = os.environ.get("EMBEDDER_MODEL_ID", "facebook/dinov2-base")
    spec = validate_backbone_license(model_id)
    embedder = HFGarmentEmbedder(model_id=model_id, expected_dim=spec.embedding_dim, fallback_to_stub=False)

    embeddings_by_item: list[tuple[str, list[float]]] = []
    for gtype, img_bytes in real_items:
        embeddings_by_item.append((gtype, embedder.embed(img_bytes)))

    # Similar pairs: mild crop/re-encode of same garment (and same garment_type if multiple exist)
    similar_scores: list[float] = []
    for _gtype, img_bytes in real_items:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            crop = im.convert("RGB").crop((int(w * 0.04), int(h * 0.04), int(w * 0.96), int(h * 0.96)))
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=88)
            aug_emb = embedder.embed(buf.getvalue())
        orig_emb = embedder.embed(img_bytes)
        similar_scores.append(_cosine(orig_emb, aug_emb))

    different_scores: list[float] = []
    for i in range(len(embeddings_by_item)):
        for j in range(i + 1, len(embeddings_by_item)):
            ti, ei = embeddings_by_item[i]
            tj, ej = embeddings_by_item[j]
            if ti != tj:
                different_scores.append(_cosine(ei, ej))

    assert similar_scores and different_scores
    mean_similar = sum(similar_scores) / len(similar_scores)
    mean_different = sum(different_scores) / len(different_scores)
    assert mean_similar > mean_different + 0.05
    assert max(different_scores) < 0.95
