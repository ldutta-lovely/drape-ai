"""Backend tests for pre-scan input quality gate and Dual-View quality model integration."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from drape_ml import export_dual_view_to_onnx
from PIL import Image, ImageDraw

from app.core.config import Settings
from app.core.exceptions import DrapeAIError
from app.db.models import User
from app.db.session import get_async_session_factory
from app.providers.llm.mock import MockLLMProvider
from app.providers.storage.local import LocalSignedStorageBackend
from app.services.ml_pipeline import MLPipelineOrchestrator, _build_dual_view_quality_pair
from app.services.scan_service import create_scan_and_run_fast_pass
from tests.conftest import create_user_and_consent, make_jpeg_with_gps_exif


def _sharp_garment_jpeg() -> bytes:
    img = Image.new("RGB", (240, 280), (242, 240, 236))
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 30, 190, 250], fill=(32, 58, 114))
    for y in range(44, 240, 16):
        for x in range(62, 180, 16):
            draw.rectangle([x, y, x + 6, y + 6], fill=(224, 190, 90))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


async def test_input_quality_gate_reject_vs_warn_on_scan_upload(client, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    auth = await create_user_and_consent(client, email="gate@drapeai.app")
    from sqlalchemy import select

    blank_jpeg = make_jpeg_with_gps_exif(color=(120, 120, 120), size=(200, 200))
    storage = LocalSignedStorageBackend(Settings(local_storage_dir=str(tmp_path / "storage")))

    async with get_async_session_factory()() as db_session:
        user = (await db_session.execute(select(User).where(User.id == auth["user_id"]))).scalar_one()

        # In 'reject' mode, blank/low-detail upload fails loudly with 422 IMAGE_QUALITY_REJECTED
        strict_cfg = Settings(
            local_storage_dir=str(tmp_path / "storage"),
            storage_backend="local",
            llm_provider="mock",
            ocr_backend="stub",
            embedder_backend="stub",
            segmenter_backend="salient",
            input_quality_gate_mode="reject",
        )
        with pytest.raises(DrapeAIError) as exc_info:
            await create_scan_and_run_fast_pass(
                session=db_session,
                user=user,
                settings=strict_cfg,
                storage=storage,
                primary_raw=blank_jpeg,
                macro_raw=None,
                label_raw=None,
                context={},
                idempotency_key=None,
            )
        assert exc_info.value.code == "IMAGE_QUALITY_REJECTED"
        assert exc_info.value.status_code == 422

        # In 'warn' mode, scan proceeds and records input_quality findings + lowers confidence
        warn_cfg = Settings(
            local_storage_dir=str(tmp_path / "storage"),
            storage_backend="local",
            llm_provider="mock",
            ocr_backend="stub",
            embedder_backend="stub",
            segmenter_backend="salient",
            input_quality_gate_mode="warn",
        )
        scan, _ = await create_scan_and_run_fast_pass(
            session=db_session,
            user=user,
            settings=warn_cfg,
            storage=storage,
            primary_raw=blank_jpeg,
            macro_raw=None,
            label_raw=None,
            context={},
            idempotency_key=None,
        )
        assert scan.context["input_quality"]["status"] == "reject"
        assert "synthetic_or_blank" in scan.context["input_quality"]["issues"]


async def test_dual_view_quality_model_backend_deep_pass(tmp_path: Path) -> None:
    onnx_path = tmp_path / "dual_view_quality.onnx"
    export_dual_view_to_onnx(onnx_path, backbone_id="fast-conv-edge-v1", image_size=224)

    with pytest.raises(ValueError, match="QUALITY_MODEL_PATH"):
        _build_dual_view_quality_pair(Settings(quality_model_backend="dual_view", quality_model_path=""))

    cfg = Settings(
        local_storage_dir=str(tmp_path / "storage"),
        ocr_backend="stub",
        embedder_backend="stub",
        segmenter_backend="salient",
        quality_model_backend="dual_view",
        quality_model_path=str(onnx_path),
    )
    storage = LocalSignedStorageBackend(cfg)
    orch = MLPipelineOrchestrator(llm_provider=MockLLMProvider(), storage=storage, settings=cfg)

    primary = _sharp_garment_jpeg()
    fast = await orch.run_fast_pass(primary, "image/jpeg", context={"notes": "kurta"})
    deep, emb, _label_data, _mask_key = await orch.run_deep_pass(
        user_id="u-dv",
        scan_id="s-dv",
        garment_id="g-dv",
        primary_bytes=primary,
        mime_type="image/jpeg",
        macro_bytes=None,
        label_bytes=primary,
        fast_result=fast,
        context={"input_quality": {"confidence_multiplier": 0.9, "recommendations": ["Sample retake tip"]}},
    )

    assert deep.provider == "dual-view-quality"
    assert deep.fabric.ocr_fused is True
    assert deep.quality.macro_used is False
    assert 1.0 <= deep.quality.overall_score <= 5.0
    assert any("Sample retake tip" in c for c in deep.quality.caveats)
    assert len(emb) == 768
